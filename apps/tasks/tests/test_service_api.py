"""The task service functions behind the MCP server's list_tasks,
read_task, update_task, add_task_note and update_task_note tools."""

from datetime import date

import pytest

from apps.accounts.api_auth import ApiError
from apps.accounts.models import CustomUser
from apps.checklists.models import Checklist, ChecklistItem
from apps.matters.models import Matter
from apps.tasks import api
from apps.tasks.models import Task, TaskNote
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
def note(task, other):
    return TaskNote.objects.create(
        task=task, user=other, date=date(2026, 12, 1), details="Left a voicemail"
    )


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestList:
    def test_the_user_s_unfinished_tasks_on_matters_and_on_none(
        self, user, other, task
    ):
        admin_task = Task.objects.create(
            user=user, description="Renew the bar card", status="In progress"
        )
        done = Task.objects.create(user=user, description="Done one", status="Complete")
        theirs = Task.objects.create(
            user=other, description="Not mine", status="Pending"
        )
        result = api.list_tasks(user)
        assert result["count"] == 2
        lines = result["text"].splitlines()
        assert lines[0] == (
            f"- [task:{task.id}] [Pending] P4: Read about Mohandas Gandhi "
            "(Due: 2024-12-07) [Sample Test Matter]"
        )
        assert lines[1] == (
            f"- [task:{admin_task.id}] [In progress] P4: Renew the bar card [Admin]"
        )
        assert f"task:{done.id}]" not in result["text"]
        assert f"task:{theirs.id}]" not in result["text"]

    def test_a_task_on_a_matter_the_user_cannot_see_is_left_out(self, limited, matter):
        Task.objects.create(
            user=limited, matter=matter, description="Hidden one", status="Pending"
        )
        assert api.list_tasks(limited)["count"] == 0


class TestRead:
    def test_fields_under_their_tool_names_and_the_notes(self, user, task, note):
        text = api.read_task(user, task.id)["text"]
        assert text.startswith(f"# Read about Mohandas Gandhi [task:{task.id}]")
        assert "status: Pending" in text
        assert "due: 2024-12-07" in text
        assert f"matter: Sample Test Matter [id {task.matter_id}]" in text
        assert "assigned_to: Ollie" in text
        assert f"- [note:{note.id}] 2026-12-01 Dana Whitfield: Left a voicemail" in text

    def test_unknown_or_out_of_reach_is_404(self, user, limited, task):
        assert refusal(api.read_task, user, 999999).status == 404
        assert refusal(api.read_task, user, "abc").status == 404
        assert refusal(api.read_task, limited, task.id).status == 404


class TestUpdate:
    def test_only_the_named_fields_change(self, user, task):
        result = api.update_task(
            user, task.id, {"due": "2026-12-20", "importance": 6, "status": "On hold"}
        )
        assert result["changed"] == ["status", "due", "importance"]
        assert "- due: 2024-12-07 -> 2026-12-20" in result["message"]
        task.refresh_from_db()
        assert task.date_due == date(2026, 12, 20)
        assert (task.importance, task.status) == (6, "On hold")
        assert task.description == "Read about Mohandas Gandhi"

    def test_the_acting_user_is_on_the_record_and_then_forgotten(self, user, task):
        api.update_task(user, task.id, {"description": "read about Nehru"})
        task.refresh_from_db()
        assert task.description == "Read about Nehru"
        assert task.updated_by == user
        assert task.history.first().history_user == user
        assert get_current_user() is None

    def test_complete_and_reopen_stamp_the_completion_date(self, user, task):
        api.update_task(user, task.id, {"status": "Complete"})
        task.refresh_from_db()
        assert task.date_completed is not None
        api.update_task(user, task.id, {"status": "Pending"})
        task.refresh_from_db()
        assert task.date_completed is None

    def test_an_unfinished_checklist_blocks_complete(self, user, task):
        checklist = Checklist.objects.create(task=task, name="Steps")
        ChecklistItem.objects.create(checklist=checklist, description="First")
        error = refusal(
            api.update_task, user, task.id, {"status": "Complete", "importance": 7}
        )
        assert error.status == 400
        task.refresh_from_db()
        assert (task.status, task.importance) == ("Pending", 4)

    def test_handing_a_task_over_names_the_assignor(self, user, other, task):
        result = api.update_task(user, task.id, {"assigned_to": "dana whitfield"})
        assert "- assigned to: Ollie -> Dana Whitfield" in result["message"]
        task.refresh_from_db()
        assert (task.user, task.assigned_by) == (other, user)

    def test_an_unknown_assignee_is_refused_with_the_names(self, user, other, task):
        error = refusal(api.update_task, user, task.id, {"assigned_to": "Dan"})
        assert error.status == 400
        assert "Dana Whitfield" in error.message

    def test_the_due_date_of_an_assigned_task_is_the_assignor_s(
        self, user, other, task
    ):
        Task.objects.filter(pk=task.pk).update(assigned_by=other)
        error = refusal(
            api.update_task, user, task.id, {"due": "2027-01-05", "importance": 7}
        )
        assert error.status == 403
        assert "Only Dana" in error.message
        task.refresh_from_db()
        assert (task.date_due, task.importance) == (date(2024, 12, 7), 4)
        # Anything but the date is still the holder's to change
        assert api.update_task(user, task.id, {"importance": 7})["changed"] == [
            "importance"
        ]

    def test_moving_between_a_matter_and_admin(self, user, task, practice_area):
        second = Matter.objects.create(
            user=user, name="Second Matter", status="Open", practice_area=practice_area
        )
        closed = Matter.objects.create(
            user=user, name="Old Matter", status="Closed", practice_area=practice_area
        )
        result = api.update_task(user, task.id, {"matter_id": second.id})
        assert "- matter: Sample Test Matter -> Second Matter" in result["message"]
        assert refusal(api.update_task, user, task.id, {"matter_id": closed.id})
        result = api.update_task(user, task.id, {"matter_id": None, "due": None})
        assert result["changed"] == ["due", "matter_id"]
        task.refresh_from_db()
        assert (task.matter, task.date_due) == (None, None)

    def test_a_matter_the_user_cannot_see_is_refused(self, limited, matter):
        task = Task.objects.create(user=limited, description="Admin one")
        error = refusal(api.update_task, limited, task.id, {"matter_id": matter.id})
        assert error.status == 400

    @pytest.mark.parametrize(
        "entry",
        [
            {"description": "abc"},
            {"description": "x" * 201},
            {"description": 5},
            {"status": "Done"},
            {"due": "next week"},
            {"importance": 9},
            {"importance": True},
            {"matter_id": "abc"},
            {"assigned_to": ""},
            {"date_completed": "2026-01-01"},
            {"folder": 3},
        ],
    )
    def test_a_bad_value_refuses_the_whole_edit(self, user, task, entry):
        error = refusal(api.update_task, user, task.id, {"importance": 6, **entry})
        assert error.status == 400
        task.refresh_from_db()
        assert task.importance == 4

    def test_nothing_to_change_saves_nothing(self, user, task):
        before = task.history.count()
        result = api.update_task(
            user, task.id, {"status": "Pending", "due": "2024-12-07"}
        )
        assert result["changed"] == []
        assert task.history.count() == before

    def test_out_of_reach_is_404(self, limited, task):
        assert (
            refusal(api.update_task, limited, task.id, {"importance": 6}).status == 404
        )


class TestNotes:
    def test_a_note_is_posted_as_the_acting_user_dated_now(self, user, task):
        result = api.create_note(user, task.id, {"details": "  Called the clerk.  "})
        note = TaskNote.objects.get(pk=result["id"])
        assert (note.task, note.user, note.details) == (task, user, "Called the clerk.")
        assert note.date is not None and note.time is not None
        assert note.created_by == user
        assert f"[note:{note.id}]" in result["message"]

    @pytest.mark.parametrize("details", ["", "   ", None, 5, "x" * 301])
    def test_a_note_needs_words_and_at_most_300_characters(self, user, task, details):
        assert (
            refusal(api.create_note, user, task.id, {"details": details}).status == 400
        )
        assert not TaskNote.objects.exists()

    def test_editing_a_note_keeps_its_author_and_date(self, user, other, note):
        result = api.update_note(user, note.id, {"details": "Left two voicemails"})
        assert result["changed"] is True
        assert "It read: Left a voicemail" in result["message"]
        note.refresh_from_db()
        assert note.details == "Left two voicemails"
        assert (note.user, note.date) == (other, date(2026, 12, 1))
        assert note.updated_by == user
        assert note.history.first().history_user == user

    def test_a_note_edit_that_changes_nothing_saves_nothing(self, user, note):
        before = note.history.count()
        result = api.update_note(user, note.id, {"details": "Left a voicemail"})
        assert result["changed"] is False
        assert note.history.count() == before

    def test_a_bad_note_edit_changes_nothing(self, user, note):
        assert refusal(api.update_note, user, note.id, {"details": ""}).status == 400
        assert refusal(api.update_note, user, note.id, {"details": "x" * 301})
        note.refresh_from_db()
        assert note.details == "Left a voicemail"

    def test_notes_out_of_reach_are_404(self, user, limited, task, note):
        assert (
            refusal(api.create_note, limited, task.id, {"details": "Hi"}).status == 404
        )
        assert (
            refusal(api.update_note, limited, note.id, {"details": "Hi"}).status == 404
        )
        assert refusal(api.update_note, user, 999999, {"details": "Hi"}).status == 404


class TestLimits:
    """One limit wherever a description or a note is typed or sent."""

    def test_the_description_limit_is_the_column_s_width(self):
        from apps.tasks.constants import DESCRIPTION_MAX_LENGTH
        from apps.tasks.forms import TaskForm

        assert Task._meta.get_field("description").max_length == DESCRIPTION_MAX_LENGTH
        widget = TaskForm().fields["description"].widget
        assert widget.attrs["maxlength"] == str(DESCRIPTION_MAX_LENGTH)

    def test_the_note_limit_is_the_note_form_s(self):
        from apps.tasks.constants import NOTE_MAX_LENGTH
        from apps.tasks.forms import TaskNoteForm

        widget = TaskNoteForm().fields["details"].widget
        assert widget.attrs["maxlength"] == str(NOTE_MAX_LENGTH) == str(api.NOTE_LIMIT)

    def test_claude_s_tools_state_the_same_limits(self):
        from apps.mcp.tools import TOOLS_BY_NAME

        for name in ("add_task", "update_task"):
            schema = TOOLS_BY_NAME[name].input_schema["properties"]["description"]
            assert (schema["minLength"], schema["maxLength"]) == (4, 200)
        for name in ("add_task_note", "update_task_note"):
            schema = TOOLS_BY_NAME[name].input_schema["properties"]["details"]
            assert schema["maxLength"] == 300

    def test_a_new_task_s_description_is_refused_not_cut(self, user):
        from apps.ai.api import create_task

        error = refusal(create_task, user, {"description": "x" * 201})
        assert error.status == 400 and "this is 201" in error.message
        assert refusal(create_task, user, {"description": "abc"}).status == 400
        assert not Task.objects.exists()
        assert create_task(user, {"description": "x" * 200})["id"]


class TestChecklist:
    @pytest.fixture
    def items(self, task):
        checklist = Checklist.objects.create(task=task, name="Steps")
        ChecklistItem.objects.create(
            checklist=checklist, description="Filing", item_type="section", order=0
        )
        first = ChecklistItem.objects.create(
            checklist=checklist, description="Draft it", order=1, depth=1
        )
        second = ChecklistItem.objects.create(
            checklist=checklist, description="File it", order=2, depth=1
        )
        return first, second

    def test_read_task_shows_the_items_with_handles(self, user, task, items):
        first, second = items
        text = api.read_task(user, task.id)["text"]
        assert "## Checklist: Steps (0 of 2 done)" in text
        assert "Filing:" in text
        assert f"  - [item:{first.id}] [ ] Draft it" in text

    def test_tick_and_untick(self, user, task, items):
        first, second = items
        result = api.check_item(user, first.id)
        first.refresh_from_db()
        assert first.is_complete and first.completed_by == user and first.completed_at
        assert "1 left on the checklist" in result["message"]
        assert api.check_item(user, first.id)["changed"] is False
        assert "finished" in api.check_item(user, second.id)["message"]
        assert api.update_task(user, task.id, {"status": "Complete"})["changed"]
        api.check_item(user, first.id, False)
        first.refresh_from_db()
        assert not first.is_complete and first.completed_by is None

    def test_a_section_heading_and_an_item_out_of_reach_are_404s(
        self, user, limited, task, items
    ):
        heading = ChecklistItem.objects.get(item_type="section")
        assert refusal(api.check_item, user, heading.id).status == 404
        assert refusal(api.check_item, limited, items[0].id).status == 404
        assert refusal(api.check_item, user, 0).status == 404


class TestDelete:
    def test_the_task_goes_with_its_notes_and_the_message_says_so(
        self, user, task, note
    ):
        result = api.delete_task(user, task.id)
        assert (
            f"[task:{task.id}] [Pending] P4: Read about Mohandas Gandhi"
            in result["message"]
        )
        assert "Deleted with it: 1 note." in result["message"]
        assert not Task.objects.exists() and not TaskNote.objects.exists()
        assert Task.history.filter(history_type="-").first().history_user == user

    def test_a_task_out_of_reach_is_a_404(self, limited, task):
        assert refusal(api.delete_task, limited, task.id).status == 404
        assert Task.objects.filter(pk=task.id).exists()
