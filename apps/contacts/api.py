"""The contact service functions behind the MCP server's read_contact and
update_contact tools: reading one address-book contact in full, and
editing its details. Adding a contact (and putting it on a matter) is
create_contact in apps/ai/api.py.

The address book is the firm's: every user may read and edit a contact,
as on the contacts page. Each function raises ApiError(status, message)
for a refusal.
"""

import copy

from apps.accounts.api_auth import ApiError

from . import google
from .forms import ContactForm
from .models import Contact

CONTACT_404 = "No contact with that id."
PHONE_LABELS = [value for value, _label in ContactForm.Meta.PHONE_LABELS]

# What update_contact may change, in the order the changes are reported,
# each with the column it is kept in. The folder, the referral fields
# (kept by those who see intakes) and the contact's place on a matter are
# not here.
EDITABLE_FIELDS = {
    "name": "name",
    "company": "company",
    "email": "email",
    "email2": "email2",
    "phone": "phone1",
    "phone_label": "phone1_label",
    "phone2": "phone2",
    "phone2_label": "phone2_label",
    "phone3": "phone3",
    "phone3_label": "phone3_label",
    "address": "address",
    "website": "website",
    "notes": "notes",
}
_LABELS = ("phone_label", "phone2_label", "phone3_label")


def _contact_or_404(contact_id):
    try:
        contact = (
            Contact.objects.select_related("folder").filter(pk=int(contact_id)).first()
        )
    except (TypeError, ValueError):
        contact = None
    if contact is None:
        raise ApiError(404, CONTACT_404)
    return contact


def _shown(value):
    if value is None or value == "":
        return "(blank)"
    return str(value)


def read_contact(user, contact_id):
    """One contact in full: every field update_contact may change, under
    the name the tool takes for it, and the folder."""
    contact = _contact_or_404(contact_id)
    lines = [f"# {contact.name} [contact:{contact.id}]", ""]
    for field, column in EDITABLE_FIELDS.items():
        if field == "name" or field in _LABELS:
            continue
        value = getattr(contact, column)
        line = f"{field}: {_shown(value)}"
        if field.startswith("phone") and value:
            label = getattr(contact, f"{column}_label")
            if label:
                line += f" ({label})"
        lines.append(line)
    if contact.folder:
        lines.append(f"folder: {contact.folder.name}")
    return {"id": contact.id, "name": contact.name, "text": "\n".join(lines)}


def _cleaned(contact, entry):
    """The new value of every editable field the entry names, validated
    by the contact form, so an edit from Claude and one from the page
    keep the same rules (a 10-digit phone, a lower-cased email, a scheme
    on a website). Raises on the first bad one.

    The form sees the whole contact, the fields the entry leaves out as
    they stand; only the named ones are read back or can refuse the edit,
    so an old value the form would no longer take (an imported phone
    number, say) does not block a change to something else."""
    values = {}
    for field in entry:
        value = entry[field]
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ApiError(400, f"{field} must be text.")
        values[field] = value.strip()
    for field in _LABELS:
        if values.get(field) and values[field] not in PHONE_LABELS:
            raise ApiError(400, f"Unknown {field}. Labels: {', '.join(PHONE_LABELS)}.")

    data = {
        name: "" if getattr(contact, name) is None else getattr(contact, name)
        for name in ContactForm.Meta.fields
        if name not in ("folder", "source_type", "source_firm")
    }
    data["folder"] = contact.folder_id or ""
    data.update({EDITABLE_FIELDS[field]: value for field, value in values.items()})
    # Validating a model form writes its values onto the instance: a copy
    # takes them, so nothing reaches the contact that was not named
    form = ContactForm(data, instance=copy.copy(contact))
    form.is_valid()
    new = {}
    for field in values:
        column = EDITABLE_FIELDS[field]
        if column in form.errors:
            raise ApiError(400, f"{field}: {' '.join(form.errors[column])}")
        new[field] = form.cleaned_data[column] or None
    if "name" in new and (
        Contact.objects.filter(name__iexact=new["name"]).exclude(pk=contact.pk).exists()
    ):
        raise ApiError(
            400,
            f"Another contact is already named {new['name']}. Contacts are "
            "found by name, so two may not share one.",
        )
    return new


def update_contact(user, contact_id, entry):
    """Change the fields the entry names, and only those. A blank string
    (or null) clears any field but the name. Reports each change as old
    to new; a value that is already what was asked is left out. Every
    user's copy in Google Contacts takes the change, as on the page."""
    contact = _contact_or_404(contact_id)
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    new = _cleaned(contact, entry)
    changes, changed = [], []
    for field, column in EDITABLE_FIELDS.items():
        if field not in new:
            continue
        old = getattr(contact, column)
        if (old or None) == new[field]:
            continue
        setattr(contact, column, new[field])
        changed.append(field)
        changes.append(
            f"- {field.replace('_', ' ')}: {_shown(old)} -> {_shown(new[field])}"
        )
    if not changes:
        return {
            "id": contact.id,
            "changed": [],
            "message": f"Nothing to change on {contact.name}: it already reads that way.",
        }
    # There is no signed-in request behind an MCP call, so the middleware
    # that normally names the user on the audit fields and the history row
    # has none to give. `user` is who last saved the contact.
    contact.user = user
    contact.updated_by = user
    contact._history_user = user
    contact.save()
    google.refresh_copies(contact)
    return {
        "id": contact.id,
        "changed": changed,
        "message": f"Updated contact {contact.name} [contact:{contact.id}]:\n"
        + "\n".join(changes),
    }
