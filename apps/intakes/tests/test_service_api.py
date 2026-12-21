"""The intake service functions behind the MCP server's intake tools:
the permission, the reads, and the writes."""

from datetime import date, time

import pytest

from apps.accounts.api_auth import ApiError
from apps.contacts.models import Contact
from apps.intakes import api
from apps.intakes.models import Intake, Note, Referral, UserIntakeView
from apps.matters.models import PracticeArea

pytestmark = pytest.mark.django_db


@pytest.fixture
def intake(user):
    return Intake.objects.create(
        name="Ada Lovelace",
        date=date(2026, 12, 1),
        phone="404.555.0100",
        email="ada@example.com",
        channel="Internet",
        status="Open",
    )


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestPermission:
    def test_every_function_needs_the_intakes_permission(self, user, intake):
        user.perm_intakes = False
        user.save()
        for call, args in (
            (api.list_intakes, (user,)),
            (api.read_intake, (user, intake.id)),
            (api.update_intake, (user, intake.id, {"status": "Pending"})),
            (api.create_note, (user, intake.id, {"details": "x"})),
            (api.set_referral, (user, intake.id, {"source_name": "x"})),
        ):
            assert refusal(call, *args).status == 403
        intake.refresh_from_db()
        assert intake.status == "Open"
        assert not Note.objects.exists()

    def test_an_admin_needs_no_permission(self, user, intake):
        user.perm_intakes = False
        user.role = "ADMIN"
        user.save()
        assert api.read_intake(user, intake.id)["id"] == intake.id

    def test_unknown_intake_is_404(self, user):
        assert refusal(api.read_intake, user, 999999).status == 404
        assert refusal(api.read_intake, user, "abc").status == 404


class TestReads:
    def test_list_defaults_to_open_newest_first(self, user, intake):
        older = Intake.objects.create(name="Older", date=date(2026, 11, 1))
        closed = Intake.objects.create(name="Closed", status="Unresponsive")
        text = api.list_intakes(user)["text"]
        assert text.index(f"[intake:{intake.id}]") < text.index(f"[intake:{older.id}]")
        assert f"[intake:{closed.id}]" not in text
        assert f"[intake:{closed.id}]" in api.list_intakes(user, "all")["text"]
        assert "importance 4" in text

    def test_list_refuses_an_unknown_status(self, user):
        assert "Statuses: all, Open" in refusal(api.list_intakes, user, "Nope").message

    def test_list_says_when_it_is_capped(self, user):
        Intake.objects.bulk_create(
            Intake(name=f"Intake {n}", date=date(2026, 12, 1))
            for n in range(api.LIST_CAP + 3)
        )
        result = api.list_intakes(user)
        assert result["count"] == api.LIST_CAP + 3
        assert f"newest {api.LIST_CAP} of {api.LIST_CAP + 3}" in result["text"]

    def test_read_carries_fields_and_notes_in_order(self, user, intake):
        second = Note.objects.create(
            intake=intake,
            user=user,
            date=date(2026, 12, 3),
            time=time(9, 30),
            type="Call Out",
            details="Left a message.",
        )
        first = Note.objects.create(
            intake=intake, date=date(2026, 12, 2), type="Client Form", details="Form."
        )
        text = api.read_intake(user, intake.id)["text"]
        assert f"# Ada Lovelace [intake:{intake.id}]" in text
        assert "Email: ada@example.com" in text
        assert "Assessment" not in text
        assert f"[note:{second.id}] 2026-12-03 09:30 Call Out (Ollie):" in text
        assert f"[note:{first.id}] 2026-12-02 Client Form (Client):" in text
        assert text.index("Form.") < text.index("Left a message.")

    def test_read_with_nothing_on_it(self, user, intake):
        text = api.read_intake(user, intake.id)["text"]
        assert "(no notes)" in text


class TestUpdate:
    def test_changes_only_what_is_named(self, user, intake):
        area = PracticeArea.objects.create(name="Real Estate", is_active=True)
        result = api.update_intake(
            user,
            intake.id,
            {
                "status": "Pending",
                "importance": 6,
                "practice_area": "real estate",
                "value": 250000,
                "phone": "(404) 555-0199",
            },
        )
        intake.refresh_from_db()
        assert intake.status == "Pending"
        assert intake.importance == 6
        assert intake.practice_area == area
        assert intake.value == 250000
        assert intake.phone == "4045550199"
        assert intake.name == "Ada Lovelace" and intake.email == "ada@example.com"
        assert "- status: Open -> Pending" in result["message"]
        assert "- value: (blank) -> 250000" in result["message"]
        assert result["changed"] == [
            "status",
            "importance",
            "practice_area",
            "phone",
            "value",
        ]

    def test_the_acting_user_is_on_the_record(self, user, intake):
        api.update_intake(user, intake.id, {"status": "Pending"})
        intake.refresh_from_db()
        assert intake.updated_by == user
        assert intake.history.first().history_user == user

    def test_blank_clears_an_optional_field(self, user, intake):
        intake.value = 5
        intake.save()
        api.update_intake(user, intake.id, {"email": "", "phone": None, "value": None})
        intake.refresh_from_db()
        assert intake.email is None and intake.phone is None and intake.value is None

    def test_one_bad_value_changes_nothing(self, user, intake):
        error = refusal(
            api.update_intake,
            user,
            intake.id,
            {"status": "Pending", "practice_area": "Maritime"},
        )
        assert error.status == 400 and "Practice areas:" in error.message
        intake.refresh_from_db()
        assert intake.status == "Open"

    @pytest.mark.parametrize(
        "entry",
        [
            {"name": "A"},
            {"name": "x" * 51},
            {"status": "Closed"},
            {"importance": 8},
            {"importance": True},
            {"date": "12/01/2026"},
            {"channel": "Billboard"},
            {"phone": "555"},
            {"email": "not-an-address"},
            {"value": "lots"},
            {"value": 10**12},
            {"address": "x" * 251},
            {"assessment": "sneaking it in"},
            {"id": 7},
        ],
    )
    def test_refusals(self, user, intake, entry):
        assert refusal(api.update_intake, user, intake.id, entry).status == 400

    def test_nothing_to_change_saves_nothing(self, user, intake):
        before = intake.history.count()
        result = api.update_intake(user, intake.id, {"status": "Open", "address": ""})
        assert result["changed"] == []
        assert intake.history.count() == before

    def test_leaving_open_clears_the_view_records(self, user, intake):
        UserIntakeView.objects.create(user=user, intake=intake)
        api.update_intake(user, intake.id, {"status": "Accepted"})
        assert not UserIntakeView.objects.filter(intake=intake).exists()


class TestNote:
    def test_posts_a_comment_as_the_user_now(self, user, intake):
        result = api.create_note(user, intake.id, {"details": "  Worth a call.  "})
        note = Note.objects.get(pk=result["id"])
        assert note.intake == intake and note.user == user
        assert note.type == "Comment" and note.details == "Worth a call."
        assert note.date is not None and note.time is not None
        assert note.created_by == user
        assert f"[note:{note.id}]" in result["message"]

    def test_takes_a_type_date_and_time(self, user, intake):
        result = api.create_note(
            user,
            intake.id,
            {
                "details": "Spoke for ten minutes.",
                "type": "Call In",
                "date": "2026-12-04",
                "time": "14:05",
            },
        )
        note = Note.objects.get(pk=result["id"])
        assert (note.type, note.date, note.time) == (
            "Call In",
            date(2026, 12, 4),
            time(14, 5),
        )

    def test_another_days_note_has_no_time_unless_given(self, user, intake):
        result = api.create_note(
            user, intake.id, {"details": "Earlier call.", "date": "2020-01-02"}
        )
        assert Note.objects.get(pk=result["id"]).time is None

    @pytest.mark.parametrize(
        "entry",
        [
            {},
            {"details": "   "},
            {"details": "x", "type": "Client Form"},
            {"details": "x", "date": "yesterday"},
            {"details": "x", "time": "2pm"},
        ],
    )
    def test_refusals(self, user, intake, entry):
        assert refusal(api.create_note, user, intake.id, entry).status == 400
        assert not Note.objects.exists()


class TestReferral:
    @pytest.fixture
    def firm(self):
        return Contact.objects.create(name="Campbell & Brannon", source_type="attorney")

    @pytest.fixture
    def ann(self, firm):
        return Contact.objects.create(
            name="Ann Attorney", source_type="attorney", source_firm=firm
        )

    def test_sets_by_exact_name_with_the_sources_firm_and_the_intakes_date(
        self, user, intake, ann, firm
    ):
        result = api.set_referral(user, intake.id, {"source_name": "ann attorney"})
        referral = Referral.objects.get(intake=intake)
        assert (referral.source, referral.firm) == (ann, firm)
        assert referral.date == date(2026, 12, 1)
        assert referral.created_by == user
        assert referral.history.first().history_user == user
        assert "Ann Attorney, Campbell & Brannon" in result["message"]
        assert "Referred by: Ann Attorney" in api.read_intake(user, intake.id)["text"]

    def test_replaces_the_one_there_and_keeps_its_date_and_notes(
        self, user, intake, ann, firm
    ):
        Referral.objects.create(
            intake=intake, source=firm, date=date(2026, 11, 20), notes="At lunch."
        )
        result = api.set_referral(user, intake.id, {"source_id": ann.id})
        referral = Referral.objects.get(intake=intake)
        assert referral.source == ann
        assert (referral.date, referral.notes) == (date(2026, 11, 20), "At lunch.")
        assert "Campbell & Brannon -> Ann Attorney" in result["message"]

    def test_date_notes_and_no_firm_as_given(self, user, intake, ann):
        api.set_referral(
            user,
            intake.id,
            {
                "source_id": ann.id,
                "firm_id": None,
                "date": "2026-12-05",
                "notes": "Met at the closing.",
            },
        )
        referral = Referral.objects.get(intake=intake)
        assert referral.firm is None
        assert (referral.date, referral.notes) == (
            date(2026, 12, 5),
            "Met at the closing.",
        )

    def test_adds_a_new_source_only_when_asked(self, user, intake):
        missing = refusal(
            api.set_referral, user, intake.id, {"source_name": "Bo Agent"}
        )
        assert missing.status == 400 and "new_source_name" in missing.message
        assert not Contact.objects.filter(name="Bo Agent").exists()

        result = api.set_referral(
            user,
            intake.id,
            {"new_source_name": "Bo Agent", "new_source_type": "agent"},
        )
        bo = Contact.objects.get(name="Bo Agent")
        assert bo.source_type == "agent" and result["created_source"] is True
        assert Referral.objects.get(intake=intake).source == bo

    def test_any_contact_can_refer_and_takes_a_kind_when_given(self, user, intake):
        plain = Contact.objects.create(name="Pat Plain")
        api.set_referral(user, intake.id, {"source_name": "pat plain"})
        plain.refresh_from_db()
        assert Referral.objects.get(intake=intake).source == plain
        assert plain.source_type == "" and plain.is_referral_source

        result = api.set_referral(
            user, intake.id, {"source_id": plain.id, "source_type": "agent"}
        )
        plain.refresh_from_db()
        assert plain.source_type == "agent"
        assert plain.history.first().history_user == user
        assert "kind: none -> Real estate agent" in result["message"]

    def test_a_new_source_is_refused_when_a_contact_has_the_name(self, user, intake):
        plain = Contact.objects.create(name="Pat Plain")
        error = refusal(
            api.set_referral,
            user,
            intake.id,
            {"new_source_name": "Pat Plain", "new_source_type": "agent"},
        )
        assert f"[contact:{plain.id}]" in error.message
        assert Contact.objects.count() == 1

    def test_an_ambiguous_name_lists_the_candidates(self, user, intake, ann):
        twin = Contact.objects.create(name="Ann Attorney", source_type="other")
        error = refusal(
            api.set_referral, user, intake.id, {"source_name": "Ann Attorney"}
        )
        assert f"[contact:{ann.id}]" in error.message
        assert f"[contact:{twin.id}]" in error.message

    @pytest.mark.parametrize(
        "entry",
        [
            {},
            {"source_id": 1, "source_name": "x"},
            {"source_id": "7"},
            {"source_id": 999_999},
            {"new_source_name": "Bo Agent"},
            {"new_source_name": "Bo Agent", "new_source_type": "lawyer"},
            {"source_name": "Ann Attorney", "new_source_type": "agent"},
            {"source_name": "Ann Attorney", "source_type": "lawyer"},
            {
                "new_source_name": "Bo Agent",
                "new_source_type": "agent",
                "source_type": "agent",
            },
            {"source_name": "Ann Attorney", "date": "12/05/2026"},
            {"source_name": "Ann Attorney", "firm_id": 999_999},
            {"source_name": "Ann Attorney", "notes": "x" * 5_001},
            {"source_name": "Ann Attorney", "matter": 3},
        ],
    )
    def test_refusals_change_nothing(self, user, intake, ann, entry):
        assert refusal(api.set_referral, user, intake.id, entry).status in (400, 404)
        assert not Referral.objects.exists()
        assert Contact.objects.count() == 2


class TestCreate:
    def test_the_form_s_defaults(self, user):
        result = api.create_intake(
            user, {"name": "Grace Hopper", "phone": "4045550111"}
        )
        intake = Intake.objects.get(pk=result["id"])
        assert (intake.status, intake.channel, intake.importance) == (
            "Open",
            "Unknown",
            4,
        )
        assert intake.date is not None
        assert intake.phone == "4045550111"
        assert intake.created_by == user
        assert f"[intake:{intake.id}] Grace Hopper" in result["message"]

    def test_the_users_who_asked_are_told_and_the_creator_is_not(self, user):
        from django.core import mail

        from apps.accounts.models import CustomUser

        user.notify_new_intakes = True
        user.save()
        CustomUser.objects.create(
            username="dana", email="dana@example.com", notify_new_intakes=True
        )
        api.create_intake(user, {"name": "Grace Hopper"})
        assert [m.to for m in mail.outbox] == [["dana@example.com"]]

    def test_refusals_save_nothing(self, user):
        assert (
            refusal(api.create_intake, user, {"email": "g@example.com"}).status == 400
        )
        assert (
            refusal(api.create_intake, user, {"name": "G", "status": "Nope"}).status
            == 400
        )
        assert (
            refusal(api.create_intake, user, {"name": "Grace", "notes": "x"}).status
            == 400
        )
        user.perm_intakes = False
        user.save()
        assert refusal(api.create_intake, user, {"name": "Grace Hopper"}).status == 403
        assert not Intake.objects.exists()


def test_read_intake_shows_the_assessment_when_there_is_one(user, intake):
    assert "## Assessment" not in api.read_intake(user, intake.id)["text"]
    intake.assessment = "Likely a boundary dispute; worth a call."
    intake.save()
    text = api.read_intake(user, intake.id)["text"]
    assert "## Assessment\nLikely a boundary dispute; worth a call." in text
