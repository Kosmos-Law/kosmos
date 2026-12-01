import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateNotUsed, assertTemplateUsed

from apps.contacts.models import Contact
from apps.matters.models import Relationship, Role

pytestmark = pytest.mark.django_db


def test_index(client, folder, contact):
    session = client.session
    session["contacts_folder"] = "all"
    session.save()

    response = client.get(reverse("contacts:index"))

    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/list.html")
    # On All contacts: every contact, and the first open beside them
    assert contact in response.context["contacts"]
    assert response.context["contact"] == contact


def test_select_opens_the_contact(client, folder, contact):
    response = client.get(f"/contacts/{contact.id}")

    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/panel.html")
    assert response.context["contact"] == contact


def test_the_panel_alone(client, contact):
    response = client.get(reverse("contacts:panel", args=[contact.id]))

    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/panel.html")
    assertTemplateNotUsed(response, "contacts/list.html")


@pytest.mark.parametrize("tab", ["details", "matters", "trust", "intake", "related"])
def test_the_old_tabs_go_to_the_contact(client, contact, tab):
    response = client.get(f"/contacts/{contact.id}/{tab}")

    assert response.status_code == 302
    assert response["Location"] == reverse("contacts:select", args=[contact.id])


def test_add_get(client, folder, contact):
    response = client.get("/contacts/add")

    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/form.html")


def test_add_post(client, folder, contact_data):
    response = client.post("/contacts/add", contact_data)
    assert response.status_code == 302
    found = Contact.objects.filter(name=contact_data["name"]).first()
    assert found


def test_edit_get(client, contact):
    response = client.get(f"/contacts/{contact.id}/edit")
    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/form.html")


def test_edit_post(client, folder, contact):
    data = {
        "folder": folder.id,
        "name": "Descartes",
        "phone1": "440.555.6000",
    }

    response = client.post(f"/contacts/{contact.id}/edit", data)
    assert response.status_code == 302

    found = Contact.objects.filter(name="Descartes").exists()
    assert found


def test_delete(client, contact):
    response = client.delete(f"/contacts/{contact.id}/delete")
    assert response.status_code == 204
    found = Contact.objects.filter(pk=contact.id).exists()
    assert not found


def test_assign_get(client, contact):
    response = client.get(f"/contacts/{contact.id}/assign")
    assert response.status_code == 200
    assertTemplateUsed(response, "contacts/assign.html")


def test_assign_post(client, contact, matter, group, role):
    data = {"matter_id": matter.id, "group_id": group.id, "role_id": role.id}
    response = client.post(f"/contacts/{contact.id}/assign/store", data)
    assert response.status_code == 302


def test_remove_post(client, contact, matter, group, role):
    data = {"matter_id": matter.id, "group_id": group.id, "role_id": role.id}
    client.post(f"/contacts/{contact.id}/assign/store", data)

    rel = Relationship.objects.filter(contact=contact, matter=matter).latest("id")
    data = {"relationship_id": rel.id}
    response = client.post("/contacts/remove/store", data)

    assert response.status_code == 302


def test_add_intake(client, intake, contact, folder):
    folder.id = 313
    folder.save()
    contact.folder = folder
    contact.save()
    response = client.get(f"/contacts/{intake.id}/add_intake")
    assert response.status_code == 200


# -----------------------------------------------------
# matters on the panel - one row per part
# -----------------------------------------------------
def test_the_panel_lists_each_part_once(client, contact, matter, group, role):
    """A client carries a Client-role row on its own matter (the mirror
    Matter.save() writes), and may hold another role besides. The panel
    shows each part once: a second Client row would read as a duplicate."""
    matter.client = contact
    matter.save()
    Relationship.objects.create(matter=matter, contact=contact, group=group, role=role)
    second_role = Role.objects.create(name="Guardian")
    Relationship.objects.create(
        matter=matter, contact=contact, group=group, role=second_role
    )

    response = client.get(reverse("contacts:select", args=[contact.id]))

    rows = response.context["matter_rows"]
    assert [(row.matter, row.role.name) for row in rows] == [
        (matter, "Client"),
        (matter, "Guardian"),
    ]
    # The client's own row is the matter's to change, not the panel's
    assert [row.removable for row in rows] == [False, True]


def test_the_panel_shows_a_client_matter_without_a_relationship_row(
    client, contact, matter
):
    """Matter.client is canonical: a matter whose client mirror never landed
    still belongs on the panel."""
    matter.client = contact
    matter.save()
    Relationship.objects.filter(matter=matter, contact=contact).delete()

    response = client.get(reverse("contacts:select", args=[contact.id]))

    rows = response.context["matter_rows"]
    assert [row.matter for row in rows] == [matter]
    assert not rows[0].removable


# -----------------------------------------------------
# edge case tests - nonexistent records
# -----------------------------------------------------
def test_select_nonexistent(client):
    response = client.get("/contacts/99999")
    assert response.status_code == 404


def test_edit_nonexistent(client):
    response = client.get("/contacts/99999/edit")
    assert response.status_code == 404


def test_delete_nonexistent(client):
    response = client.delete("/contacts/99999/delete")
    assert response.status_code == 404


def test_the_address_is_one_block_to_copy(client, contact):
    """Name, company and address as plain lines in one element, so a
    selection of it pastes as a mailing block."""
    contact.company = "Vance Holdings"
    contact.address = "1 Main St\nAtlanta, GA 30303"
    contact.save()

    body = client.get(f"/contacts/{contact.id}").content.decode()

    block = body.split('<div class="contact-address-block">', 1)[1].split("</div>", 1)[
        0
    ]
    assert block == f"{contact.name}\nVance Holdings\n1 Main St\nAtlanta, GA 30303"
