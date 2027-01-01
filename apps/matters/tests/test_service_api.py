"""The matter-side service functions behind the MCP server's update_matter,
proceeding, settlement and party tools."""

from datetime import date
from decimal import Decimal

import pytest

from apps.accounts.api_auth import ApiError
from apps.accounts.models import CustomUser
from apps.contacts.models import Contact
from apps.matters import matter_api
from apps.matters.contacts import api as parties
from apps.matters.models import Group, Matter, PracticeArea, Relationship, Role
from apps.matters.proceedings import api as proceedings
from apps.matters.proceedings.models import Proceeding
from apps.matters.settlement import api as settlement
from apps.matters.settlement.models import SettlementEntry

pytestmark = pytest.mark.django_db


@pytest.fixture
def limited():
    """A user who sees only the matters they are a member of."""
    return CustomUser.objects.create(
        username="lim", email="lim@example.com", perm_all_matters=False
    )


@pytest.fixture
def witness_role():
    return Role.objects.create(name="Adjuster")


@pytest.fixture
def opposing(user):
    return Contact.objects.create(user=user, name="Opal Posing")


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestUpdateMatter:
    def test_only_the_named_fields_change_and_each_is_reported(self, user, matter):
        result = matter_api.update_matter(
            user, matter.id, {"work_status": "Brief due Friday", "jurisdiction": "GA"}
        )
        matter.refresh_from_db()
        assert matter.work_status == "Brief due Friday"
        assert matter.jurisdiction == "GA"
        assert matter.name == "Sample Test Matter"
        assert result["changed"] == ["work_status", "jurisdiction"]
        assert (
            "- work status: Awaiting response from OC -> Brief due Friday"
            in result["message"]
        )
        assert matter.history.first().history_user == user

    def test_a_value_already_as_asked_is_not_a_change(self, user, matter):
        result = matter_api.update_matter(
            user, matter.id, {"work_status": "Awaiting response from OC"}
        )
        assert result["changed"] == []

    def test_practice_area_is_by_name(self, user, matter):
        PracticeArea.objects.create(name="Probate")
        matter_api.update_matter(user, matter.id, {"practice_area": "probate"})
        matter.refresh_from_db()
        assert matter.practice_area.name == "Probate"
        error = refusal(
            matter_api.update_matter, user, matter.id, {"practice_area": "Nope"}
        )
        assert error.status == 400 and "Probate" in error.message

    def test_one_bad_value_saves_nothing(self, user, matter):
        error = refusal(
            matter_api.update_matter,
            user,
            matter.id,
            {"description": "Quiet title", "status": "Archived"},
        )
        assert error.status == 400
        matter.refresh_from_db()
        assert not matter.description

    def test_the_name_and_billing_fields_are_not_editable(self, user, matter):
        for field in ("name", "billing_type", "client", "flat_fee_amount"):
            error = refusal(matter_api.update_matter, user, matter.id, {field: "x"})
            assert error.status == 400 and "Unknown field" in error.message

    def test_closing_says_what_ended_and_can_be_reopened(
        self, user, matter, proceeding
    ):
        proceeding.status = "Ongoing"
        proceeding.save()
        result = matter_api.update_matter(user, matter.id, {"status": "Closed"})
        assert "1 proceeding marked Concluded" in result["message"]
        proceeding.refresh_from_db()
        assert proceeding.status == "Concluded"
        # The other tools no longer reach it; this one does
        assert (
            refusal(proceedings.update_proceeding, user, proceeding.id, {}).status
            == 404
        )
        matter_api.update_matter(user, matter.id, {"status": "Open"})
        matter.refresh_from_db()
        assert matter.status == "Open" and matter.date_end is None

    def test_a_matter_out_of_reach_is_a_404(self, limited, matter):
        error = refusal(
            matter_api.update_matter, limited, matter.id, {"description": "x"}
        )
        assert error.status == 404


class TestProceedings:
    ENTRY = {
        "date_filed": "2026-11-02",
        "forum": "Cobb Superior",
        "case_number": "26CV0001",
    }

    def test_the_first_is_primary_and_nicknamed_main(self, user, matter):
        result = proceedings.create_proceeding(user, matter.id, dict(self.ENTRY))
        made = Proceeding.objects.get(pk=result["id"])
        assert (made.primary, made.nickname, made.status) == (True, "Main", "Ongoing")
        assert made.date_filed == date(2026, 11, 2)
        assert made.user == user and made.matter == matter
        assert f"[proceeding:{made.id}]" in result["message"]

    def test_a_second_is_not_primary_unless_asked(self, user, matter, proceeding):
        second = proceedings.create_proceeding(user, matter.id, dict(self.ENTRY))
        assert Proceeding.objects.get(pk=second["id"]).primary is False
        third = proceedings.create_proceeding(
            user,
            matter.id,
            {
                **self.ENTRY,
                "case_number": "A26-1",
                "nickname": "Appeal",
                "primary": True,
            },
        )
        assert Proceeding.objects.get(primary=True).pk == third["id"]

    def test_the_same_case_number_is_reported_not_doubled(
        self, user, matter, proceeding
    ):
        result = proceedings.create_proceeding(
            user, matter.id, {**self.ENTRY, "case_number": "20cv141360"}
        )
        assert result["created"] is False and result["id"] == proceeding.id
        assert Proceeding.objects.count() == 1

    def test_the_required_fields(self, user, matter):
        for missing in ("date_filed", "forum", "case_number"):
            entry = {k: v for k, v in self.ENTRY.items() if k != missing}
            error = refusal(proceedings.create_proceeding, user, matter.id, entry)
            assert error.status == 400 and missing in error.message
        assert not Proceeding.objects.exists()

    def test_update_changes_only_what_is_named(self, user, proceeding):
        result = proceedings.update_proceeding(
            user, proceeding.id, {"status": "Stayed", "nickname": "Main"}
        )
        proceeding.refresh_from_db()
        assert proceeding.status == "Stayed" and proceeding.nickname == "Main"
        assert proceeding.forum == "Fulton Superior"
        assert "- status: Concluded -> Stayed" in result["message"]
        assert "- nickname: (blank) -> Main" in result["message"]
        assert proceeding.history.first().history_user == user

    def test_update_refuses_a_bad_value_whole(self, user, proceeding):
        error = refusal(
            proceedings.update_proceeding,
            user,
            proceeding.id,
            {"forum": "Cobb Superior", "status": "Pending"},
        )
        assert error.status == 400 and "Ongoing" in error.message
        proceeding.refresh_from_db()
        assert proceeding.forum == "Fulton Superior"
        assert (
            refusal(
                proceedings.update_proceeding, user, proceeding.id, {"forum": ""}
            ).status
            == 400
        )

    def test_delete_gives_the_proceeding_as_it_read(self, user, proceeding):
        result = proceedings.delete_proceeding(user, proceeding.id)
        assert "Fulton Superior: Case #20CV141360" in result["message"]
        assert not Proceeding.objects.exists()

    def test_out_of_reach_is_a_404(self, limited, matter, proceeding):
        assert (
            refusal(
                proceedings.create_proceeding, limited, matter.id, self.ENTRY
            ).status
            == 404
        )
        assert (
            refusal(
                proceedings.update_proceeding,
                limited,
                proceeding.id,
                {"status": "Stayed"},
            ).status
            == 404
        )
        assert (
            refusal(proceedings.delete_proceeding, limited, proceeding.id).status == 404
        )
        assert Proceeding.objects.filter(status="Concluded").count() == 1


class TestSettlement:
    def test_add(self, user, matter):
        result = settlement.create_entry(
            user,
            matter.id,
            {"type": "Offer", "amount": 12500, "date": "2026-12-01", "medium": "Phone"},
        )
        row = SettlementEntry.objects.get(pk=result["id"])
        assert (row.type, row.amount, row.medium) == (
            "Offer",
            Decimal("12500.00"),
            "Phone",
        )
        assert row.date == date(2026, 12, 1) and row.user == user
        assert (
            f"[settlement:{row.id}] [2026-12-01] Offer: $12,500.00 (Phone)"
            in result["message"]
        )

    def test_add_needs_a_type_and_an_amount(self, user, matter):
        assert (
            refusal(settlement.create_entry, user, matter.id, {"type": "Offer"}).status
            == 400
        )
        assert (
            refusal(settlement.create_entry, user, matter.id, {"amount": 5}).status
            == 400
        )
        for bad in ("lots", -1, 10.005, True):
            error = refusal(
                settlement.create_entry,
                user,
                matter.id,
                {"type": "Offer", "amount": bad},
            )
            assert error.status == 400
        assert not SettlementEntry.objects.exists()

    def test_a_long_note_is_refused_not_cut(self, user, matter):
        error = refusal(
            settlement.create_entry,
            user,
            matter.id,
            {"type": "Demand", "amount": 1, "notes": "x" * 51},
        )
        assert error.status == 400 and "50 characters" in error.message

    def test_update(self, user, entry):
        result = settlement.update_entry(
            user, entry.id, {"amount": "9,500.50", "notes": None, "time": "14:30"}
        )
        entry.refresh_from_db()
        assert entry.amount == Decimal("9500.50") and entry.notes is None
        assert "- amount: $10,000.00 -> $9,500.50" in result["message"]
        assert "- notes: With full release -> (blank)" in result["message"]
        assert "- time: (blank) -> 14:30" in result["message"]
        assert result["changed"] == ["time", "amount", "notes"]

    def test_update_to_the_same_is_no_change(self, user, entry):
        assert (
            settlement.update_entry(user, entry.id, {"amount": 10000})["changed"] == []
        )

    def test_delete(self, user, entry):
        result = settlement.delete_entry(user, entry.id)
        assert "Demand: $10,000.00" in result["message"]
        assert not SettlementEntry.objects.exists()

    def test_out_of_reach_is_a_404(self, limited, matter, entry):
        assert (
            refusal(
                settlement.create_entry,
                limited,
                matter.id,
                {"type": "Offer", "amount": 1},
            ).status
            == 404
        )
        assert (
            refusal(settlement.update_entry, limited, entry.id, {"amount": 1}).status
            == 404
        )
        assert refusal(settlement.delete_entry, limited, entry.id).status == 404

    def test_a_closed_matter_s_entries_are_out_of_reach(self, user, matter, entry):
        Matter.objects.filter(pk=matter.pk).update(status="Closed")
        assert (
            refusal(settlement.update_entry, user, entry.id, {"amount": 1}).status
            == 404
        )


class TestParties:
    def test_assign_an_existing_contact(
        self, user, matter, opposing, witness_role, group
    ):
        result = parties.assign_contact(
            user,
            matter.id,
            {"contact_id": opposing.id, "role": "adjuster", "group": "counsel"},
        )
        party = Relationship.objects.get(pk=result["id"])
        assert (party.contact, party.role, party.group) == (
            opposing,
            witness_role,
            group,
        )
        assert f"[party:{party.id}]" in result["message"]
        again = parties.assign_contact(
            user,
            matter.id,
            {"contact_id": opposing.id, "role": "Adjuster", "group": "Counsel"},
        )
        assert again["created"] is False
        assert Relationship.objects.filter(contact=opposing).count() == 1

    def test_a_bad_role_or_group_lists_the_choices(
        self, user, matter, opposing, witness_role, group
    ):
        error = refusal(
            parties.assign_contact,
            user,
            matter.id,
            {"contact_id": opposing.id, "role": "Nobody", "group": "Counsel"},
        )
        assert error.status == 400 and "Adjuster" in error.message
        error = refusal(
            parties.assign_contact,
            user,
            matter.id,
            {"contact_id": opposing.id, "role": "Adjuster", "group": "Nowhere"},
        )
        assert error.status == 400 and "Counsel" in error.message
        assert not Relationship.objects.filter(contact=opposing).exists()

    def test_update_and_remove(self, user, matter, opposing, witness_role, group):
        other_group = Group.objects.create(name="Insurers", order=2)
        party = Relationship.objects.create(
            matter=matter, contact=opposing, role=witness_role, group=group
        )
        result = parties.update_party(user, party.id, {"group": "Insurers"})
        party.refresh_from_db()
        assert party.group == other_group and party.role == witness_role
        assert "Adjuster in Counsel -> Adjuster in Insurers" in result["message"]
        result = parties.remove_party(user, party.id)
        assert "still in the address book" in result["message"]
        assert not Relationship.objects.filter(pk=party.id).exists()
        assert Contact.objects.filter(pk=opposing.id).exists()

    def test_the_client_s_own_row_is_managed_on_the_matter(self, user, matter, group):
        mirror = Relationship.objects.get(
            matter=matter, contact=matter.client, role__is_system=True
        )
        assert (
            refusal(parties.update_party, user, mirror.id, {"group": "Counsel"}).status
            == 403
        )
        assert refusal(parties.remove_party, user, mirror.id).status == 403
        assert Relationship.objects.filter(pk=mirror.id).exists()

    def test_out_of_reach_is_a_404(
        self, limited, matter, opposing, witness_role, group
    ):
        party = Relationship.objects.create(
            matter=matter, contact=opposing, role=witness_role, group=group
        )
        entry = {"contact_id": opposing.id, "role": "Adjuster", "group": "Counsel"}
        assert refusal(parties.assign_contact, limited, matter.id, entry).status == 404
        assert (
            refusal(
                parties.update_party, limited, party.id, {"role": "Adjuster"}
            ).status
            == 404
        )
        assert refusal(parties.remove_party, limited, party.id).status == 404


class TestThePagesScopeTheRowToTheMatter:
    """The Proceedings, Settlement and Rates tabs check access to the matter in
    the URL, so the row they act on must be that matter's."""

    @pytest.fixture
    def elsewhere(self, user, contact, practice_area):
        return Matter.objects.create(
            user=user, name="Another Matter", status="Open", client=contact
        )

    def test_a_proceeding_of_another_matter(self, client, elsewhere, proceeding):
        base = f"/matters/{elsewhere.id}/proceedings/{proceeding.id}"
        data = {
            "date_filed": "2020-08-07",
            "forum": "Moved",
            "case_number": "1",
            "status": "Ongoing",
        }
        assert client.post(f"{base}/edit", data).status_code == 404
        assert client.post(f"{base}/delete").status_code == 404
        proceeding.refresh_from_db()
        assert proceeding.forum == "Fulton Superior"
        assert proceeding.matter_id != elsewhere.id

    def test_a_settlement_entry_of_another_matter(self, client, elsewhere, entry):
        base = f"/matters/{elsewhere.id}/settlement/{entry.id}"
        data = {"date": "2020-08-07", "type": "Offer", "amount": "1"}
        assert client.post(f"{base}/edit", data).status_code == 404
        assert client.post(f"{base}/delete").status_code == 404
        entry.refresh_from_db()
        assert entry.type == "Demand" and entry.matter_id != elsewhere.id

    def test_a_rate_of_another_matter(self, client, user, matter, elsewhere):
        from apps.matters.rates.models import Rate

        rate = Rate.objects.create(user=user, matter=matter, matter_rate=300)
        base = f"/matters/{elsewhere.id}/rates/{rate.id}"
        data = {"user": user.id, "matter_rate": "1"}
        assert client.post(f"{base}/edit", data).status_code == 404
        assert client.post(f"{base}/delete").status_code == 404
        rate.refresh_from_db()
        assert rate.matter_rate == 300

        own = f"/matters/{matter.id}/rates/{rate.id}"
        assert client.post(f"{own}/delete").status_code == 204
        assert not Rate.objects.filter(pk=rate.id).exists()
