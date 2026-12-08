"""The calendar can show US federal holidays beside its events, and the
deadline calculator counts them as court holidays."""

from datetime import date

import pytest
from django.urls import reverse

from apps.calendar import holidays

pytestmark = pytest.mark.django_db

JULY = {"start": "2027-06-27", "end": "2027-08-07"}


def _menu(client):
    return client.get(reverse("calendar:overlays")).content.decode()


def _feed(client, params):
    return {
        row["id"]: row for row in client.get(reverse("calendar:feed"), params).json()
    }


def test_holidays_are_on_by_default(client):
    assert any(key.startswith("holiday-") for key in _feed(client, JULY))
    page = client.get(reverse("calendar:index"))
    assert page.context["show_holidays"] is True
    # nothing is off its default, so the menu's button does not read as set
    assert page.context["menu_active"] is False


def test_the_toggle(client):
    response = client.post(reverse("calendar:show-holidays", args=["off"]))

    assert response.status_code == 204
    assert response["HX-Trigger"] == "eventsChanged"
    page = client.get(reverse("calendar:index"))
    assert page.context["show_holidays"] is False
    assert page.context["menu_active"] is True
    assert reverse("calendar:show-holidays", args=["on"]) in _menu(client)

    client.post(reverse("calendar:show-holidays", args=["on"]))
    page = client.get(reverse("calendar:index"))
    assert page.context["show_holidays"] is True
    assert page.context["menu_active"] is False
    assert (
        client.post(reverse("calendar:show-holidays", args=["maybe"])).status_code
        == 400
    )


def test_the_holidays_in_the_range_show(client):
    feed = _feed(client, JULY)
    shown = {key for key in feed if key.startswith("holiday-")}

    # Independence Day 2027 is a Sunday, so the Monday is observed too
    assert shown == {"holiday-2027-07-04", "holiday-2027-07-05"}
    fourth = feed["holiday-2027-07-04"]
    assert fourth["title"] == "Independence Day"
    assert fourth["allDay"] is True
    assert fourth["start"] == "2027-07-04"
    assert fourth["className"] == "fc-event-holiday"
    assert fourth["editable"] is False
    assert fourth["extendedProps"] == {"kind": "holiday"}
    assert feed["holiday-2027-07-05"]["title"] == "Independence Day (observed)"


def test_the_matter_tab_shows_the_holidays_too(client, matter):
    feed = client.get(reverse("calendar:feed-matter", args=[matter.id]), JULY).json()

    assert any(row["id"].startswith("holiday-") for row in feed)

    client.post(reverse("calendar:show-holidays", args=["off"]))
    feed = client.get(reverse("calendar:feed-matter", args=[matter.id]), JULY).json()
    assert not any(row["id"].startswith("holiday-") for row in feed)


def test_the_matter_tab_has_the_overlays_menu_and_its_own_view_switch(client, matter):
    menu = client.get(
        reverse("calendar:overlays-matter", args=[matter.id])
    ).content.decode()
    to_list = reverse(
        "matters:events-view-mode", kwargs={"id": matter.id, "mode": "list"}
    )
    to_calendar = reverse(
        "matters:events-view-mode", kwargs={"id": matter.id, "mode": "calendar"}
    )
    tab = reverse("matters:events-index", kwargs={"id": matter.id})

    assert "Holidays" in menu and "My tasks" in menu
    assert reverse("calendar:filter") not in menu
    # the switch is a pair of buttons on the toolbar, not a row of the menu
    assert to_list not in menu
    page = client.get(tab).content.decode()
    assert "calendar-menu" in page and "fullcalendar-container" in page
    assert to_list in page and to_calendar in page

    # the list keeps the switch; the menu, whose overlays draw on the
    # grid, leaves with the calendar
    client.post(to_list)
    page = client.get(tab).content.decode()
    assert to_list in page and to_calendar in page
    assert "calendar-menu" not in page and "fullcalendar-container" not in page


def test_a_range_over_the_new_year_has_both_years():
    days = [row["start"] for row in holidays.feed(date(2026, 12, 20), date(2027, 1, 5))]

    assert days == ["2026-12-25", "2027-01-01"]


def test_the_menu_offers_the_toggle(client):
    assert reverse("calendar:show-holidays", args=["off"]) in _menu(client)
    assert "Holidays" in _menu(client)


def test_the_menu_offers_the_filter_and_the_toolbar_the_list_view(client):
    menu = _menu(client)

    assert reverse("calendar:filter") in menu
    # the view switch is a pair of buttons on the toolbar
    assert reverse("calendar:view-mode", args=["list"]) not in menu
    page = client.get(reverse("calendar:index")).content.decode()
    assert reverse("calendar:view-mode", args=["list"]) in page
    assert reverse("calendar:view-mode", args=["calendar"]) in page
    # the Filter row says when a filter is on
    assert "calendar-menu-note" not in menu
    client.post(reverse("calendar:filter"), {"status": "Complete", "order_by": "date"})
    assert "calendar-menu-note" in _menu(client)


# --- court days ------------------------------------------------------------


def test_court_days():
    assert holidays.is_court_day(date(2026, 11, 25))
    assert not holidays.is_court_day(date(2026, 11, 26))  # Thanksgiving
    assert not holidays.is_court_day(date(2026, 11, 28))  # Saturday
    assert holidays.next_court_day(date(2026, 11, 26)) == date(2026, 11, 27)
    assert holidays.next_court_day(date(2026, 7, 3)) == date(2026, 7, 6)
    assert holidays.name_of(date(2026, 7, 3)) == "Independence Day (observed)"


def test_a_deadline_on_a_holiday_runs_to_the_next_court_day(client):
    # 2026-11-01 + 25 days is Thanksgiving
    response = client.post(
        reverse("calendar:deadline-results"),
        {"initial_date": "2026-11-01", "days": "25"},
    )

    results = response.context["results"]
    assert results["holiday"] == "Thanksgiving Day"
    assert results["next_workday"] == date(2026, 11, 27)
    assert b"Fri, Nov 27, 2026" in response.content
    assert b"Thanksgiving Day" in response.content


def test_a_deadline_on_a_saturday_runs_to_monday(client):
    response = client.post(
        reverse("calendar:deadline-results"),
        {"initial_date": "2030-03-04", "days": "5"},
    )

    results = response.context["results"]
    assert results["deadline_weekday"] == "Saturday"
    assert results["holiday"] is None
    assert results["next_workday"] == date(2030, 3, 11)


def test_a_deadline_on_a_court_day_stands(client):
    response = client.post(
        reverse("calendar:deadline-results"),
        {"initial_date": "2030-03-04", "days": "1"},
    )

    assert response.context["results"]["next_workday"] is None


def test_the_list_views_toolbar_offers_the_filter_and_the_calendar(client):
    client.post(reverse("calendar:view-mode", args=["list"]))

    page = client.get(reverse("calendar:index")).content.decode()

    assert reverse("calendar:view-mode", args=["calendar"]) in page
    assert reverse("calendar:view-mode", args=["list"]) in page
    assert reverse("calendar:filter") in page
    # the overlays draw only on the grid, so the list has no menu for them
    assert "calendar-menu" not in page
    assert reverse("calendar:show-holidays", args=["off"]) not in page
