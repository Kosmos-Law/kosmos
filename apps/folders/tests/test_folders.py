import pytest

from apps.contacts.models import Folder

pytestmark = pytest.mark.django_db


def test_string(folder_data):
    assert str(folder_data) == f"{folder_data.name}"


def test_content(folder_data):
    expected_values = {
        "app": "agenda",
        "name": "Current",
        "selected": 0,
        "active": 0,
    }
    for key, val in expected_values.items():
        assert getattr(folder_data, key) == val


def test_manage_lists_the_contacts_folders(client):
    Folder.objects.create(app="contacts", name="Experts")

    response = client.get("/folders/")

    assert response.status_code == 200
    assert [folder.name for folder in response.context["folders"]] == ["Experts"]


def test_adding_a_folder_comes_back_to_manage(client):
    response = client.post("/folders/add/", {"name": "Vendors"}, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    assert response.headers["HX-Trigger"] == "foldersChanged"
    assert "Vendors" in [folder.name for folder in response.context["folders"]]


def test_delete(client, folder_data):
    client.delete(f"/folders/delete/{folder_data.id}")
    found = Folder.objects.filter(id=folder_data.id).exists()
    assert not found
