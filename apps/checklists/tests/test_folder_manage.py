"""The Folders dialog: the checklist folders are managed in one dialog that
every folder change returns to, and the toolbar's folder menu picks a
folder without toggling it off again."""

import pytest
from django.urls import reverse

from apps.checklists.models import ChecklistFolder, ChecklistTemplate

pytestmark = pytest.mark.django_db

TRIGGER = "checklistsChanged"


def test_dialog_lists_the_whole_tree_with_counts_and_paths(client):
    parent = ChecklistFolder.objects.create(name="Litigation")
    child = ChecklistFolder.objects.create(name="Discovery", parent=parent)
    ChecklistTemplate.objects.create(name="Depo prep", folder=child)

    response = client.get(reverse("checklists:folders-manage"))

    assert response.status_code == 200
    assert "HX-Trigger" not in response.headers
    names = [(n["folder"].name, n["level"]) for n in response.context["folders"]]
    assert names == [("Litigation", 0), ("Discovery", 1)]
    counts = {
        n["folder"].name: n["folder"].template_count
        for n in response.context["folders"]
    }
    assert counts == {"Litigation": 0, "Discovery": 1}
    paths = [n["path"] for n in response.context["folders"]]
    assert paths == ["Litigation", "Litigation / Discovery"]
    assert response.context["inbox_count"] == 0


def test_add_returns_to_the_dialog_and_reloads_the_list(client):
    parent = ChecklistFolder.objects.create(name="Litigation")

    response = client.post(
        reverse("checklists:folder-add"), {"name": "Discovery", "parent": parent.pk}
    )

    assert response.status_code == 200
    assert response.headers["HX-Trigger"] == TRIGGER
    assert "checklists/folder-manage.html" in [t.name for t in response.templates]
    added = ChecklistFolder.objects.get(name="Discovery")
    assert added.parent == parent
    assert added.depth == 1


def test_add_without_a_name_shows_the_error_and_changes_nothing(client):

    response = client.post(reverse("checklists:folder-add"), {"name": ""})

    assert response.status_code == 200
    assert "HX-Trigger" not in response.headers
    assert response.context["form"].errors
    assert not ChecklistFolder.objects.exists()


def test_edit_and_delete_return_to_the_dialog(client):
    admin = ChecklistFolder.objects.create(name="Admin")
    folder = ChecklistFolder.objects.create(name="Old")

    # The folder's dialog renames it and moves it (its parent) in one
    edited = client.post(
        reverse("checklists:folder-edit", args=[folder.pk]),
        {"name": "New", "parent": admin.pk},
    )
    folder.refresh_from_db()
    assert (folder.name, folder.parent, folder.depth) == ("New", admin, 1)

    deleted = client.delete(reverse("checklists:folder-delete", args=[folder.pk]))

    for response in (edited, deleted):
        assert response.status_code == 200
        assert response.headers["HX-Trigger"] == TRIGGER
        assert "checklists/folder-manage.html" in [t.name for t in response.templates]
    assert not ChecklistFolder.objects.filter(pk=folder.pk).exists()


def test_picking_the_open_folder_keeps_it_open(client):
    folder = ChecklistFolder.objects.create(name="Intake")
    url = reverse("checklists:folder-select", args=[folder.pk])

    client.get(url)
    client.get(url)

    assert client.session["checklists_selected_folder_id"] == folder.pk
