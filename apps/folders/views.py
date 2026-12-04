from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

import apps.contacts.google as google
from apps.contacts.models import Contact
from apps.folders.folders import get_list_data
from apps.folders.models import Folder
from apps.matters.models import Relationship
from utils.toasts import toast_warning


@login_required
def list(request):
    context = get_list_data(request)
    return render(request, "folders/list.html", context)


@login_required
def client_status(request, status):

    saved_status = request.session.get("contacts_client_status")
    if status == saved_status:
        request.session["contacts_client_status"] = None
    else:
        request.session["contacts_client_status"] = status

    # unset the selected folder
    request.session["contacts_selected_folder_id"] = None

    # unset the selected contact
    request.session["selected_contact_id"] = None

    return redirect("contacts:index")


@login_required
def select(request, folder_id):

    saved_folder = request.session.get("contacts_selected_folder_id")
    if folder_id == saved_folder:
        request.session["contacts_selected_folder_id"] = None
    else:
        request.session["contacts_selected_folder_id"] = folder_id

    # unset the selected client status
    request.session["contacts_client_status"] = None

    # unset the selected contact
    request.session["selected_contact_id"] = None

    return redirect("contacts:index")


@login_required
def unsorted(request):
    request.session["contacts_client_status"] = None
    request.session["contacts_selected_folder_id"] = None
    request.session["selected_contact_id"] = None
    return redirect("contacts:index")


# ---------------------------------------------------------------------------
# Managing folders: one dialog lists every folder with how many contacts it
# holds, and adds, renames and deletes them in place. Each change answers
# with the dialog's list redrawn and a "folders-changed" event, on which
# the dialog reloads the page when it closes (the sidebar, and the middle
# list where a folder it showed was deleted or emptied).
# ---------------------------------------------------------------------------

FOLDERS_CHANGED = "folders-changed"


def _manager_context(error=None, new_name="", focus_add=False):
    folders = (
        Folder.objects.filter(app="contacts")
        .annotate(contact_count=Count("contact"))
        .order_by("name")
    )
    return {
        "folders": folders,
        "error": error,
        "new_name": new_name,
        "focus_add": focus_add,
    }


def _manager(request, **kwargs):
    """The dialog's list, redrawn in place."""
    return render(request, "folders/manage-list.html", _manager_context(**kwargs))


def _changed(response):
    response["HX-Trigger"] = FOLDERS_CHANGED
    return response


@login_required
def manage(request):
    """The Manage folders dialog."""
    return render(request, "folders/manage.html", _manager_context())


@login_required
@require_POST
def add(request):
    name = request.POST.get("name", "").strip()
    if not name:
        return _manager(request, error="Give the folder a name.", focus_add=True)
    if len(name) > Folder._meta.get_field("name").max_length:
        return _manager(
            request, error="That name is too long.", new_name=name, focus_add=True
        )
    Folder.objects.create(app="contacts", name=name)
    # The box stays ready for the next one
    return _changed(_manager(request, focus_add=True))


@login_required
@require_POST
def rename(request, folder_id):
    folder = get_object_or_404(Folder, pk=folder_id, app="contacts")
    name = request.POST.get("name", "").strip()
    if not name or len(name) > Folder._meta.get_field("name").max_length:
        return _manager(request, error="A folder's name can't be empty or too long.")
    if name != folder.name:
        folder.name = name
        folder.save()
        return _changed(_manager(request))
    return _manager(request)


@login_required
@require_http_methods(["POST", "DELETE"])
def delete(request, folder_id):
    """Delete a folder. Its contacts move to another folder (move_to), or to
    Unsorted, or with delete_contacts are deleted, except a contact the firm
    has to keep (a client, or one with trust activity or trust deposit
    requests): it stays, without a folder."""
    folder = get_object_or_404(Folder, pk=folder_id, app="contacts")
    contacts = Contact.objects.filter(folder=folder)

    kept = 0
    if request.GET.get("delete_contacts"):
        for contact in contacts:
            if contact.deletion_blockers():
                kept += 1
                continue
            # Delete relationships
            Relationship.objects.filter(contact=contact).delete()
            # Remove it from every user's Google Contacts it was copied to
            google.remove_all(contact)
            contact.delete()
    else:
        move_to = request.POST.get("move_to") or request.GET.get("move_to")
        target = None
        if move_to:
            target = (
                Folder.objects.filter(pk=move_to, app="contacts")
                .exclude(pk=folder.pk)
                .first()
            )
        if target:
            contacts.update(folder=target)
            # The open contact went with its folder: the page follows it
            if request.session.get("contacts_selected_folder_id") == folder_id:
                request.session["contacts_selected_folder_id"] = target.id
                folder_id = None

    # Clear selected contact if it was in this folder
    selected_contact_id = request.session.get("selected_contact_id")
    if selected_contact_id and folder_id is not None:
        try:
            contact = Contact.objects.get(pk=selected_contact_id)
            if contact.folder_id == folder_id:
                del request.session["selected_contact_id"]
        except Contact.DoesNotExist:
            del request.session["selected_contact_id"]

    # Clear selected folder
    if folder_id is not None and (
        request.session.get("contacts_selected_folder_id") == folder_id
    ):
        del request.session["contacts_selected_folder_id"]

    folder.delete()

    response = _changed(_manager(request))
    if kept:
        toast_warning(
            response,
            f"Kept {kept} contact{'' if kept == 1 else 's'} that "
            f"{'is a client or has' if kept == 1 else 'are clients or have'} "
            "trust activity, trust deposit requests or referrals. "
            "Find them under Unsorted.",
        )
    return response
