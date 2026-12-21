"""The party service functions behind the MCP server's assign_contact,
update_matter_contact and remove_matter_contact tools: a contact's place
on a matter (a Relationship: one contact in one role in one group).

Each function takes the acting user and raises ApiError(status, message)
for a refusal. A party row is reached through its matter, which must be
open and the user's to see; one out of reach is a 404 whether or not it
exists. The rules are the Contacts tab's (apps/contacts/access.py): the
roles are assignable_roles(), the groups the matter's own list, the same
contact in the same role and group twice is a duplicate, and the row
that mirrors the matter's client is managed on the matter, not here.
"""

from apps.accounts.api_auth import ApiError
from apps.contacts.access import (
    CLIENT_ROW_GUARD_MSG,
    already_assigned,
    assignable_roles,
    is_client_mirror,
)
from apps.contacts.models import Contact
from apps.matters.matter_api import (
    as_id,
    delete_as,
    entry_or_400,
    matter_or_404,
    on_open_matter,
    refuse_unknown,
    save_as,
)
from apps.matters.models import Group, Relationship

PARTY_404 = "No such party on a matter, or you do not have access to it."
CONTACT_404 = "No such contact."


def _party_or_404(user, party_id):
    party = (
        Relationship.objects.select_related("matter", "contact", "role", "group")
        .filter(pk=as_id(party_id))
        .first()
    )
    if party is None or not on_open_matter(user, party):
        raise ApiError(404, PARTY_404)
    return party


def _role_named(name):
    roles = assignable_roles()
    role = (
        roles.filter(name__iexact=name.strip()).first()
        if isinstance(name, str) and name.strip()
        else None
    )
    if role is None:
        raise ApiError(400, f"role must be one of: {', '.join(r.name for r in roles)}.")
    return role


def _group_named(matter, name):
    groups = Group.objects.for_matter(matter)
    group = (
        groups.filter(name__iexact=name.strip()).first()
        if isinstance(name, str) and name.strip()
        else None
    )
    if group is None:
        raise ApiError(
            400,
            "group must be one of this matter's groups: "
            f"{', '.join(g.name for g in groups)}.",
        )
    return group


def _placed(party):
    return f"{party.role.name} in {party.group.name}"


def assign_contact(user, matter_id, entry):
    """Put a contact already in the address book on an open matter, in
    one role and one group. A contact may hold several roles on a matter;
    the same role in the same group twice is reported, not doubled."""
    matter = matter_or_404(user, matter_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, ("contact_id", "role", "group"))
    contact = Contact.objects.filter(pk=as_id(entry.get("contact_id"))).first()
    if contact is None:
        raise ApiError(404, CONTACT_404)
    role = _role_named(entry.get("role"))
    group = _group_named(matter, entry.get("group"))
    if already_assigned(matter, contact, group, role):
        return {
            "created": False,
            "message": f"- {contact.name} is already on {matter.name} as "
            f"{role.name} in {group.name}",
        }
    party = Relationship(matter=matter, contact=contact, role=role, group=group)
    save_as(user, party)
    return {
        "id": party.id,
        "created": True,
        "message": f"- Assigned {contact.name} [contact:{contact.id}] to "
        f"{matter.name} as {_placed(party)} [party:{party.id}]",
    }


def update_party(user, party_id, entry):
    """Change a party's role, its group, or both. The contact and the
    matter do not change: that is a removal and a new assignment."""
    party = _party_or_404(user, party_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, ("role", "group"))
    if is_client_mirror(party):
        raise ApiError(403, CLIENT_ROW_GUARD_MSG)
    role = _role_named(entry["role"]) if "role" in entry else party.role
    group = (
        _group_named(party.matter, entry["group"]) if "group" in entry else party.group
    )
    if role.pk == party.role_id and group.pk == party.group_id:
        return {
            "id": party.id,
            "changed": False,
            "message": f"Nothing to change: {party.contact.name} is already "
            f"{_placed(party)} on {party.matter.name}.",
        }
    if already_assigned(party.matter, party.contact, group, role):
        raise ApiError(
            400,
            f"{party.contact.name} is already on {party.matter.name} as "
            f"{role.name} in {group.name}.",
        )
    was = _placed(party)
    party.role, party.group = role, group
    save_as(user, party)
    return {
        "id": party.id,
        "changed": True,
        "message": f"Updated {party.contact.name} on {party.matter.name} "
        f"[party:{party.id}]: {was} -> {_placed(party)}",
    }


def remove_party(user, party_id):
    """Take a contact off a matter in one role, as the Contacts tab's
    Remove does. The contact stays in the address book, and on the matter
    in any other role it holds."""
    party = _party_or_404(user, party_id)
    if is_client_mirror(party):
        raise ApiError(403, CLIENT_ROW_GUARD_MSG)
    contact, matter, was = party.contact, party.matter, _placed(party)
    delete_as(user, party)
    return {
        "deleted": True,
        "message": f"Removed {contact.name} [contact:{contact.id}] from "
        f"{matter.name}. They were {was}. The contact is still in the "
        "address book.",
    }
