"""Bulk actions on the Contacts page: tick names in the middle list, and
a toolbar above the list offers the bulk tools (templates/contacts/
toolbar.html): move to a folder, set the status of the intakes they
came from, delete.

The ticks live in the session and count only within the list on show: a
tick on a contact the list no longer holds is ignored. Ticking re-renders
the list in place; an action reloads the page, since it changes the
sidebar's counts, and says what it did in a toast."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.folders.models import Folder
from apps.intakes.access import can_see_intakes
from apps.management.selection import (
    clear_selected_ids,
    get_selected_ids,
    select_all_ids,
    toggle_id,
)

SELECTED_KEY = "contacts_selected_ids"


def bulk_context(request, contacts):
    """What the two panes need while names are ticked: the ticked contacts
    among those listed, and the choices the actions offer."""
    wanted = set(get_selected_ids(request, SELECTED_KEY))
    selected = (
        [contact for contact in contacts if contact.id in wanted] if wanted else []
    )
    context = {
        "selected_ids": {contact.id for contact in selected},
        "selected_contacts": selected,
        "all_selected": bool(selected) and len(selected) == len(contacts),
    }
    if selected:
        from apps.intakes.forms import IntakeForm

        context |= {
            "bulk_folders": Folder.objects.filter(app="contacts").order_by("name"),
            "bulk_with_intake": sum(1 for contact in selected if contact.intake_id)
            if can_see_intakes(request.user)
            else 0,
            "intake_statuses": [value for value, _ in IntakeForm.Meta.STATUSES],
        }
    return context


def _panes(request):
    """The middle list, with its bulk toolbar, re-rendered in place."""
    from apps.contacts.contacts import get_list_data

    return render(request, "contacts/list-pane.html", get_list_data(request))


def _selected(request):
    """The ticked contacts among those the list on show holds."""
    from apps.contacts.contacts import get_list_data

    return get_list_data(request)["selected_contacts"]


def _done(request, toast_type, message):
    """After an action: nothing ticked, the page reloaded, the outcome in a
    toast (left for the next full load, as a redirect carries none)."""
    from apps.contacts.views import PENDING_TOAST_KEY

    clear_selected_ids(request, SELECTED_KEY)
    request.session[PENDING_TOAST_KEY] = {"type": toast_type, "message": message}
    return HttpResponse(status=204, headers={"HX-Redirect": reverse("contacts:index")})


def _count(number, noun="contact"):
    return f"{number} {noun}{'' if number == 1 else 's'}"


@login_required
@require_POST
def toggle(request, contact_id):
    toggle_id(request, SELECTED_KEY, contact_id)
    return _panes(request)


@login_required
@require_POST
def select_range(request):
    """Tick every contact posted (a Shift+click from the last one ticked)."""
    selected = get_selected_ids(request, SELECTED_KEY)
    for value in request.POST.getlist("ids"):
        if value.isdigit() and int(value) not in selected:
            selected.append(int(value))
    request.session[SELECTED_KEY] = selected
    return _panes(request)


@login_required
@require_POST
def select_all(request):
    """Tick every contact in the list on show, or none when all are."""
    from apps.contacts.contacts import get_list_data

    visible = [contact.id for contact in get_list_data(request)["contacts"]]
    request.session[SELECTED_KEY] = [
        i for i in get_selected_ids(request, SELECTED_KEY) if i in visible
    ]
    select_all_ids(request, SELECTED_KEY, visible)
    return _panes(request)


@login_required
@require_POST
def clear(request):
    clear_selected_ids(request, SELECTED_KEY)
    return _panes(request)


@login_required
@require_POST
def move(request):
    """Move the ticked contacts to a folder, or to Unsorted (no folder)."""
    contacts = _selected(request)
    folder = None
    if request.POST.get("folder"):
        folder = Folder.objects.filter(
            pk=request.POST["folder"], app="contacts"
        ).first()
        if folder is None:
            return _done(request, "error", "That folder no longer exists.")
    for contact in contacts:
        contact.folder = folder
        contact.user = request.user
        contact.save()
    where = folder.name if folder else "Unsorted"
    return _done(request, "success", f"Moved {_count(len(contacts))} to {where}.")


@login_required
@require_POST
def intake_status(request):
    """Set the status of the intakes the ticked contacts came from. A
    contact with no intake is passed over."""
    from apps.intakes.access import require_intakes
    from apps.intakes.forms import IntakeForm

    require_intakes(request.user)
    status = request.POST.get("status")
    if status not in dict(IntakeForm.Meta.STATUSES):
        return _done(request, "error", "Unknown intake status.")
    contacts = _selected(request)
    changed = 0
    for contact in contacts:
        if contact.intake_id:
            contact.intake.status = status
            contact.intake.save()
            changed += 1
    message = f"Set {_count(changed, 'intake')} to {status}."
    skipped = len(contacts) - changed
    if skipped:
        message += f" {_count(skipped)} had no intake."
    return _done(request, "success", message)


@login_required
@require_POST
def delete(request):
    """Delete the ticked contacts the app lets go of. One with records the
    firm has to keep (Contact.deletion_blockers) stays, and is named."""
    from apps.contacts.views import delete_contact

    deleted, kept, left_in_google = 0, [], 0
    for contact in _selected(request):
        if contact.deletion_blockers():
            kept.append(contact.name)
            continue
        left_in_google += delete_contact(request, contact)
        deleted += 1
    message = f"Deleted {_count(deleted)}."
    if kept:
        shown = ", ".join(kept[:5]) + (
            f" and {len(kept) - 5} more" if len(kept) > 5 else ""
        )
        message += (
            f" {_count(len(kept))} kept, having matters, trust activity or "
            f"referrals: {shown}."
        )
    if left_in_google:
        message += (
            f" {_count(left_in_google, 'copy').replace('copys', 'copies')} in Google "
            "Contacts could not be removed. Delete them there."
        )
    return _done(request, "warning" if kept or left_in_google else "success", message)
