"""The event form opens short: the fields seldom filled wait under More
options. Party is one of them, and may be left unset."""

from datetime import date

import pytest

from apps.calendar.forms import EventForm
from apps.calendar.models import Event

pytestmark = pytest.mark.django_db


def _names(fields):
    return [field.name for field in fields]


def test_a_new_event_shows_five_fields_and_keeps_the_rest_folded():
    form = EventForm()
    assert _names(form.main_fields) == [
        "matter",
        "assignees",
        "description",
        "date",
        "start_time",
        "end_time",
    ]
    assert _names(form.more_fields) == [
        "status",
        "end_date",
        "party",
        "location",
        "meeting_url",
        "details",
    ]
    assert not form.more_open
    html = form.render()
    assert html.count('<details class="form-more event-section span3"') == 2
    assert 'name="party"' in html
    assert '<option value="" selected>Not set</option>' in html


def test_a_new_event_opens_with_matter_empty():
    html = EventForm().render()
    assert 'placeholder="Type a matter"' in html
    assert 'value="No matter"' not in html


def test_editing_keeps_status_in_view():
    event = Event.objects.create(
        date=date(2030, 3, 4), description="Hearing on motion", status="Pending"
    )
    form = EventForm(instance=event)
    assert "status" in _names(form.main_fields)
    assert "status" not in _names(form.more_fields)
    assert not form.more_open


def test_folded_more_options_says_what_it_holds():
    """One section is open at a time, so an event that uses More options
    still opens on Event; the folded line names the fields in use."""
    event = Event.objects.create(
        date=date(2030, 3, 4),
        description="Hearing on motion",
        location="Courtroom 4",
        details="Bring the exhibits",
    )
    form = EventForm(instance=event)
    assert not form.more_open
    assert form.more_summary == "Location, Details"
    assert '<span class="form-more-hint">Location, Details</span>' in form.render()


def test_the_sections_share_a_name_so_one_is_open_at_a_time():
    html = EventForm().render()
    assert html.count('name="event-sections"') == 2
    assert html.count("open data-open>") == 1


def test_more_options_opens_on_an_error_inside_it():
    form = EventForm(
        {
            "date": "2030-03-04",
            "end_date": "2030-03-01",
            "status": "Pending",
            "description": "Hearing on motion",
        }
    )
    assert not form.is_valid()
    assert form.more_open


def test_saving_sets_party():
    event = Event.objects.create(
        date=date(2030, 3, 4),
        description="Hearing on motion",
        party="Client",
    )
    form = EventForm(
        {
            "date": "2030-03-05",
            "status": "Complete",
            "description": "Hearing moved",
            "party": "Opposing",
        },
        instance=event,
    )
    assert form.is_valid(), form.errors
    form.save()
    event.refresh_from_db()
    assert (event.party, event.status) == ("Opposing", "Complete")


def test_party_left_unset_saves_as_none():
    form = EventForm(
        {"date": "2030-03-05", "status": "Pending", "description": "Hearing moved"}
    )
    assert form.is_valid(), form.errors
    assert form.save().party is None


def test_folded_more_options_names_party():
    event = Event.objects.create(
        date=date(2030, 3, 4), description="Response due", party="Opposing"
    )
    assert EventForm(instance=event).more_summary == "Party"


def test_a_party_from_outside_the_list_survives_the_form():
    event = Event.objects.create(
        date=date(2030, 3, 4), description="Deposition", party="Acme Corp"
    )
    html = EventForm(instance=event).render()
    assert '<option value="Acme Corp" selected>Acme Corp</option>' in html
