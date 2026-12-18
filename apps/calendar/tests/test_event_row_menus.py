"""Party and Duration on an event's list row are menus that set them: on
the Calendar list and on a matter's Events tab."""

from datetime import date, time

import pytest
from django.urls import reverse

from apps.calendar.models import Event

pytestmark = pytest.mark.django_db


@pytest.fixture
def hearing(user, matter):
    return Event.objects.create(
        user=user,
        matter=matter,
        date=date(2030, 1, 1),
        start_time=time(9, 0),
        end_time=time(10, 0),
        status="Pending",
        description="Hearing on motion",
    )


def _list(client):
    client.post(reverse("calendar:view-mode", args=["list"]))
    return client.get(reverse("calendar:list")).content.decode()


def test_a_missing_party_is_a_ghost_button_not_none(client, hearing):
    html = _list(client)
    assert "Hearing on motion" in html
    assert ">None<" not in html
    assert 'title="Set the party"' in html
    assert '<i class="icon-plus"></i> Party' in html
    assert reverse("calendar:set-party", args=[hearing.id]) in html


def test_the_party_menu_sets_and_clears(client, hearing):
    url = reverse("calendar:set-party", args=[hearing.id])
    response = client.post(url, {"party": "Opposing"})
    assert response.status_code == 204
    assert response["HX-Trigger"] == "eventsChanged"
    hearing.refresh_from_db()
    assert hearing.party == "Opposing"

    client.post(url, {"party": ""})
    hearing.refresh_from_db()
    assert hearing.party is None


def test_an_unknown_party_is_refused(client, hearing):
    url = reverse("calendar:set-party", args=[hearing.id])
    assert client.post(url, {"party": "Judge"}).status_code == 400


def test_the_matter_tab_has_both_menus_and_its_own_trigger(client, hearing, matter):
    client.post(reverse("matters:events-view-mode", args=[matter.id, "list"]))
    html = client.get(reverse("matters:events", args=[matter.id])).content.decode()
    party_url = reverse("calendar:set-party-matter", args=[hearing.id, matter.id])
    duration_url = reverse("calendar:set-duration-matter", args=[hearing.id, matter.id])
    assert party_url in html
    assert duration_url in html
    assert html.index('<th class="duration">') < html.index('<th class="party">')

    response = client.post(party_url, {"party": "Client"})
    assert response["HX-Trigger"] == "matterEventChanged"
    assert client.post(
        reverse("calendar:set-party-matter", args=[hearing.id, matter.id + 1]),
        {"party": "Client"},
    ).status_code in (403, 404)


def test_the_duration_menu_moves_the_end_time(client, hearing):
    html = _list(client)
    assert "1 hr" in html
    url = reverse("calendar:set-duration", args=[hearing.id])
    assert client.post(url, {"minutes": "90"}).status_code == 204
    hearing.refresh_from_db()
    assert hearing.end_time == time(10, 30)
    assert "1.5 hrs" in _list(client)


@pytest.mark.parametrize("minutes", ["", "abc", "45", "-60"])
def test_a_duration_off_the_menu_is_refused(client, hearing, minutes):
    url = reverse("calendar:set-duration", args=[hearing.id])
    assert client.post(url, {"minutes": minutes}).status_code == 400


def test_a_duration_past_midnight_is_not_offered_and_refused(client, hearing):
    hearing.start_time, hearing.end_time = time(22, 0), time(23, 0)
    hearing.save()
    html = _list(client)
    assert '{"minutes": "60"}' in html
    assert '{"minutes": "180"}' not in html
    url = reverse("calendar:set-duration", args=[hearing.id])
    assert client.post(url, {"minutes": "180"}).status_code == 400


def test_an_all_day_event_has_a_ghost_button_that_sets_days(client, hearing):
    url = reverse("calendar:set-duration", args=[hearing.id])
    hearing.start_time = hearing.end_time = None
    hearing.save()
    html = _list(client)
    assert '<i class="icon-plus"></i> Duration' in html
    assert '{"days": "3"}' in html
    assert '{"minutes": "60"}' not in html
    assert client.post(url, {"minutes": "60"}).status_code == 400

    assert client.post(url, {"days": "3"}).status_code == 204
    hearing.refresh_from_db()
    assert hearing.end_date == date(2030, 1, 3)
    html = _list(client)
    assert 'aria-label="Duration: 3 days"' in html

    assert client.post(url, {"days": "1"}).status_code == 204
    hearing.refresh_from_db()
    assert hearing.end_date is None


def test_a_timed_event_on_one_day_does_not_take_days(client, hearing):
    url = reverse("calendar:set-duration", args=[hearing.id])
    assert client.post(url, {"days": "3"}).status_code == 400
    assert client.post(url, {"days": "6"}).status_code == 400


def test_a_timed_event_over_days_chooses_days(client, hearing):
    hearing.end_date = date(2030, 1, 2)
    hearing.save()
    url = reverse("calendar:set-duration", args=[hearing.id])
    assert client.post(url, {"days": "5"}).status_code == 204
    hearing.refresh_from_db()
    assert (hearing.end_date, hearing.end_time) == (date(2030, 1, 5), time(10, 0))
