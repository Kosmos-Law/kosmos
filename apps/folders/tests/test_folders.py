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


def test_select(client, folder_data):
    response = client.get(f"/folders/select/{folder_data.id}/")
    assert response.status_code == 302


def test_delete(client):
    folder = Folder.objects.create(app="contacts", name="Experts")
    client.delete(f"/folders/delete/{folder.id}")
    assert not Folder.objects.filter(id=folder.id).exists()


def test_delete_leaves_other_apps_folders_alone(client, folder_data):
    response = client.delete(f"/folders/delete/{folder_data.id}")
    assert response.status_code == 404
    assert Folder.objects.filter(id=folder_data.id).exists()
