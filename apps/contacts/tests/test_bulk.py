"""Bulk actions on the Contacts page: names are ticked in the middle list,
a toolbar above the list offers the bulk tools, and each action reloads the page with
nothing ticked and says what it did."""

import pytest
from django.urls import reverse

from apps.contacts.bulk import SELECTED_KEY
from apps.contacts.models import Contact
from apps.contacts.views import PENDING_TOAST_KEY
from apps.folders.models import Folder
from apps.intakes.models import Intake
from apps.matters.models import Matter

pytestmark = pytest.mark.django_db


@pytest.fixture
def people(client):
    """Three unsorted contacts, the list the page opens on."""
    return [Contact.objects.create(name=name) for name in ("Ann", "Bea", "Cy")]


def _tick(client, *contacts):
    for contact in contacts:
        client.post(reverse("contacts:bulk-toggle", args=[contact.id]))


def _toast(client):
    return client.session[PENDING_TOAST_KEY]["message"]


def test_ticking_a_name_puts_the_bulk_tools_in_the_toolbar(client, people):
    response = client.post(reverse("contacts:bulk-toggle", args=[people[0].id]))

    body = response.content.decode()
    assert response.context["selected_ids"] == {people[0].id}
    assert 'id="contacts-toolbar"' in body
    assert "data-key-add" not in body
    assert reverse("contacts:bulk-move") in body
    assert reverse("contacts:bulk-delete") in body
    # Nobody ticked came from an intake, so there is no Intake menu
    assert reverse("contacts:bulk-intake-status") not in body

    # Ticked again, it is unticked, and the toolbar holds the add button
    response = client.post(reverse("contacts:bulk-toggle", args=[people[0].id]))
    assert response.context["selected_ids"] == set()
    assert 'id="contacts-toolbar"' not in response.content.decode()
    assert "data-key-add" in response.content.decode()


def test_the_intake_menu_shows_when_a_ticked_contact_came_from_one(client, people):
    intake = Intake.objects.create(name="Ann", status="Accepted")
    Contact.objects.filter(pk=people[0].pk).update(intake=intake)

    body = client.post(
        reverse("contacts:bulk-toggle", args=[people[0].id])
    ).content.decode()

    assert reverse("contacts:bulk-intake-status") in body
    assert "Not the Client" in body


def test_a_range_ticks_every_name_posted(client, people):
    response = client.post(
        reverse("contacts:bulk-range"), {"ids": [str(p.id) for p in people[:2]]}
    )
    assert response.context["selected_ids"] == {people[0].id, people[1].id}


def test_select_all_ticks_the_list_then_none(client, people):
    url = reverse("contacts:bulk-all")
    assert client.post(url).context["selected_ids"] == {p.id for p in people}
    assert client.post(url).context["selected_ids"] == set()


def test_a_tick_counts_only_in_the_list_on_show(client, people):
    """A ticked contact that the list no longer holds is not acted on."""
    folder = Folder.objects.create(app="contacts", name="Vendors")
    _tick(client, *people)
    Contact.objects.filter(pk=people[2].pk).update(folder=folder)

    client.post(reverse("contacts:bulk-delete"))

    assert list(Contact.objects.values_list("name", flat=True)) == ["Cy"]


def test_move_to_a_folder_and_back_to_unsorted(client, people):
    folder = Folder.objects.create(app="contacts", name="Vendors")
    _tick(client, people[0], people[1])

    response = client.post(reverse("contacts:bulk-move"), {"folder": folder.id})

    assert response.headers["HX-Redirect"] == reverse("contacts:index")
    assert Contact.objects.filter(folder=folder).count() == 2
    assert _toast(client) == "Moved 2 contacts to Vendors."
    assert client.session[SELECTED_KEY] == []


def test_set_intake_status_passes_over_contacts_with_no_intake(client, people):
    intake = Intake.objects.create(name="Ann", status="Accepted")
    Contact.objects.filter(pk=people[0].pk).update(intake=intake)
    _tick(client, people[0], people[1])

    client.post(reverse("contacts:bulk-intake-status"), {"status": "Not the Client"})

    intake.refresh_from_db()
    assert intake.status == "Not the Client"
    assert _toast(client) == "Set 1 intake to Not the Client. 1 contact had no intake."


def test_an_unknown_intake_status_changes_nothing(client, people):
    intake = Intake.objects.create(name="Ann", status="Accepted")
    Contact.objects.filter(pk=people[0].pk).update(intake=intake)
    _tick(client, people[0])

    client.post(reverse("contacts:bulk-intake-status"), {"status": "Whatever"})

    intake.refresh_from_db()
    assert intake.status == "Accepted"


def test_set_intake_status_needs_the_intakes_permission(client, user, people):
    type(user).objects.filter(pk=user.pk).update(perm_intakes=False, role="STAFF")
    _tick(client, people[0])

    response = client.post(
        reverse("contacts:bulk-intake-status"), {"status": "Unresponsive"}
    )

    assert response.status_code == 403


def test_delete_keeps_a_contact_the_firm_must_keep(client, people):
    Matter.objects.create(name="Ann's Matter", status="Open", client=people[0])
    _tick(client, *people)

    client.post(reverse("contacts:bulk-delete"))

    assert list(Contact.objects.values_list("name", flat=True)) == ["Ann"]
    message = _toast(client)
    assert message.startswith("Deleted 2 contacts. 1 contact kept")
    assert message.endswith("Ann.")
