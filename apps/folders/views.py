from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods

import apps.contacts.google as google
from apps.contacts.contacts import folder_choices
from apps.contacts.models import Contact
from apps.folders.forms import FolderForm
from apps.folders.models import Folder
from apps.matters.models import Relationship
from utils.toasts import toast_warning


def _manage(request, add_form=None, changed=None):
    """The Manage folders dialog, told the page its folders changed (the
    Contacts toolbar and table re-render on foldersChanged) when they
    did. add_form: the dialog's New folder field, with its errors when the
    name was refused."""
    response = render(
        request,
        "folders/manage.html",
        {
            "folders": folder_choices(),
            "unsorted_count": Contact.objects.filter(folder__isnull=True).count(),
            "add_form": add_form or FolderForm(),
        },
    )
    if changed if changed is not None else request.method != "GET":
        response["HX-Trigger"] = "foldersChanged"
    return response


@login_required
def manage(request):
    """Manage folders: the contacts folders, each to rename or delete, and
    one to add (from the Contacts page's folder menu)."""
    return _manage(request)


@login_required
@require_http_methods(["POST"])
def add(request):
    """Add a folder, from the Manage folders dialog's New folder field: the
    dialog comes back with it listed, or with the field's error."""
    form = FolderForm(request.POST)
    if not form.is_valid():
        return _manage(request, add_form=form, changed=False)
    folder = form.save(commit=False)
    folder.app = "contacts"
    folder.save()
    return _manage(request)


@login_required
def edit(request, folder_id):
    folder = get_object_or_404(Folder, pk=folder_id)

    if request.method == "POST":
        form = FolderForm(request.POST, instance=folder)
        if form.is_valid():
            form.save()
            return _manage(request)
    else:
        form = FolderForm(instance=folder)

    context = {
        "form": form,
        "action": f"/folders/edit/{folder_id}",
        "edit": True,
        "folder": folder,
    }
    return render(request, "folders/form.html", context)


@login_required
def delete_confirm(request, folder_id):
    folder = get_object_or_404(Folder, pk=folder_id)
    contact_count = Contact.objects.filter(folder=folder).count()

    context = {
        "folder": folder,
        "contact_count": contact_count,
    }
    return render(request, "folders/delete-confirm.html", context)


@login_required
@require_http_methods(["POST", "DELETE"])
def delete(request, folder_id):
    folder = get_object_or_404(Folder, pk=folder_id)

    # Check if we should delete contacts too. A contact the firm has to keep
    # (a client, or one with trust activity or trust deposit requests) is
    # never deleted this way: it stays, without a folder.
    kept = 0
    if request.GET.get("delete_contacts"):
        contacts = Contact.objects.filter(folder=folder)
        for contact in contacts:
            if contact.deletion_blockers():
                kept += 1
                continue
            # Delete relationships
            Relationship.objects.filter(contact=contact).delete()
            # Remove it from every user's Google Contacts it was copied to
            google.remove_all(contact)
            contact.delete()

    # The Contacts table on this folder goes back to every folder
    if request.session.get("contacts_folder") == folder_id:
        request.session["contacts_folder"] = "all"

    folder.delete()

    response = _manage(request)
    if kept:
        toast_warning(
            response,
            f"Kept {kept} contact{'' if kept == 1 else 's'} that "
            f"{'is a client or has' if kept == 1 else 'are clients or have'} "
            "trust activity or trust deposit requests. Find them under Unsorted.",
        )
    return response
