"""An event with no party (one posted from an invitation) has a Party
ghost button on the matter Events tab, not the word None."""

import pytest
from django.urls import reverse

from apps.calendar.models import Event

pytestmark = pytest.mark.django_db


def test_missing_party_is_a_ghost_button(client, user, matter):
    Event.objects.create(
        user=user,
        matter=matter,
        party=None,
        date="2026-01-01",
        status="Pending",
        description="Imported from Google",
    )
    # The tab opens on the calendar; the Party cell is in the list view.
    client.get(reverse("matters:events-view-mode", args=[matter.id, "list"]))
    response = client.get(reverse("matters:events", args=[matter.id]))
    assert response.status_code == 200
    assert "Imported from Google" in response.content.decode()
    assert ">None<" not in response.content.decode()
    assert 'title="Set the party"' in response.content.decode()
