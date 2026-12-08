"""The Deadline Calculator answers in one line as the days are typed: the
date to keep, or a message for an entry it cannot use, never a server
error. It lives inside Add and Edit Event and in a panel on the toolbar."""

import pytest
from django.urls import NoReverseMatch, reverse

from apps.matters.models import Matter

pytestmark = pytest.mark.django_db

URL = "calendar:deadline-results"


def _post(client, **data):
    return client.post(reverse(URL), {"initial_date": "2030-03-04"} | data)


def test_deadline_is_calculated(client):
    response = _post(client, days="30")

    assert response.status_code == 200
    body = response.content.decode()
    assert "Wed, Apr 3, 2030" in body
    assert "2030-04-03" in body


def test_a_weekend_runs_to_the_next_court_day(client):
    """The answer is the date to keep, and the button puts that date in
    the event's Date."""
    # 2030-03-04 is a Monday; five days on is a Saturday
    body = _post(client, days="5").content.decode()
    assert "Mon, Mar 11, 2030" in body
    assert "2030-03-11" in body
    assert "Mar 9 is" in body


@pytest.mark.parametrize("days", ["", "  "])
def test_it_says_nothing_until_there_are_days(client, days):
    body = _post(client, days=days).content.decode()
    assert "Enter the days" in body
    assert "Days must" not in body
    assert "<button" not in body


@pytest.mark.parametrize("days", ["ten", "1.5"])
def test_unusable_days_show_a_message(client, days):
    response = _post(client, days=days)

    assert response.status_code == 200
    assert response.context["error"] == "Days must be a whole number."
    assert "Days must be a whole number." in response.content.decode()


def test_missing_start_date_shows_a_message(client):
    response = client.post(reverse(URL), {"initial_date": "", "days": "30"})

    assert response.status_code == 200
    assert response.context["error"] == "Enter a start date."


def test_days_past_the_calendar_show_a_message(client):
    response = _post(client, days="99999999")

    assert response.status_code == 200
    assert response.context["error"]


def test_the_event_form_opens_with_the_calculator_folded(client):
    body = client.get(reverse("calendar:add")).content.decode()
    assert '<details class="form-more event-section deadline-calculator"' in body


def test_the_toolbar_calculator_is_a_panel_not_a_dialog(client):
    with pytest.raises(NoReverseMatch):
        reverse("calendar:deadline-modal")
    body = client.get(reverse("calendar:index")).content.decode()
    assert "deadline-panel" in body
    assert 'name="panel"' in body


def test_the_panel_answer_opens_add_event_on_the_date(client):
    body = _post(client, days="30", panel="1").content.decode()
    assert f'hx-get="{reverse("calendar:add")}?date=2030-04-03"' in body
    assert "d.value" not in body


def test_the_panel_on_a_matter_adds_the_event_to_that_matter(client):
    matter = Matter.objects.create(name="Panel Matter", status="Open")
    body = _post(client, days="30", panel="1", matter=str(matter.id)).content.decode()
    url = reverse("calendar:add-matter-origin", args=[matter.id, "matters"])
    assert f'hx-get="{url}?date=2030-04-03"' in body
