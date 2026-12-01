"""The Contacts table's folder and client list, kept in the session; the
search over name, company, email and phone; and the rule that a contact
opened at its address is in the table beside it.
"""

import pytest
from django.urls import reverse

from apps.contacts.models import Contact
from apps.folders.models import Folder
from apps.matters.models import Matter

pytestmark = pytest.mark.django_db


def _state(client):
    session = client.session
    return (session.get("contacts_folder"), session.get("contacts_client_status"))


def _set(client, **values):
    session = client.session
    for key, value in values.items():
        session[key] = value
    session.save()


def _names(response):
    return [contact.name for contact in response.context["contacts"]]


@pytest.fixture
def loose(user):
    return Contact.objects.create(user=user, name="Loose Leaf")


# -----------------------------------------------------
# the filters
# -----------------------------------------------------
def test_the_table_starts_on_every_contact(client, contact, loose):
    response = client.get(reverse("contacts:index"))

    assert set(_names(response)) == {contact.name, loose.name}
    assert response.context["folder"] == "all"
    assert response.context["clients"] is None


def test_a_folder_is_chosen_and_kept(client, contact, loose, folder):
    response = client.post(reverse("contacts:filter"), {"folder": folder.id})

    assert _names(response) == [contact.name]
    assert _state(client) == (folder.id, None)
    assert _names(client.get(reverse("contacts:index"))) == [contact.name]


def test_unsorted_is_the_contacts_with_no_folder(client, contact, loose):
    response = client.post(reverse("contacts:filter"), {"folder": "unsorted"})

    assert _names(response) == [loose.name]


def test_a_folder_and_a_client_list_combine(
    client, contact, loose, folder, practice_area
):
    Matter.objects.create(
        name="Open One", status="Open", client=contact, practice_area=practice_area
    )
    Matter.objects.create(
        name="Loose One", status="Open", client=loose, practice_area=practice_area
    )

    response = client.post(
        reverse("contacts:filter"), {"folder": folder.id, "clients": "Current"}
    )

    assert _names(response) == [contact.name]
    assert response.context["contacts"][0].list_status == "Current"


def test_a_folder_of_another_app_is_not_found(client):
    elsewhere = Folder.objects.create(app="checklists", name="Templates")

    response = client.post(reverse("contacts:filter"), {"folder": elsewhere.id})

    assert response.status_code == 404


def test_a_stored_list_the_page_does_not_offer_is_dropped(client, loose):
    """A session saved before the redesign, or one naming a folder since
    deleted, comes back to every contact."""
    _set(client, contacts_client_status="Nonclient", contacts_folder=987654)

    response = client.get(reverse("contacts:index"))

    assert response.context["clients"] is None
    assert response.context["folder"] == "all"
    assert loose.name in _names(response)


# -----------------------------------------------------
# search
# -----------------------------------------------------
def test_search_matches_name_company_and_email(client, contact, loose, user):
    Contact.objects.create(user=user, name="Bea Ortiz", email="bea@vance.example")
    Contact.objects.create(user=user, name="Cal Rhee", company="Vance Holdings")

    response = client.get(reverse("contacts:rows"), {"q": "vance"})

    assert sorted(_names(response)) == ["Bea Ortiz", "Cal Rhee"]


def test_search_matches_every_word(client, user):
    Contact.objects.create(user=user, name="Ada Vance")
    Contact.objects.create(user=user, name="Ada Lowe")

    response = client.get(reverse("contacts:rows"), {"q": "ada vance"})

    assert _names(response) == ["Ada Vance"]


def test_search_matches_a_phone_typed_with_punctuation(client, user):
    Contact.objects.create(user=user, name="Dee Park", phone2="4045550123")

    response = client.get(reverse("contacts:rows"), {"q": "(404) 555-0123"})

    assert _names(response) == ["Dee Park"]


def test_search_keeps_to_the_folder(client, contact, user, folder):
    Contact.objects.create(user=user, name=f"{contact.name} Elsewhere")
    _set(client, contacts_folder=folder.id)

    response = client.get(reverse("contacts:rows"), {"q": contact.name})

    assert _names(response) == [contact.name]


def test_enter_opens_the_first_match(client, contact):
    response = client.get(reverse("contacts:rows"), {"q": contact.name, "enter": "1"})

    assert response.headers["HX-Redirect"] == reverse(
        "contacts:select", args=[contact.id]
    )


# -----------------------------------------------------
# a contact opened at its address is in the table
# -----------------------------------------------------
def test_opening_a_contact_the_table_shows_leaves_it_alone(client, contact, folder):
    _set(client, contacts_folder=folder.id)

    client.get(reverse("contacts:select", args=[contact.id]))

    assert _state(client) == (folder.id, None)


def test_opening_a_contact_from_another_folder_moves_to_its_folder(
    client, contact, folder
):
    other = Folder.objects.create(app="contacts", name="Vendors")
    _set(client, contacts_folder=other.id, contacts_client_status="Current")

    response = client.get(reverse("contacts:select", args=[contact.id]))

    assert _state(client) == (folder.id, None)
    assert contact in response.context["contacts"]


def test_opening_a_contact_with_no_folder_moves_to_every_contact(client, loose, folder):
    _set(client, contacts_folder=folder.id)

    response = client.get(reverse("contacts:select", args=[loose.id]))

    assert _state(client) == ("all", None)
    assert loose in response.context["contacts"]


def test_adding_a_contact_opens_it(client, folder):
    _set(client, contacts_folder="unsorted")

    response = client.post(
        "/contacts/add",
        {"name": "Filed Away", "folder": folder.id},
        HTTP_HX_REQUEST="true",
    )

    new = Contact.objects.get(name="Filed Away")
    assert response.status_code == 204
    assert response.headers["HX-Redirect"] == reverse("contacts:select", args=[new.id])
    page = client.get(response.headers["HX-Redirect"])
    assert new in page.context["contacts"]


def test_a_new_contact_starts_in_the_folder_the_table_is_on(client, folder):
    _set(client, contacts_folder=folder.id)

    response = client.get("/contacts/add")

    assert response.context["form"].initial["folder"] == folder.id
