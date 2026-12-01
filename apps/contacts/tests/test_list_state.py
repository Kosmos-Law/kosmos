"""The Contacts page's rail (the client lists and folders, kept in the
session; a first visit opens on the current clients), the search over
every contact by name, company, email and phone, and the rule that a
contact opened at its address is in the names beside it.
"""

import re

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


def _everyone(client):
    """The rail on All contacts, as a click on it leaves it."""
    _set(client, contacts_folder="all", contacts_client_status=None)


@pytest.fixture
def loose(user):
    return Contact.objects.create(user=user, name="Loose Leaf")


# -----------------------------------------------------
# the filters
# -----------------------------------------------------
def test_a_first_visit_opens_on_the_current_clients(
    client, contact, loose, practice_area
):
    Matter.objects.create(
        name="Open One", status="Open", client=contact, practice_area=practice_area
    )

    response = client.get(reverse("contacts:index"))

    assert _names(response) == [contact.name]
    assert response.context["folder"] == "all"
    assert response.context["clients"] == "Current"


def test_all_contacts_is_every_contact(client, contact, loose):
    response = client.post(reverse("contacts:filter"), {"folder": "all"})

    assert set(_names(response)) == {contact.name, loose.name}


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

    response = client.get(reverse("contacts:results"), {"q": "vance"})

    assert sorted(_names(response)) == ["Bea Ortiz", "Cal Rhee"]


def test_search_matches_every_word(client, user):
    Contact.objects.create(user=user, name="Ada Vance")
    Contact.objects.create(user=user, name="Ada Lowe")

    response = client.get(reverse("contacts:results"), {"q": "ada vance"})

    assert _names(response) == ["Ada Vance"]


def test_search_matches_a_phone_typed_with_punctuation(client, user):
    Contact.objects.create(user=user, name="Dee Park", phone2="4045550123")

    response = client.get(reverse("contacts:results"), {"q": "(404) 555-0123"})

    assert _names(response) == ["Dee Park"]


def test_search_looks_through_every_contact(client, contact, user, folder):
    """Whatever the rail has picked: a search is how a contact is found
    without knowing where it was filed."""
    Contact.objects.create(user=user, name=f"{contact.name} Elsewhere")
    _set(client, contacts_folder=folder.id, contacts_client_status="Former")

    response = client.get(reverse("contacts:results"), {"q": contact.name})

    assert set(_names(response)) == {contact.name, f"{contact.name} Elsewhere"}
    assert "Search results" in response.content.decode()


def test_a_pick_in_the_rail_leaves_the_search(client, contact, loose, folder):
    client.get(reverse("contacts:results"), {"q": loose.name})

    response = client.post(reverse("contacts:filter"), {"folder": folder.id})

    assert response.context["query"] == ""
    assert _names(response) == [contact.name]


def test_enter_opens_the_first_match(client, contact):
    response = client.get(
        reverse("contacts:results"), {"q": contact.name, "enter": "1"}
    )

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


# -----------------------------------------------------
# pages
# -----------------------------------------------------
@pytest.fixture
def many(user):
    return Contact.objects.bulk_create(
        Contact(user=user, name=f"Paged {n:03}") for n in range(95)
    )


def test_the_table_is_paged(client, many):
    _everyone(client)
    response = client.get(reverse("contacts:index"))

    assert len(response.context["contacts"]) == 40
    assert response.context["pagination"].paginator.num_pages == 3
    assert response.context["pagination"].paginator.count == 95


def test_a_change_of_page_is_kept_and_shown(client, many):
    change = reverse(
        "management:change-page",
        kwargs={
            "session_key": "contacts_pagination",
            "trigger_key": "contactsPageChanged",
            "page": 2,
        },
    )
    _everyone(client)
    assert client.get(change).headers["HX-Trigger"] == "contactsPageChanged"

    response = client.get(reverse("contacts:results"))

    assert _names(response)[0] == "Paged 040"


def test_a_page_of_a_search_stays_on_the_search(client, many, user):
    Contact.objects.create(user=user, name="Someone Else")
    client.get(reverse("contacts:results"), {"q": "paged"})
    _set(client, contacts_pagination=3)

    response = client.get(reverse("contacts:results"))

    assert _names(response)[0] == "Paged 080"
    assert "Someone Else" not in _names(response)


def test_a_new_search_starts_at_its_first_page(client, many):
    _set(client, contacts_pagination=3)

    response = client.get(reverse("contacts:results"), {"q": "paged"})

    assert _names(response)[0] == "Paged 000"


def test_a_change_of_folder_starts_at_the_first_page(client, many):
    _set(client, contacts_pagination=3)

    response = client.post(reverse("contacts:filter"), {"folder": "all"})

    assert _names(response)[0] == "Paged 000"


def test_a_full_load_drops_the_search(client, many, user):
    _everyone(client)
    Contact.objects.create(user=user, name="Someone Else")
    client.get(reverse("contacts:results"), {"q": "paged"})

    response = client.get(reverse("contacts:index"))

    assert response.context["query"] == ""
    assert response.context["pagination"].paginator.count == 96


def test_a_contact_opened_at_its_address_is_on_its_page(client, many):
    response = client.get(reverse("contacts:select", args=[many[85].id]))

    assert many[85] in response.context["contacts"]
    assert response.context["pagination"].number == 3


# -----------------------------------------------------
# the panel is always there
# -----------------------------------------------------
def test_the_page_opens_the_tables_first_contact(client, contact, loose):
    _everyone(client)
    response = client.get(reverse("contacts:index"))

    first = response.context["contacts"][0]
    assert response.context["contact"] == first
    assert response.context["auto_opened"] is True
    assert b"data-auto-opened" in response.content


def test_a_contact_at_its_address_is_not_auto_opened(client, contact):
    response = client.get(reverse("contacts:select", args=[contact.id]))

    assert "auto_opened" not in response.context
    assert b"data-auto-opened" not in response.content


def test_an_empty_table_leaves_the_panel_empty(client):
    response = client.get(reverse("contacts:index"))

    assert "contact" not in response.context


# -----------------------------------------------------
# client badges
# -----------------------------------------------------
def test_a_clients_badge_names_its_list(client, contact, practice_area):
    Matter.objects.create(
        name="Open One", status="Open", client=contact, practice_area=practice_area
    )
    _everyone(client)

    body = client.get(reverse("contacts:index")).content.decode()

    assert 'badge-purple">Current client</span>' in body


def test_on_a_client_list_the_badges_are_left_off(client, contact, practice_area):
    Matter.objects.create(
        name="Open One", status="Open", client=contact, practice_area=practice_area
    )

    response = client.post(
        reverse("contacts:filter"), {"folder": "all", "clients": "Current"}
    )

    assert _names(response) == [contact.name]
    assert "client-badge" not in response.content.decode()


def test_the_menus_choose_one_at_a_time(client, folder):
    """A folder puts the client list back to every contact, and a client
    list puts the folder back to all folders."""
    body = client.post(
        reverse("contacts:filter"), {"folder": folder.id, "clients": "Current"}
    ).content.decode()

    assert f'{{"folder": "{folder.id}", "clients": ""}}' in body
    assert '{"folder": "all", "clients": "Current"}' in body
    assert '"clients": "Current"}' not in body.replace(
        '{"folder": "all", "clients": "Current"}', ""
    )


def test_the_rail_counts_each_list_and_marks_the_one_picked(client, many, folder):
    _set(client, contacts_folder=folder.id, contacts_client_status=None)

    body = client.get(reverse("contacts:index")).content.decode()

    assert '<span class="contacts-rail-name">All contacts</span>' in body
    assert '<span class="contacts-rail-count">95</span>' in body
    assert body.count("contacts-rail-item active") == 1
    assert f'"folder": "{folder.id}", "clients": ""}}' in body
    # The names' head says which list they are
    assert re.search(rf'<th class="name">\s*{folder.name}\s*</th>', body)


def test_a_search_counts_what_it_found(client, many):
    found = client.get(reverse("contacts:results"), {"q": "paged 00"}).content.decode()

    assert 'data-count="10"' in found
