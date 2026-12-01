from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_http_methods, require_POST

import apps.contacts.google as google
from apps.contacts.access import (
    CLIENT_ROW_GUARD_MSG,
    already_assigned,
    assignable_roles,
    is_client_mirror,
    matter_for_user,
    matters_for_user,
    posted_ids,
    relationship_for_user,
)
from apps.contacts.contacts import (
    ALL,
    QUERY_KEY,
    UNSORTED,
    contact_context,
    list_context,
    set_filters,
    set_query,
    show_contact_in_list,
)
from apps.contacts.forms import ContactForm
from apps.contacts.models import Contact
from apps.contacts.vcard import (
    build as build_vcard,
    filename as vcard_filename,
)
from apps.folders.models import Folder
from apps.intakes.access import intake_for_new_contact, require_intakes
from apps.intakes.models import Intake
from apps.matters.models import Group, Relationship
from utils.toasts import toast_error, toast_success, toast_warning

# A toast for the next full load of the Contacts page. HX-Redirect sends
# the browser elsewhere before HTMX reads the response's toast header, so
# a view that redirects leaves its message here and the page renders it.
PENDING_TOAST_KEY = "contacts_pending_toast"


def _page(request, contact=None):
    """The page: the table and the panel beside it. With no contact named,
    the panel shows the table's first (marked auto_opened: a phone shows
    the list, not that contact over it)."""
    # A full load starts without a search (the box would come back filled
    # in and the table narrowed to it)
    if request.session.get(QUERY_KEY):
        set_query(request, "")
    context = list_context(request, open_contact=contact)
    if contact is None and context["contacts"]:
        contact = context["contacts"][0]
        context["auto_opened"] = True
    if contact:
        context.update(contact_context(request, contact))
    context["pending_toast"] = request.session.pop(PENDING_TOAST_KEY, None)
    return render(request, "contacts/main.html", context)


@login_required
def index(request):
    """The table, with its first contact in the panel."""
    return _page(request)


@login_required
def select(request, contact_id):
    """The table with one contact open in the panel: the address the rest
    of Kosmos links a contact to. The table moves to a list that shows the
    contact when the one it is on does not."""
    contact = get_object_or_404(Contact, pk=contact_id)
    show_contact_in_list(request, contact)
    return _page(request, contact)


@login_required
def detail_tab(request, contact_id):
    """The old tab addresses (details, matters, trust, intake, related):
    everything is on the contact's panel now."""
    return redirect("contacts:select", contact_id=contact_id)


@login_required
def panel(request, contact_id):
    """The panel alone, for a row opened from the table."""
    contact = get_object_or_404(Contact, pk=contact_id)
    return render(request, "contacts/panel.html", contact_context(request, contact))


@login_required
def vcard(request, contact_id):
    """The contact as a vCard file, for an address book."""
    contact = get_object_or_404(Contact, pk=contact_id)
    response = HttpResponse(
        build_vcard(contact), content_type="text/vcard; charset=utf-8"
    )
    response["Content-Disposition"] = content_disposition_header(
        True, vcard_filename(contact)
    )
    return response


@login_required
def list_region(request):
    """The rail and the names, re-rendered after the folders change."""
    return render(request, "contacts/list.html", list_context(request))


@login_required
def results(request):
    """The names and their pagination: for a search (q, from its first page;
    Enter opens the first match), or for a change of page (no q: the kept
    search, at the kept page)."""
    if "q" in request.GET:
        set_query(request, request.GET["q"])
    context = list_context(request)
    if request.GET.get("enter") and context["contacts"]:
        url = reverse(
            "contacts:select", kwargs={"contact_id": context["contacts"][0].id}
        )
        return HttpResponse(status=200, headers={"HX-Redirect": url})
    return render(request, "contacts/results.html", context)


@login_required
@require_POST
def filter_list(request):
    """Put the names on a folder or a client list (both posted, as the
    rail sends them), leaving any search, and re-render the rail and the
    names."""
    folder = request.POST.get("folder", ALL)
    if folder not in (ALL, UNSORTED):
        folder = get_object_or_404(Folder, app="contacts", pk=folder).id
    set_filters(request, folder, request.POST.get("clients") or None)
    set_query(request, "")
    return render(request, "contacts/list.html", list_context(request))


@login_required
def add(request):

    # A new contact goes in the folder the table is on
    selected_folder_id = request.session.get("contacts_folder")
    if selected_folder_id in (ALL, UNSORTED):
        selected_folder_id = None

    if request.method == "POST":
        form = ContactForm(request.POST, use_required_attribute=False)
        if form.is_valid():
            # link to its intake, if applicable
            intake, refusal = intake_for_new_contact(request)
            if refusal:
                return refusal

            # initialize the contact
            contact = form.save(commit=False)
            contact.user = request.user
            if intake:
                contact.intake = intake

            # save the contact
            contact.save()

            # Open the new contact (its address moves the table to a list
            # that shows it).
            url = reverse("contacts:select", kwargs={"contact_id": contact.id})
            if request.headers.get("HX-Request"):
                return HttpResponse(
                    status=204,
                    headers={"HX-Trigger": "contactChanged", "HX-Redirect": url},
                )
            return redirect(url)
        else:
            # Form is invalid - need to set up context for re-rendering
            form.fields["folder"].queryset = Folder.objects.filter(
                app="contacts"
            ).order_by("name")
            context = {
                "app": "contacts",
                "edit": False,
                "add": True,
                "action": "/contacts/add",
                "form": form,
            }

    else:
        if selected_folder_id:
            form = ContactForm(
                initial={"folder": selected_folder_id}, use_required_attribute=False
            )
        else:
            form = ContactForm(use_required_attribute=False)

        form.fields["folder"].queryset = Folder.objects.filter(app="contacts").order_by(
            "name"
        )

        context = {
            "app": "contacts",
            "edit": False,
            "add": True,
            "action": "/contacts/add",
            "form": form,
        }

    return render(request, "contacts/form.html", context)


@login_required
def edit(request, id):

    contact = get_object_or_404(Contact, pk=id)

    if request.method == "POST":
        form = ContactForm(request.POST, instance=contact, use_required_attribute=False)
        form.fields["folder"].queryset = Folder.objects.filter(app="contacts").order_by(
            "name"
        )

        if form.is_valid():
            contact = form.save(commit=False)
            contact.user_id = request.user.id
            contact.save()
            # Every user's copy in Google Contacts takes the change
            google.refresh_copies(contact)

            # For HTMX requests, return 204 to close modal and trigger refresh
            if request.headers.get("HX-Request"):
                return HttpResponse(
                    status=204,
                    headers={"HX-Trigger": "contactChanged", "HX-Refresh": "true"},
                )
            else:
                return redirect("contacts:select", contact_id=id)
        else:
            # Form is invalid - need to set up context for re-rendering
            context = {
                "app": "contacts",
                "edit": True,
                "action": f"/contacts/{id}/edit",
                "contact": contact,
                "form": form,
            }

    else:
        form = ContactForm(instance=contact, use_required_attribute=False)
        form.fields["folder"].queryset = Folder.objects.filter(app="contacts").order_by(
            "name"
        )

        context = {
            "app": "contacts",
            "edit": True,
            "action": f"/contacts/{id}/edit",
            "contact": contact,
            "form": form,
        }

    return render(request, "contacts/form.html", context)


@login_required
@require_http_methods(["POST", "DELETE"])
def delete(request, id):
    contact = get_object_or_404(Contact, pk=id)

    blockers = contact.deletion_blockers()
    if blockers:
        response = HttpResponse(status=204)
        toast_error(
            response,
            f"{contact.name} was not deleted: this contact {' and '.join(blockers)}.",
        )
        return response

    # delete contact/matter relationships
    relationships = Relationship.objects.filter(contact=contact)
    for relationship in relationships:
        relationship.delete()

    # Remove it from every user's Google Contacts it was copied to
    left = google.remove_all(contact)
    if left:
        copies = "1 copy" if left == 1 else f"{left} copies"
        request.session[PENDING_TOAST_KEY] = {
            "type": "warning",
            "message": (
                f"{contact.name} was deleted here, but {copies} in Google "
                "Contacts could not be removed. Delete them there."
            ),
        }

    # delete from database
    contact.delete()

    # Back to the list. (A refresh would reload the deleted contact's own
    # address, and report that it could not be found.)
    return HttpResponse(status=204, headers={"HX-Redirect": reverse("contacts:index")})


def _back_to_matters(request, contact_id, problem=None):
    """Answer an add-to or remove-from-matter: the contact's panel reloads
    its matters (contactMattersChanged), or, when nothing was done, the
    dialog stays and says why."""
    if not request.headers.get("HX-Request"):
        return redirect("contacts:select", contact_id=contact_id)
    if problem:
        return toast_warning(HttpResponse(status=204), problem)
    return HttpResponse(status=204, headers={"HX-Trigger": "contactMattersChanged"})


@login_required
def assign(request, id):
    contact = get_object_or_404(Contact, pk=id)
    matters = matters_for_user(request.user).filter(status="Open").order_by("name")
    # Global groups only — the matter isn't known when this cross-matter form
    # renders, so matter-specific groups aren't offered here.
    groups = Group.objects.filter(matter__isnull=True, is_active=True).order_by("order")

    context = {
        "app": "contacts",
        "action": reverse("contacts:assign-store", kwargs={"id": contact.id}),
        "matters": matters,
        "groups": groups,
        "roles": assignable_roles(),
    }

    return render(request, "contacts/assign.html", context)


@login_required
@require_POST
def assign_store(request, id):
    contact = get_object_or_404(Contact, pk=id)
    # An empty dropdown sends nothing (no open matter to offer, say).
    ids = posted_ids(request, "matter_id", "group_id", "role_id")
    if ids is None:
        return _back_to_matters(request, id, "Choose a matter, a group and a role.")

    matter = matter_for_user(ids["matter_id"], request.user)
    # A firm-wide group or one of this matter's own: another matter's group
    # would file the contact under a heading this matter does not have.
    group = get_object_or_404(Group.objects.for_matter(matter), pk=ids["group_id"])
    role = get_object_or_404(assignable_roles(), pk=ids["role_id"])

    if already_assigned(matter, contact, group, role):
        return _back_to_matters(
            request,
            id,
            f"{contact.name} is already on {matter.name} as {role.name} "
            f"in {group.name}.",
        )

    Relationship.objects.create(matter=matter, contact=contact, group=group, role=role)

    return _back_to_matters(request, id)


@login_required
@require_POST
def remove_store(request):
    ids = posted_ids(request, "relationship_id")
    if ids is None:
        # Nothing to choose from: the contact id rides along so the answer
        # can still name where to go back to.
        back = posted_ids(request, "contact_id")
        contact = get_object_or_404(Contact, pk=back["contact_id"] if back else None)
        return _back_to_matters(request, contact.id, "Choose a matter.")

    relationship = relationship_for_user(ids["relationship_id"], request.user)
    contact_id = relationship.contact_id
    if is_client_mirror(relationship):
        return HttpResponseForbidden(CLIENT_ROW_GUARD_MSG)
    relationship.delete()
    return _back_to_matters(request, contact_id)


@login_required
def add_intake(request, id):
    require_intakes(request.user)
    intake = get_object_or_404(Intake, pk=id)

    initial_data = {
        "name": intake.name,
        "address": intake.address,
        "phone1": intake.phone,
        "phone1_label": "Mobile",
        "email": intake.email,
    }

    form = ContactForm(initial=initial_data)

    folders = Folder.objects.filter(app="contacts").order_by("name")
    form.fields["folder"].queryset = folders

    context = {
        "app": "contacts",
        "action_type": "db_update",
        "edit": False,
        "add": True,
        "action": "/contacts/add",
        "folders": folders,
        "selected_folder": None,
        "form": form,
        "intake_id": id,
    }

    return render(request, "contacts/form.html", context)


@login_required
@require_POST
def toggle_google_sync(request, id):
    contact = get_object_or_404(Contact, pk=id)
    htmx = request.headers.get("HX-Request")

    # Each user copies to their own Google account. Without one connected
    # there is nothing to copy to or remove from. The button is not shown
    # then; a request that arrives anyway changes nothing and says so.
    if not google.is_connected(request.user):
        if htmx:
            return toast_error(
                HttpResponse(status=204), "Your Google Contacts is not connected."
            )
        return redirect("contacts:index")

    existing = google.copy_for(request.user, contact)
    if existing and existing.automatic:
        # Kosmos would only add it back on its next run
        message = (
            "Kosmos added this contact automatically while its matter is "
            "open. Change automatic contacts in Settings to remove it."
        )
        if htmx:
            return toast_warning(HttpResponse(status=204), message)
        return redirect("contacts:index")
    if existing:
        google.uncopy(request.user, contact)
    elif google.copy(request.user, contact) is None:
        if htmx:
            return toast_error(
                HttpResponse(status=204),
                "Couldn't reach Google Contacts. Reconnect it in Settings.",
            )
        return redirect("contacts:index")
    if htmx:
        # The panel reloads, its cloud lit or not
        response = HttpResponse(status=204, headers={"HX-Trigger": "contactChanged"})
        if existing:
            return toast_success(response, "Removed from your Google Contacts.")
        return toast_success(response, "Copied to your Google Contacts.")
    return redirect("contacts:index")
