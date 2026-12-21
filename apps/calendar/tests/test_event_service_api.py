"""The event service functions behind the MCP server's list_events,
read_event and update_event tools."""

from datetime import date, time

import pytest
from django.core import mail

from apps.accounts.api_auth import ApiError
from apps.accounts.models import CustomUser
from apps.calendar import event_api as api
from apps.calendar.models import Event, EventGuest
from apps.matters.models import Matter
from utils.middleware import get_current_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def other():
    return CustomUser.objects.create(
        username="dana",
        first_name="Dana",
        last_name="Whitfield",
        email="dana@example.com",
    )


@pytest.fixture
def limited():
    """A user who sees only the matters they are a member of."""
    return CustomUser.objects.create(
        username="lim", email="lim@example.com", perm_all_matters=False
    )


@pytest.fixture
def hearing(user, matter):
    return Event.objects.create(
        user=user,
        matter=matter,
        date=date(2026, 12, 20),
        start_time=time(10, 0),
        end_time=time(11, 30),
        description="Status hearing",
        location="Courtroom 4",
        status="Pending",
    )


@pytest.fixture
def invited(hearing, settings):
    """The hearing with a guest an invitation has gone out to."""
    settings.CALENDAR_INBOUND_ADDRESS = "calendar@firm.example"
    EventGuest.objects.create(event=hearing, email="guest@elsewhere.example")
    return hearing


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestList:
    def test_events_on_matters_and_the_firm_s_in_the_days_asked(
        self, user, matter, hearing
    ):
        firm = Event.objects.create(
            date=date(2026, 12, 22), description="Office closed"
        )
        Event.objects.create(date=date(2027, 3, 1), description="Far off")
        trial = Event.objects.create(
            matter=matter,
            date=date(2026, 12, 10),
            end_date=date(2026, 12, 21),
            description="Trial week",
        )
        result = api.list_events(user, "2026-12-20", "2026-12-31")
        assert result["count"] == 3
        lines = result["text"].splitlines()
        assert lines[0] == (
            f"- [event:{trial.id}] [2026-12-10 through 2026-12-21] Trial week "
            "[Sample Test Matter]"
        )
        assert lines[1] == (
            f"- [event:{hearing.id}] [2026-12-20 10:00-11:30] Status hearing "
            "(Courtroom 4) [Sample Test Matter]"
        )
        assert lines[2] == f"- [event:{firm.id}] [2026-12-22] Office closed [Firm]"

    def test_an_event_on_a_matter_the_user_cannot_see_is_left_out(
        self, limited, hearing
    ):
        assert api.list_events(limited, "2026-12-01", "2026-12-31")["count"] == 0

    def test_bad_days_are_refused(self, user):
        assert refusal(api.list_events, user, "soon", None).status == 400
        assert refusal(api.list_events, user, "2026-12-20", "2026-12-01").status == 400
        assert refusal(api.list_events, user, "2026-01-01", "2028-01-01").status == 400


class TestRead:
    def test_fields_under_their_tool_names(self, user, other, hearing):
        hearing.assignees.add(other)
        text = api.read_event(user, hearing.id)["text"]
        assert text.startswith(f"# Status hearing [event:{hearing.id}]")
        assert "date: 2026-12-20" in text
        assert "start_time: 10:00" in text and "end_time: 11:30" in text
        assert f"matter: Sample Test Matter [id {hearing.matter_id}]" in text
        assert "assigned_to: Dana Whitfield" in text
        assert "location: Courtroom 4" in text
        assert "Guests" not in text

    def test_guests_and_the_warning_that_they_would_be_emailed(self, user, invited):
        text = api.read_event(user, invited.id)["text"]
        assert "## Guests (1)" in text
        assert "- guest@elsewhere.example: Invited" in text
        assert "update_event refuses" in text

    def test_unknown_or_out_of_reach_is_404(self, user, limited, hearing):
        assert refusal(api.read_event, user, 999999).status == 404
        assert refusal(api.read_event, user, "abc").status == 404
        assert refusal(api.read_event, limited, hearing.id).status == 404


class TestUpdate:
    def test_only_the_named_fields_change(self, user, hearing):
        result = api.update_event(
            user, hearing.id, {"date": "2026-12-22", "location": "Courtroom 9"}
        )
        assert result["changed"] == ["date", "location"]
        assert "- date: 2026-12-20 -> 2026-12-22" in result["message"]
        assert "- location: Courtroom 4 -> Courtroom 9" in result["message"]
        hearing.refresh_from_db()
        assert (hearing.date, hearing.location) == (date(2026, 12, 22), "Courtroom 9")
        assert (hearing.start_time, hearing.end_time) == (time(10, 0), time(11, 30))
        assert hearing.description == "Status hearing"

    def test_the_acting_user_is_on_the_record_and_then_forgotten(
        self, user, other, hearing
    ):
        api.update_event(other, hearing.id, {"status": "Complete"})
        hearing.refresh_from_db()
        assert hearing.user == other and hearing.updated_by == other
        assert hearing.history.first().history_user == other
        assert get_current_user() is None

    def test_moving_the_start_carries_the_end(self, user, hearing):
        result = api.update_event(user, hearing.id, {"start_time": "14:00"})
        assert result["changed"] == ["start_time", "end_time"]
        hearing.refresh_from_db()
        assert (hearing.start_time, hearing.end_time) == (time(14, 0), time(15, 30))

    def test_a_start_that_would_run_past_midnight_asks_for_the_end(self, user, hearing):
        error = refusal(api.update_event, user, hearing.id, {"start_time": "23:00"})
        assert error.status == 400 and "end_time" in error.message

    def test_clearing_the_start_makes_it_all_day(self, user, hearing):
        api.update_event(user, hearing.id, {"start_time": None})
        hearing.refresh_from_db()
        assert (hearing.start_time, hearing.end_time) == (None, None)

    def test_a_start_on_an_all_day_event_runs_an_hour(self, user, event):
        api.update_event(user, event.id, {"start_time": "09:30"})
        event.refresh_from_db()
        assert (event.start_time, event.end_time) == (time(9, 30), time(10, 30))

    def test_an_end_date_on_the_date_is_dropped_and_one_before_refused(
        self, user, hearing
    ):
        api.update_event(user, hearing.id, {"end_date": "2026-12-22"})
        hearing.refresh_from_db()
        assert hearing.end_date == date(2026, 12, 22)
        api.update_event(user, hearing.id, {"end_date": "2026-12-20"})
        hearing.refresh_from_db()
        assert hearing.end_date is None
        assert (
            refusal(api.update_event, user, hearing.id, {"end_date": "2026-12-01"})
        ).status == 400

    def test_the_whole_list_of_assignees_is_replaced(self, user, other, hearing):
        hearing.assignees.add(user)
        result = api.update_event(user, hearing.id, {"assigned_to": ["dana"]})
        assert "- assigned to: Ollie -> Dana Whitfield" in result["message"]
        assert list(hearing.assignees.all()) == [other]
        result = api.update_event(user, hearing.id, {"assigned_to": []})
        assert "(nobody: the firm's)" in result["message"]
        assert not hearing.assignees.exists()

    def test_an_unknown_assignee_is_refused_with_the_names(self, user, other, hearing):
        error = refusal(
            api.update_event, user, hearing.id, {"assigned_to": ["dana", "Dan"]}
        )
        assert error.status == 400 and "Dana Whitfield" in error.message
        assert not hearing.assignees.exists()

    def test_moving_between_a_matter_and_the_firm(self, user, hearing, practice_area):
        second = Matter.objects.create(
            name="Second Matter", status="Open", practice_area=practice_area
        )
        closed = Matter.objects.create(
            name="Old Matter", status="Closed", practice_area=practice_area
        )
        result = api.update_event(user, hearing.id, {"matter_id": second.id})
        assert "- matter: Sample Test Matter -> Second Matter" in result["message"]
        assert (
            refusal(api.update_event, user, hearing.id, {"matter_id": closed.id})
        ).status == 400
        result = api.update_event(user, hearing.id, {"matter_id": None})
        assert "- matter: Second Matter -> Firm" in result["message"]
        hearing.refresh_from_db()
        assert hearing.matter is None

    def test_a_matter_the_user_cannot_see_is_refused(self, limited, matter):
        event = Event.objects.create(date=date(2026, 12, 20), description="Firm one")
        error = refusal(api.update_event, limited, event.id, {"matter_id": matter.id})
        assert error.status == 400

    def test_the_text_fields_set_and_clear(self, user, hearing):
        api.update_event(
            user,
            hearing.id,
            {
                "meeting_url": "https://zoom.example/j/1",
                "details": "Passcode 1234",
                "party": "Judge Ito",
                "location": "",
            },
        )
        hearing.refresh_from_db()
        assert hearing.meeting_url == "https://zoom.example/j/1"
        assert hearing.details == "Passcode 1234"
        assert (hearing.party, hearing.location) == ("Judge Ito", None)
        api.update_event(user, hearing.id, {"meeting_url": None, "details": ""})
        hearing.refresh_from_db()
        assert (hearing.meeting_url, hearing.details) == ("", "")

    @pytest.mark.parametrize(
        "entry",
        [
            {"description": "abc"},
            {"description": "x" * 256},
            {"description": 5},
            {"date": None},
            {"date": "tomorrow"},
            {"start_time": "ten"},
            {"end_time": "09:00"},
            {"status": "Done"},
            {"matter_id": "abc"},
            {"assigned_to": "dana"},
            {"location": "x" * 256},
            {"party": "x" * 51},
            {"meeting_url": "zoom"},
            {"event_type": "Zoom"},
            {"user": 3},
            {"ical_uid": "x"},
        ],
    )
    def test_a_bad_value_refuses_the_whole_edit(self, user, hearing, entry):
        error = refusal(
            api.update_event, user, hearing.id, {"location": "Elsewhere", **entry}
        )
        assert error.status == 400
        hearing.refresh_from_db()
        assert hearing.location == "Courtroom 4"

    def test_nothing_to_change_saves_nothing(self, user, hearing):
        before = hearing.history.count()
        result = api.update_event(
            user, hearing.id, {"date": "2026-12-20", "start_time": "10:00"}
        )
        assert result["changed"] == []
        assert hearing.history.count() == before

    def test_an_old_event_s_odd_times_do_not_block_another_field(self, user, event):
        Event.objects.filter(pk=event.pk).update(end_time=time(9, 0))
        assert api.update_event(user, event.id, {"status": "Complete"})["changed"] == [
            "status"
        ]

    def test_out_of_reach_is_404(self, limited, hearing):
        assert (
            refusal(api.update_event, limited, hearing.id, {"status": "Missed"})
        ).status == 404


class TestGuests:
    def test_a_change_the_guests_would_be_emailed_is_refused(self, user, invited):
        error = refusal(
            api.update_event,
            user,
            invited.id,
            {"date": "2026-12-22", "status": "Complete"},
        )
        assert error.status == 409
        assert "1 guest" in error.message and "date" in error.message
        invited.refresh_from_db()
        assert (invited.date, invited.status) == (date(2026, 12, 20), "Pending")
        assert mail.outbox == []

    def test_what_the_guests_were_not_told_may_change(self, user, other, invited):
        result = api.update_event(
            user, invited.id, {"status": "Complete", "assigned_to": ["dana"]}
        )
        assert result["changed"] == ["status", "assigned_to"]
        assert mail.outbox == []
        assert invited.guests.get().status == "needs-action"

    def test_with_no_calendar_address_nobody_is_emailed_so_the_edit_goes(
        self, user, invited, settings
    ):
        settings.CALENDAR_INBOUND_ADDRESS = ""
        assert api.update_event(user, invited.id, {"date": "2026-12-22"})["changed"]
        assert mail.outbox == []


def test_told_to_guests_is_what_an_invitation_tells(hearing):
    """The fields update_event will not change on an event with guests are
    the ones invitations.details() watches: a field added to one and not
    the other would change under the guests without their hearing of it."""
    from apps.calendar import invitations

    hearing.end_date = date(2026, 12, 21)
    hearing.meeting_url = "https://zoom.example/j/1"
    hearing.details = "Passcode 1234"
    told = invitations.details(hearing)
    assert sorted(map(str, told)) == sorted(
        str(getattr(hearing, name)) for name in api.TOLD_TO_GUESTS
    )


class TestDelete:
    def test_the_message_gives_the_event_as_it_read(self, user, hearing):
        result = api.delete_event(user, hearing.id)
        assert "[2026-12-20 10:00-11:30] Status hearing" in result["message"]
        assert not Event.objects.exists()

    def test_an_event_whose_guests_would_be_emailed_is_refused(self, user, invited):
        error = refusal(api.delete_event, user, invited.id)
        assert error.status == 409 and "1 guest" in error.message
        assert Event.objects.filter(pk=invited.id).exists()
        assert mail.outbox == []

    def test_with_no_calendar_address_nobody_would_be_emailed(
        self, user, hearing, settings
    ):
        settings.CALENDAR_INBOUND_ADDRESS = ""
        EventGuest.objects.create(event=hearing, email="guest@elsewhere.example")
        assert api.delete_event(user, hearing.id)["deleted"]
        assert mail.outbox == []

    def test_an_event_out_of_reach_is_a_404(self, limited, hearing):
        assert refusal(api.delete_event, limited, hearing.id).status == 404
        assert Event.objects.filter(pk=hearing.id).exists()
