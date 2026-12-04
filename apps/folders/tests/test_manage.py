"""The Manage folders dialog: every contacts folder with its count, added,
renamed and deleted in place, each change redrawing the list and telling
the dialog the page needs a reload when it closes."""

import pytest
from django.urls import reverse

from apps.contacts.models import Contact
from apps.folders.models import Folder

pytestmark = pytest.mark.django_db


@pytest.fixture
def experts():
    return Folder.objects.create(app="contacts", name="Experts")


@pytest.fixture
def vendors():
    return Folder.objects.create(app="contacts", name="Vendors")


def _set(client, **values):
    session = client.session
    for key, value in values.items():
        session[key] = value
    session.save()


def test_the_dialog_lists_folders_with_counts(client, user, experts, vendors):
    Contact.objects.create(user=user, folder=experts, name="Ada Vance")
    Contact.objects.create(user=user, folder=experts, name="Bo Reyes")

    response = client.get(reverse("folders:manage"))

    assert response.status_code == 200
    counts = {f.name: f.contact_count for f in response.context["folders"]}
    assert counts == {"Experts": 2, "Vendors": 0}
    assert "Manage Folders" in response.content.decode()


def test_the_dialog_lists_only_contacts_folders(client, experts):
    Folder.objects.create(app="checklists", name="Templates")
    names = [f.name for f in client.get(reverse("folders:manage")).context["folders"]]
    assert names == ["Experts"]


def test_adding_a_folder(client):
    response = client.post(reverse("folders:add"), {"name": "  Witnesses "})

    assert Folder.objects.filter(app="contacts", name="Witnesses").exists()
    assert response["HX-Trigger"] == "folders-changed"
    assert response.context["focus_add"]


def test_a_folder_needs_a_name(client):
    response = client.post(reverse("folders:add"), {"name": "   "})

    assert not Folder.objects.exists()
    assert response.context["error"]
    assert "HX-Trigger" not in response


def test_a_link_cannot_add_a_folder(client):
    assert client.get(reverse("folders:add")).status_code == 405


def test_renaming_a_folder(client, experts):
    response = client.post(
        reverse("folders:rename", args=[experts.id]), {"name": "Expert Witnesses"}
    )

    experts.refresh_from_db()
    assert experts.name == "Expert Witnesses"
    assert response["HX-Trigger"] == "folders-changed"


def test_a_rename_to_nothing_is_refused(client, experts):
    response = client.post(reverse("folders:rename", args=[experts.id]), {"name": ""})

    experts.refresh_from_db()
    assert experts.name == "Experts"
    assert response.context["error"]


def test_deleting_moves_the_contacts_to_another_folder(client, user, experts, vendors):
    ada = Contact.objects.create(user=user, folder=experts, name="Ada Vance")

    response = client.post(
        reverse("folders:delete", args=[experts.id]), {"move_to": vendors.id}
    )

    assert not Folder.objects.filter(pk=experts.pk).exists()
    ada.refresh_from_db()
    assert ada.folder == vendors
    assert response["HX-Trigger"] == "folders-changed"


def test_deleting_moves_the_contacts_to_unsorted_by_default(client, user, experts):
    ada = Contact.objects.create(user=user, folder=experts, name="Ada Vance")

    client.post(reverse("folders:delete", args=[experts.id]), {"move_to": ""})

    ada.refresh_from_db()
    assert ada.folder is None


def test_the_open_folder_is_followed_to_where_its_contacts_went(
    client, user, experts, vendors
):
    ada = Contact.objects.create(user=user, folder=experts, name="Ada Vance")
    _set(client, contacts_selected_folder_id=experts.id, selected_contact_id=ada.id)

    client.post(reverse("folders:delete", args=[experts.id]), {"move_to": vendors.id})

    assert client.session["contacts_selected_folder_id"] == vendors.id
    assert client.session["selected_contact_id"] == ada.id


def test_a_folder_cannot_move_its_contacts_into_itself(client, user, experts):
    ada = Contact.objects.create(user=user, folder=experts, name="Ada Vance")

    client.post(reverse("folders:delete", args=[experts.id]), {"move_to": experts.id})

    ada.refresh_from_db()
    assert ada.folder is None


def test_the_sidebar_opens_the_dialog(client, experts):
    body = client.get(reverse("contacts:index")).content.decode()
    assert reverse("folders:manage") in body
    # The rows carry no menus of their own
    assert (
        "icon-ellipsis-vertical"
        not in body.split('id="folders"')[1].split("contacts-list")[0]
    )


def test_the_sidebar_counts_folders_unsorted_and_clients(client, user, experts):
    Contact.objects.create(user=user, folder=experts, name="Ada Vance")
    Contact.objects.create(user=user, name="Bo Reyes")

    context = client.get(reverse("contacts:index")).context

    counts = {f.name: f.contact_count for f in context["folders"]}
    assert counts["Experts"] == 1
    assert (
        context["unsorted_count"] == Contact.objects.filter(folder__isnull=True).count()
    )
    assert [status for status, _ in context["client_lists"]] == [
        "Pending",
        "Current",
        "Former",
    ]
