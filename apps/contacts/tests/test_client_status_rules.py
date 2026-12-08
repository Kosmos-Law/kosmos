"""Who counts as a client. A contact is a client on the matters that name
them in the Client field and on the ones where they hold the Client role
in the Client group. With no such matter, an intake makes them Pending
only while it is still in play. The lists under Clients and the badge
follow the same rules."""

import pytest
from django.urls import reverse

from apps.contacts.models import Contact
from apps.intakes.models import Intake
from apps.matters.models import Group, Matter, Relationship, Role

pytestmark = pytest.mark.django_db

LISTS = {
    "Current": "current_clients",
    "Pending": "pending_clients",
    "Former": "former_clients",
    "Nonclient": "nonclients",
}


def _status(contact):
    """The badge's status, checked against the list the contact is on."""
    contact = Contact.objects.get(pk=contact.pk)
    on = [
        name
        for name, method in LISTS.items()
        if getattr(Contact.objects, method)().filter(pk=contact.pk).exists()
    ]
    assert on == [contact.client_status]
    return contact.client_status


def _client_group_and_role():
    group = Group.objects.client_group() or Group.objects.create(
        name="Client", is_system=True, order=1
    )
    role = Role.objects.client_role() or Role.objects.create(
        name="Client", is_system=True
    )
    return group, role


def _contact(intake_status=None):
    intake = None
    if intake_status:
        intake = Intake.objects.create(name="Pat Prospect", status=intake_status)
    return Contact.objects.create(name="Pat Prospect", intake=intake)


@pytest.mark.parametrize("status", ["Open", "Pending", "Accepted"])
def test_an_intake_in_play_makes_a_pending_client(status):
    assert _status(_contact(status)) == "Pending"


@pytest.mark.parametrize(
    "status", ["Referred Out", "Client Declined", "Unresponsive", "Not the Client"]
)
def test_an_ended_intake_leaves_a_nonclient(status):
    assert _status(_contact(status)) == "Nonclient"


@pytest.mark.parametrize(
    "matter_status, expected",
    [("Open", "Current"), ("Pending", "Pending"), ("Closed", "Former")],
)
def test_the_client_role_on_a_matter_counts(matter_status, expected):
    """A co-client, or the client of an old matter whose Client field is
    blank, is a client of it."""
    group, role = _client_group_and_role()
    contact = _contact("Accepted")
    matter = Matter.objects.create(name="Old Matter", status=matter_status)
    Relationship.objects.create(matter=matter, contact=contact, group=group, role=role)

    assert _status(contact) == expected


def test_another_role_in_the_client_group_does_not_count():
    group, _ = _client_group_and_role()
    witness = Role.objects.create(name="Witness")
    contact = _contact()
    matter = Matter.objects.create(name="Old Matter", status="Closed")
    Relationship.objects.create(
        matter=matter, contact=contact, group=group, role=witness
    )

    assert _status(contact) == "Nonclient"


def test_the_client_role_in_another_group_does_not_count():
    _, role = _client_group_and_role()
    opposing = Group.objects.create(name="Opposing", order=2)
    contact = _contact()
    matter = Matter.objects.create(name="Old Matter", status="Open")
    Relationship.objects.create(
        matter=matter, contact=contact, group=opposing, role=role
    )

    assert _status(contact) == "Nonclient"


def test_a_closed_matter_outranks_an_ended_intake():
    contact = _contact("Unresponsive")
    Matter.objects.create(name="Old Matter", status="Closed", client=contact)

    assert _status(contact) == "Former"


def test_the_one_who_called_for_someone_else_is_marked_not_the_client(client):
    """A son calls for his father, who becomes the client. The son's own
    intake was Accepted, and he is a witness on the matter: marking his
    intake Not the Client, from the status menu, takes him off Pending."""
    group, _ = _client_group_and_role()
    witness = Role.objects.create(name="Witness")
    son = _contact("Accepted")
    father = Contact.objects.create(name="Father Prospect")
    matter = Matter.objects.create(name="The Matter", status="Closed", client=father)
    Relationship.objects.create(matter=matter, contact=son, group=group, role=witness)
    assert _status(son) == "Pending"

    response = client.post(
        reverse("intakes:edit-status", args=[son.intake_id, "Not the Client"])
    )

    assert response.status_code == 200
    assert "Not the Client" in response.content.decode()
    assert _status(son) == "Nonclient"
    assert _status(father) == "Former"
