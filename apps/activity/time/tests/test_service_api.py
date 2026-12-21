"""The activity service functions behind the MCP server's
list_time_entries, update_time_entry, delete_time_entry and add_expense
tools."""

from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.api_auth import ApiError
from apps.accounts.models import CustomUser
from apps.activity import api
from apps.activity.expenses.models import ExpenseEntry
from apps.activity.models import ActivityCategory
from apps.activity.time.models import TimeEntry
from apps.invoicing.invoices.models import Invoice

pytestmark = pytest.mark.django_db


@pytest.fixture
def other():
    return CustomUser.objects.create(username="dana", email="dana@example.com")


@pytest.fixture
def limited():
    return CustomUser.objects.create(
        username="lim", email="lim@example.com", perm_all_matters=False
    )


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestList:
    def test_the_user_s_own_entries_on_the_days_asked(self, user, other, matter, entry):
        today = timezone.localdate()
        mine = TimeEntry.objects.create(
            user=user,
            matter=matter,
            date=today,
            actions="Draft motion",
            hours=1,
            rate=300,
        )
        TimeEntry.objects.create(
            user=other, matter=matter, date=today, actions="Theirs", hours=1, rate=200
        )
        result = api.list_time_entries(user)
        assert result["count"] == 1
        assert result["text"].splitlines()[0] == (
            f"- [time:{mine.id}] [{today}] Draft motion — 1.0h @ $300/hr ($300.00) "
            "[Sample Test Matter]"
        )
        older = api.list_time_entries(user, "2020-01-01", "2020-01-31")
        assert f"[time:{entry.id}]" in older["text"]

    def test_bad_dates(self, user):
        assert refusal(api.list_time_entries, user, "soon").status == 400
        assert (
            refusal(api.list_time_entries, user, "2026-02-01", "2026-01-01").status
            == 400
        )


class TestUpdate:
    def test_only_the_named_fields_change_and_approval_is_asked_again(
        self, user, entry
    ):
        result = api.update_time_entry(
            user, entry.id, {"hours": 0.54, "actions": "Call with client re: offer"}
        )
        entry.refresh_from_db()
        assert entry.hours == Decimal("0.5")
        assert entry.actions == "Call with client re: offer"
        assert (entry.rate, entry.comp, entry.needs_approval) == (300, False, True)
        assert "- hours: 0.2 -> 0.5" in result["message"]
        assert "needs approval" in result["message"]
        assert entry.history.first().history_user == user

    def test_category_is_one_of_the_matter_s(self, user, matter, entry):
        ActivityCategory.objects.create(matter=matter, name="Discovery")
        api.update_time_entry(user, entry.id, {"category": "discovery"})
        entry.refresh_from_db()
        assert entry.category.name == "Discovery"
        error = refusal(api.update_time_entry, user, entry.id, {"category": "Trial"})
        assert error.status == 400 and "Discovery" in error.message
        api.update_time_entry(user, entry.id, {"category": None})
        entry.refresh_from_db()
        assert entry.category is None

    def test_rate_comp_and_matter_are_not_claude_s(self, user, entry):
        for field in ("rate", "comp", "matter_id", "entered"):
            error = refusal(api.update_time_entry, user, entry.id, {field: 1})
            assert error.status == 400 and "Unknown field" in error.message

    def test_another_user_s_entry_is_refused_unless_admin(self, user, other, entry):
        assert (
            refusal(api.update_time_entry, other, entry.id, {"hours": 1}).status == 403
        )
        assert refusal(api.delete_time_entry, other, entry.id).status == 403
        other.role = "ADMIN"
        other.save()
        assert api.update_time_entry(other, entry.id, {"hours": 1})["changed"] == [
            "hours"
        ]

    def test_an_invoiced_entry_is_left_alone_even_on_a_draft(self, user, matter, entry):
        entry.invoice = Invoice.objects.create(
            matter=matter, date_limit=date(2020, 1, 31), date_issued=date(2020, 2, 1)
        )
        entry.save()
        error = refusal(api.update_time_entry, user, entry.id, {"hours": 1})
        assert error.status == 409 and "DRAFT" in error.message
        assert refusal(api.delete_time_entry, user, entry.id).status == 409
        entry.refresh_from_db()
        assert entry.hours == Decimal("0.2")

    def test_out_of_reach_is_a_404(self, limited, entry):
        assert (
            refusal(api.update_time_entry, limited, entry.id, {"hours": 1}).status
            == 404
        )
        assert refusal(api.delete_time_entry, limited, entry.id).status == 404


def test_delete_gives_the_entry_as_it_read(user, entry):
    result = api.delete_time_entry(user, entry.id)
    assert "Call with client — 0.2h @ $300/hr" in result["message"]
    assert not TimeEntry.objects.exists()


class TestExpense:
    def test_add(self, user, matter):
        result = api.create_expense(
            user,
            matter.id,
            {
                "description": "Complaint filing fee",
                "amount": 402,
                "category": "Filing Fee",
            },
        )
        expense = ExpenseEntry.objects.get(pk=result["id"])
        assert expense.amount == Decimal("402.00") and expense.user == user
        assert expense.date == timezone.localdate()
        assert (expense.comp, expense.entered, expense.invoice) == (False, False, None)
        assert "**Filing Fee: Complaint filing fee** ($402.00)" in result["message"]

    def test_refusals_save_nothing(self, user, limited, matter):
        good = {"description": "Process server", "amount": 85}
        for entry in (
            {**good, "amount": 0},
            {**good, "amount": 10000},
            {**good, "amount": "about fifty"},
            {**good, "category": "Lunch"},
            {**good, "description": "x"},
            {"description": "No amount given"},
        ):
            assert refusal(api.create_expense, user, matter.id, entry).status == 400
        assert refusal(api.create_expense, limited, matter.id, good).status == 404
        assert refusal(api.create_expense, user, 0, good).status == 404
        assert not ExpenseEntry.objects.exists()
