"""The contact service functions behind the MCP server's read_contact and
update_contact tools."""

import pytest

from apps.accounts.api_auth import ApiError
from apps.accounts.models import CustomUser
from apps.contacts import api
from apps.contacts.models import Contact, GoogleContactCopy

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor():
    return CustomUser.objects.create_user(
        username="actor", email="actor@example.com", password="x"
    )


@pytest.fixture
def contact():
    return Contact.objects.create(
        name="Dana Whitfield",
        company="Whitfield Law",
        email="dana@whitfield.example",
        phone1="404.555.0100",
        phone1_label="Work",
        notes="Opposing counsel",
    )


def refusal(call, *args):
    with pytest.raises(ApiError) as raised:
        call(*args)
    return raised.value


class TestRead:
    def test_every_editable_field_is_shown_under_its_name(self, actor, contact):
        text = api.read_contact(actor, contact.id)["text"]
        assert text.startswith(f"# Dana Whitfield [contact:{contact.id}]")
        assert "phone: 404.555.0100 (Work)" in text
        assert "phone2: (blank)" in text
        assert "email2: (blank)" in text
        assert "notes: Opposing counsel" in text

    def test_unknown_contact_is_404(self, actor):
        assert refusal(api.read_contact, actor, 999999).status == 404
        assert refusal(api.read_contact, actor, "abc").status == 404


class TestUpdate:
    def test_only_the_named_fields_change(self, actor, contact):
        result = api.update_contact(
            actor,
            contact.id,
            {"phone2": "(404) 555-0199", "phone2_label": "Mobile", "email": ""},
        )
        assert result["changed"] == ["email", "phone2", "phone2_label"]
        assert "- email: dana@whitfield.example -> (blank)" in result["message"]
        assert "- phone2: (blank) -> " in result["message"]
        contact.refresh_from_db()
        assert contact.email is None
        assert contact.phone2_label == "Mobile"
        assert contact.phone2 and contact.phone2 != "(404) 555-0199"  # normalised
        assert (contact.name, contact.company) == ("Dana Whitfield", "Whitfield Law")
        assert (contact.phone1, contact.phone1_label) == ("404.555.0100", "Work")
        assert contact.notes == "Opposing counsel"

    def test_the_acting_user_is_on_the_contact_and_its_history(self, actor, contact):
        api.update_contact(actor, contact.id, {"company": "Whitfield & Co"})
        contact.refresh_from_db()
        assert contact.user == actor and contact.updated_by == actor
        latest = contact.history.first()
        assert latest.history_user == actor
        assert latest.prev_record.company == "Whitfield Law"

    def test_the_form_s_rules_apply(self, actor, contact):
        api.update_contact(
            actor,
            contact.id,
            {"email2": "Dana@Example.COM", "website": "whitfieldlaw.com"},
        )
        contact.refresh_from_db()
        assert contact.email2 == "dana@example.com"
        assert contact.website == "https://whitfieldlaw.com"

    @pytest.mark.parametrize(
        "entry",
        [
            {"phone": "555"},
            {"email": "not an address"},
            {"name": ""},
            {"name": "D"},
            {"phone_label": "Pager"},
            {"company": 7},
            {"folder": "Clients"},
            {"source_type": "attorney"},
            {"notes": "x" * 250},
        ],
    )
    def test_one_bad_value_refuses_the_whole_edit(self, actor, contact, entry):
        entry = {"company": "Changed", **entry}
        assert refusal(api.update_contact, actor, contact.id, entry).status == 400
        contact.refresh_from_db()
        assert contact.company in ("Whitfield Law",)

    def test_a_name_another_contact_holds_is_refused(self, actor, contact):
        Contact.objects.create(name="Lee Park")
        error = refusal(api.update_contact, actor, contact.id, {"name": "lee park"})
        assert error.status == 400 and "already named" in error.message
        # Its own name in another case is a change, not a clash
        api.update_contact(actor, contact.id, {"name": "DANA WHITFIELD"})
        contact.refresh_from_db()
        assert contact.name == "DANA WHITFIELD"

    def test_an_old_value_the_form_would_refuse_does_not_block_another_field(
        self, actor, contact
    ):
        Contact.objects.filter(pk=contact.pk).update(phone3="ext 12")
        api.update_contact(actor, contact.id, {"company": "Whitfield & Co"})
        contact.refresh_from_db()
        assert (contact.company, contact.phone3) == ("Whitfield & Co", "ext 12")

    def test_nothing_to_change_saves_nothing(self, actor, contact):
        before = contact.history.count()
        result = api.update_contact(
            actor, contact.id, {"company": "Whitfield Law", "email2": ""}
        )
        assert result["changed"] == [] and "Nothing to change" in result["message"]
        assert contact.history.count() == before

    def test_google_copies_take_the_change(self, actor, contact, monkeypatch):
        refreshed = []
        monkeypatch.setattr(api.google, "refresh_copies", refreshed.append)
        GoogleContactCopy.objects.create(
            contact=contact, user=actor, resource_name="people/c1"
        )
        api.update_contact(actor, contact.id, {"company": "Whitfield & Co"})
        assert refreshed == [contact]
        api.update_contact(actor, contact.id, {"company": "Whitfield & Co"})
        assert len(refreshed) == 1

    def test_unknown_contact_is_404(self, actor):
        assert (
            refusal(api.update_contact, actor, 999999, {"company": "x"}).status == 404
        )
