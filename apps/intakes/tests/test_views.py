import pytest
from django.urls import reverse
from pytest_django.asserts import assertTemplateUsed

from apps.intakes.models import Intake, Note
from apps.matters.models import PracticeArea

pytestmark = pytest.mark.django_db


def test_index(client):
    response = client.get("/intakes/")
    assert response.status_code == 200
    response = client.get(reverse("intakes:list"))
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/list-table.html")
    assert response.context["app"] == "intakes"


def test_detail(client, intake):
    response = client.get(f"/intakes/{intake.id}")
    assert response.status_code == 301


def test_intake_add_get(client):
    response = client.get("/intakes/add")
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/form.html")
    assert response.context["add"]


def test_intake_add_post(client, intake_data):
    response = client.post("/intakes/add", intake_data)
    assert response.status_code == 204
    found = Intake.objects.filter(name=intake_data["name"]).first()
    assert found


def test_intake_edit_get(client, intake):
    response = client.get(f"/intakes/{intake.id}/edit")
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/form.html")


def test_intake_edit_post(client, intake, practice_area):
    data = {
        "date": "2020-01-01",
        "name": "Desmond Tutu",
        "address": "225 Paper Street, Porbandar, India",
        "phone": "123.456.7890",
        "email": "tutu@example.com",
        "practice_area": practice_area.id,
        "channel": "Internet",
        "status": "Open",
    }
    response = client.post(f"/intakes/{intake.id}/edit", data)
    assert response.status_code == 204
    found = Intake.objects.filter(name="Desmond Tutu").exists()
    assert found


def test_intake_delete(client, intake):
    response = client.post(f"/intakes/{intake.id}/delete")
    assert response.status_code == 302
    found = Intake.objects.filter(pk=intake.id).exists()
    assert not found


def test_filter_new(client):
    response = client.get("/intakes/filter-intakes")
    assert response.status_code == 200
    assertTemplateUsed("intakes/intake-filter.html")


def test_filter_update(client):
    data = {
        "status": "Pending",
        "date_from": "",
        "date_to": "",
        "area": "",
        "order_by": "date",
        "limit": "",
        "channel": "",
    }
    response = client.post("/intakes/filter-intakes", data)
    assert response.status_code == 204
    response = client.get("/intakes/filter-intakes")
    assert response.context["form"]["status"].value() == "Pending"


def test_filter_quick(client):
    data = {"order_by": "date"}
    response = client.post("/intakes/filter-intakes", data)
    assert response.status_code == 204
    response = client.get("/intakes/filter-intakes")
    assert response.context["form"]["order_by"].value() == ["date"]


def test_note_add_get(client, intake):
    response = client.get(f"/intakes/{intake.id}/add-note")
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/form_note.html")
    assert response.context["add"]


def test_note_add_post(client, intake, note_data):
    response = client.post(f"/intakes/{intake.id}/add-note", note_data)
    assert response.status_code == 204
    found = Note.objects.filter(intake=intake).first()
    assert found


def test_note_edit_get(client, note):
    response = client.get(f"/intakes/{note.id}/edit-note")
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/form_note.html")


def test_note_edit_post(client, user, intake, note):
    data = {
        "user": user.id,
        "intake": intake.id,
        "date": "2022-12-28",
        "time": "00:00",
        "type": "Boundary Dispute",
        "details": "",
    }
    response = client.post(f"/intakes/{note.id}/edit-note", data)
    assert response.status_code == 204
    found = Note.objects.filter(type="Boundary Dispute").exists()
    assert found


def test_note_delete(client, note):
    response = client.post(f"/intakes/{note.id}/delete-note")
    assert response.status_code == 204
    found = Note.objects.filter(pk=note.id).exists()
    assert not found


def test_intake_edit_practice_area(client, intake):
    # Create a new practice area to change to
    title_pa = PracticeArea.objects.create(name="Title", is_active=True)
    response = client.post(f"/intakes/edit-practice-area/{intake.id}/{title_pa.id}")
    assert response.status_code == 200
    assertTemplateUsed(response, "intakes/intake-practice-area.html")
    intake.refresh_from_db()
    assert intake.practice_area.name == "Title"


# -----------------------------------------------------
# edge case tests - nonexistent records
# -----------------------------------------------------
def test_intake_edit_nonexistent(client):
    response = client.get("/intakes/99999/edit")
    assert response.status_code == 404


def test_intake_delete_nonexistent(client):
    response = client.post("/intakes/99999/delete")
    assert response.status_code == 404


def test_note_edit_nonexistent(client):
    response = client.get("/intakes/99999/edit-note")
    assert response.status_code == 404


def test_note_delete_nonexistent(client):
    # Note delete uses .filter().delete() which succeeds silently for nonexistent
    response = client.post("/intakes/99999/delete-note")
    assert response.status_code == 204


def test_default_filter_highlights_open_chip(client):
    """First visit seeds the Open default; its quick-filter chip must show
    selected, matching how tasks/time seed filter_label with the default."""
    response = client.get("/intakes/list/")
    assert response.status_code == 200
    content = response.content.decode()
    open_chip = content.split('hx-post="/intakes/quick-filter-status/Open"')[0]
    assert "toggle-active" in open_chip.rsplit("quick-status", 1)[1]


def test_detail_shows_status_badge_priority_and_contact_links(client, intake):
    """The detail's status is a badge that opens the menu, its priority is
    spelled out in the table, and the email and phone are links."""
    intake.email = "client@example.com"
    intake.phone = "4045551234"
    intake.importance = 5
    intake.save()
    response = client.get(reverse("intakes:detail", args=[intake.id]))
    html = response.content.decode()
    assert response.status_code == 200
    assert "app-badge" in html
    assert "badge=lg" in html
    assert "<th>Priority</th>" in html
    assert "High" in html
    assert 'href="mailto:client@example.com"' in html
    assert 'href="tel:' in html


def test_status_change_from_detail_comes_back_as_badge(client, intake):
    """The list's status cell stays a plain control; the detail asks for
    its badge back."""
    url = reverse("intakes:edit-status", kwargs={"pk": intake.id, "status": "Pending"})
    plain = client.post(url).content.decode()
    assert "app-badge" not in plain
    badge = client.post(url + "?badge=1").content.decode()
    assert "badge-yellow" in badge
    intake.refresh_from_db()
    assert intake.status == "Pending"


def test_map_buttons_only_for_street_addresses():
    from apps.management.templatetags.phone_numbers import is_street_address

    assert is_street_address("454 Hillcrest Avenue NE")
    assert not is_street_address("someone@example.com")
    assert not is_street_address("Candler Park")
    assert not is_street_address(None)


def test_list_shows_status_badge_and_dialable_phone(client, intake):
    intake.phone = "4045551234"
    intake.channel = "Unknown"
    intake.save()
    html = client.get(reverse("intakes:list")).content.decode()
    assert "app-badge badge-blue" in html
    assert "?badge=1" in html
    assert 'href="tel:' in html
    assert "intake-channel" not in html
    # Status sits beside the name, ahead of the phone
    body = html.split("<tbody>")[1]
    assert body.index("intake-status") < body.index("intake-phone")


def test_status_badge_keeps_its_size_through_a_change(client, intake):
    url = reverse("intakes:edit-status", kwargs={"pk": intake.id, "status": "Pending"})
    small = client.post(url + "?badge=1").content.decode()
    assert "app-badge" in small and "app-badge-lg" not in small
    assert "app-badge-lg" in client.post(url + "?badge=lg").content.decode()
    assert "app-badge" not in client.post(url + "?badge=<script>").content.decode()


def test_closed_chip_lists_every_closed_status(client):
    for status in ("Open", "Pending", "Accepted", "Referred Out", "Unresponsive"):
        Intake.objects.create(name=f"{status} Person", status=status)
    assert client.post(reverse("intakes:quick-filter-closed")).status_code == 204
    html = client.get(reverse("intakes:list")).content.decode()
    assert "Referred Out Person" in html and "Unresponsive Person" in html
    assert "Open Person" not in html and "Accepted Person" not in html
    closed_chip = html.split('hx-post="/intakes/quick-filter-closed"')[0]
    assert "toggle-active" in closed_chip.rsplit("quick-status", 1)[1]
    # Another chip takes over cleanly
    client.post(reverse("intakes:quick-filter-status", args=["Open"]))
    html = client.get(reverse("intakes:list")).content.decode()
    assert "Open Person" in html and "Referred Out Person" not in html
