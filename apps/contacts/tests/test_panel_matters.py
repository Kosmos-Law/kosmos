"""The panel's matters, five a page: open ones first, the page kept for the
contact it was turned on and started over for another."""

import pytest
from django.urls import reverse

from apps.contacts.models import Contact
from apps.matters.models import Matter

pytestmark = pytest.mark.django_db


@pytest.fixture
def busy(user, practice_area):
    client_contact = Contact.objects.create(user=user, name="Busy Client")
    for n in range(23):
        Matter.objects.create(
            name=f"Closed {n:02}",
            status="Closed",
            client=client_contact,
            practice_area=practice_area,
        )
    Matter.objects.create(
        name="Zed Open",
        status="Open",
        client=client_contact,
        practice_area=practice_area,
    )
    return client_contact


def _panel(client, contact):
    return client.get(reverse("contacts:panel", args=[contact.id]))


def _names(response):
    return [row.matter.name for row in response.context["matter_rows"]]


def test_matters_are_five_a_page_open_first(client, busy):
    response = _panel(client, busy)

    assert len(_names(response)) == 5
    assert _names(response)[0] == "Zed Open"
    assert response.context["matter_count"] == 24
    assert response.context["matter_pages"].paginator.num_pages == 5


def test_a_change_of_page_reloads_the_panel(client, busy):
    _panel(client, busy)
    change = reverse(
        "management:change-page",
        kwargs={
            "session_key": "contact_matters_pagination",
            "trigger_key": "contactMattersChanged",
            "page": 3,
        },
    )

    assert client.get(change).headers["HX-Trigger"] == "contactMattersChanged"
    assert _names(_panel(client, busy))[0] == "Closed 09"


def test_another_contact_starts_at_its_first_page(client, busy, user, practice_area):
    other = Contact.objects.create(user=user, name="Other Client")
    Matter.objects.create(
        name="Other One", status="Open", client=other, practice_area=practice_area
    )
    session = client.session
    session["contact_matters_contact"] = busy.id
    session["contact_matters_pagination"] = 3
    session.save()

    assert _names(_panel(client, other)) == ["Other One"]


def test_the_full_page_keeps_the_tables_pages_apart(client, busy):
    """The page carries both the table's pagination and the matters'."""
    response = client.get(reverse("contacts:select", args=[busy.id]))

    assert response.context["pagination"].paginator.count >= 1
    assert response.context["matter_pages"].paginator.count == 24
    assert b"contact_matters_pagination" in response.content
