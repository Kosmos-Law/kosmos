"""The MCP endpoint: bearer auth and the 401 that starts sign-in, the
JSON-RPC surface, and the tools acting as the token's user."""

from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.activity.time.models import TimeEntry
from apps.calendar.models import Event
from apps.case.models import Fact
from apps.contacts.models import Contact
from apps.intakes.models import Intake, Note
from apps.matters.models import Group, Relationship, Role
from apps.mcp.models import McpToken
from apps.mcp.tools import TOOLS
from apps.tasks.models import Task

from .conftest import rpc

pytestmark = pytest.mark.django_db


def result(response):
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["jsonrpc"] == "2.0" and body["id"] == 1
    assert "error" not in body, body
    return body["result"]


def call(token, tool, **arguments):
    return result(rpc(token, "tools/call", {"name": tool, "arguments": arguments}))


def text(outcome):
    assert outcome["isError"] is False, outcome
    return outcome["content"][0]["text"]


class TestAuth:
    def test_no_token_is_401_pointing_at_the_metadata(self):
        response = rpc(None, "initialize")
        assert response.status_code == 401
        header = response["WWW-Authenticate"]
        assert header.startswith("Bearer ")
        assert (
            'resource_metadata="http://testserver/.well-known/oauth-protected-resource/mcp"'
            in header
        )
        assert "invalid_token" not in header

    def test_bad_token_is_401_invalid_token(self):
        response = rpc("kma_nothing", "initialize")
        assert response.status_code == 401
        assert 'error="invalid_token"' in response["WWW-Authenticate"]

    def test_expired_token_is_401(self, access_token):
        McpToken.objects.update(access_expires_at=timezone.now() - timedelta(seconds=1))
        assert rpc(access_token, "ping").status_code == 401

    def test_revoked_connection_is_401(self, access_token, connection):
        connection.delete()
        assert rpc(access_token, "ping").status_code == 401

    def test_inactive_user_is_401(self, access_token, user):
        user.is_active = False
        user.save()
        assert rpc(access_token, "ping").status_code == 401

    def test_api_token_is_not_a_bearer(self, user):
        from apps.accounts.models import ApiToken

        assert rpc(ApiToken.for_user(user).key, "ping").status_code == 401

    def test_get_is_405(self, access_token):
        response = Client().get("/mcp", HTTP_AUTHORIZATION=f"Bearer {access_token}")
        assert response.status_code == 405
        assert response["Allow"] == "POST"

    def test_foreign_origin_is_403(self, access_token):
        response = rpc(access_token, "ping", HTTP_ORIGIN="https://evil.example.com")
        assert response.status_code == 403

    def test_own_origin_passes(self, access_token):
        assert (
            rpc(access_token, "ping", HTTP_ORIGIN="http://testserver").status_code
            == 200
        )

    def test_use_is_recorded(self, access_token, connection):
        assert connection.last_used_at is None
        rpc(access_token, "ping")
        connection.refresh_from_db()
        assert connection.last_used_at is not None


class TestProtocol:
    def test_initialize_echoes_a_supported_version(self, access_token):
        body = result(
            rpc(
                access_token,
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "claude-ai", "version": "1"},
                },
            )
        )
        assert body["protocolVersion"] == "2025-06-18"
        assert body["serverInfo"]["name"] == "kosmos"
        assert "tools" in body["capabilities"]
        assert "find_matter" in body["instructions"]

    def test_initialize_offers_the_latest_for_an_unknown_version(self, access_token):
        body = result(
            rpc(access_token, "initialize", {"protocolVersion": "1999-01-01"})
        )
        assert body["protocolVersion"] == "2025-11-25"

    def test_unsupported_version_header_is_400(self, access_token):
        response = rpc(access_token, "ping", HTTP_MCP_PROTOCOL_VERSION="1999-01-01")
        assert response.status_code == 400

    def test_supported_version_header_passes(self, access_token):
        response = rpc(access_token, "ping", HTTP_MCP_PROTOCOL_VERSION="2025-06-18")
        assert response.status_code == 200

    def test_notification_is_202_with_no_body(self, access_token):
        response = rpc(access_token, "notifications/initialized", message_id=None)
        assert response.status_code == 202
        assert response.content == b""

    def test_ping(self, access_token):
        assert result(rpc(access_token, "ping")) == {}

    def test_unknown_method(self, access_token):
        body = rpc(access_token, "resources/read", {"uri": "x"}).json()
        assert body["error"]["code"] == -32601

    def test_empty_prompts_and_resources(self, access_token):
        assert result(rpc(access_token, "prompts/list")) == {"prompts": []}
        assert result(rpc(access_token, "resources/list")) == {"resources": []}

    def test_parse_error(self, access_token):
        response = Client().post(
            "/mcp",
            "{not json",
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {access_token}",
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == -32700

    def test_batch_is_refused(self, access_token):
        response = Client().post(
            "/mcp",
            '[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]',
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {access_token}",
        )
        assert response.status_code == 400
        assert response.json()["error"]["code"] == -32600

    def test_tools_list(self, access_token):
        listed = result(rpc(access_token, "tools/list"))["tools"]
        assert [t["name"] for t in listed] == [t.name for t in TOOLS]
        read_matter = next(t for t in listed if t["name"] == "read_matter")
        assert read_matter["inputSchema"]["required"] == ["matter_id", "section"]
        assert "ledger" in read_matter["inputSchema"]["properties"]["section"]["enum"]
        assert read_matter["annotations"]["readOnlyHint"] is True
        add_task = next(t for t in listed if t["name"] == "add_task")
        assert add_task["annotations"]["readOnlyHint"] is False
        assert add_task["annotations"]["destructiveHint"] is False

    def test_only_the_overwriting_tools_are_marked_destructive(self, access_token):
        listed = result(rpc(access_token, "tools/list"))["tools"]
        destructive = {t["name"] for t in listed if t["annotations"]["destructiveHint"]}
        assert destructive == {
            "update_contact",
            "update_intake",
            "set_intake_referral",
            "update_task",
            "update_task_note",
            "update_event",
            "update_matter",
            "update_proceeding",
            "update_settlement_entry",
            "update_matter_contact",
            "update_time_entry",
            "delete_task",
            "delete_event",
            "delete_proceeding",
            "delete_settlement_entry",
            "delete_time_entry",
            "remove_matter_contact",
        }
        # Every edit and every delete is one of them, and no add
        for tool in listed:
            name = tool["name"]
            if name.startswith(("update_", "delete_", "remove_")):
                assert name in destructive, name
            if name.startswith(("add_", "assign_", "read_", "list_")):
                assert name not in destructive, name
        assert all(
            not t["annotations"]["readOnlyHint"]
            for t in listed
            if t["annotations"]["destructiveHint"]
        )


class TestTools:
    def test_find_matter(self, access_token, matter):
        outcome = call(access_token, "find_matter", query="test")
        assert text(outcome) == f"- [id {matter.id}] Test Matter"

    def test_find_matter_no_match(self, access_token, matter):
        assert "No open matters" in text(call(access_token, "find_matter", query="zzz"))

    def test_read_matter_overview(self, access_token, matter):
        outcome = call(
            access_token, "read_matter", matter_id=matter.id, section="overview"
        )
        assert "Test Matter" in text(outcome)

    def test_read_matter_refusal_is_a_tool_error(self, access_token, matter):
        outcome = call(
            access_token, "read_matter", matter_id=matter.id, section="bogus"
        )
        assert outcome["isError"] is True
        assert "Kosmos API error (400)" in outcome["content"][0]["text"]

    def test_denied_matter_is_a_tool_error(self, oauth_client, matter):
        from apps.accounts.models import CustomUser
        from apps.mcp.models import McpConnection

        outsider = CustomUser.objects.create(
            username="outsider", email="outsider@example.com", perm_all_matters=False
        )
        connection = McpConnection.objects.create(user=outsider, client=oauth_client)
        token, _, _ = McpToken.issue(connection)
        outcome = call(token, "read_matter", matter_id=matter.id, section="overview")
        assert outcome["isError"] is True
        assert "(404)" in outcome["content"][0]["text"]

    def test_money_needs_financial_permission(self, access_token, matter, user):
        user.perm_financial = False
        user.save()
        outcome = call(
            access_token, "read_matter", matter_id=matter.id, section="ledger"
        )
        assert outcome["isError"] is True
        assert "(403)" in outcome["content"][0]["text"]

    def test_read_document(self, access_token, document):
        document.ocr_text = "Full extracted document text."
        document.save(update_fields=["ocr_text"])
        outcome = call(access_token, "read_document", document_id=document.id)
        assert "Full extracted document text." in text(outcome)

    def test_search_kosmos(self, access_token, matter):
        outcome = call(
            access_token, "search_kosmos", query="Test Matter", scope="matters"
        )
        assert f"[matter:{matter.id}]" in text(outcome)

    def test_add_fact(self, access_token, matter, highlight):
        outcome = call(
            access_token,
            "add_fact",
            matter_id=matter.id,
            description="Contract signed by both parties",
            date="2024-03-01",
            highlight_ids=[highlight.id],
        )
        assert text(outcome).startswith("- Added to timeline:")
        fact = Fact.objects.get(description="Contract signed by both parties")
        assert list(fact.highlights.all()) == [highlight]

    def test_add_task_as_the_user(self, access_token, matter, user):
        outcome = call(
            access_token,
            "add_task",
            description="serve the subpoena",
            matter_id=matter.id,
            due="2026-09-01",
        )
        assert "[Test Matter]" in text(outcome)
        task = Task.objects.get(description__icontains="serve the subpoena")
        assert task.user == user and task.matter == matter

    def test_add_witness_dedups(self, access_token, matter):
        first = call(
            access_token, "add_witness", matter_id=matter.id, name="Dana Whitfield"
        )
        assert "Added witness" in text(first)
        again = call(
            access_token, "add_witness", matter_id=matter.id, name="dana whitfield"
        )
        assert "Already on the witness list" in text(again)

    def test_add_time_entry_at_the_users_rate(self, access_token, matter, user):
        outcome = call(
            access_token,
            "add_time_entry",
            matter_id=matter.id,
            actions="Review deposition transcript",
            hours=0.3,
            date="2026-10-01",
        )
        assert text(outcome).startswith("- Logged 0.3h on 2026-10-01:")
        entry = TimeEntry.objects.get()
        assert entry.user == user and entry.rate == 100 and entry.invoice is None

    def test_add_time_entry_refusal_is_a_tool_error(self, access_token, matter):
        outcome = call(
            access_token,
            "add_time_entry",
            matter_id=matter.id,
            actions="Research",
            hours=1,
            category="Nope",
        )
        assert outcome["isError"] is True
        assert "Kosmos API error (400)" in outcome["content"][0]["text"]

    def test_add_event(self, access_token, matter, user):
        outcome = call(
            access_token,
            "add_event",
            matter_id=matter.id,
            description="Status hearing",
            date="2026-11-12",
            start_time="09:30",
            assigned_to_me=True,
        )
        assert "Status hearing" in text(outcome) and "[Test Matter]" in text(outcome)
        event = Event.objects.get()
        assert event.matter == matter and list(event.assignees.all()) == [user]

    def test_complete_task(self, access_token, matter, user):
        task = Task.objects.create(
            user=user, matter=matter, description="serve the subpoena", status="Pending"
        )
        manifest = call(
            access_token, "read_matter", matter_id=matter.id, section="tasks"
        )
        assert f"[task:{task.id}]" in text(manifest)
        outcome = call(access_token, "complete_task", task_id=task.id)
        assert text(outcome).startswith("- Completed:")
        task.refresh_from_db()
        assert task.status == "Complete"
        again = call(access_token, "complete_task", task_id=task.id)
        assert "Already complete" in text(again)

    def test_add_contact_on_a_matter(self, access_token, matter):
        # Seeded by the migrations, but a flushed test database may have
        # lost them and a leaked row may have doubled them.
        group = Group.objects.filter(
            name="Adversary", matter__isnull=True
        ).first() or Group.objects.create(name="Adversary", order=2)
        if not Role.objects.filter(name="Counsel").exists():
            Role.objects.create(name="Counsel")
        outcome = call(
            access_token,
            "add_contact",
            name="Dana Whitfield",
            email="dana@whitfield.example",
            matter_id=matter.id,
            role="Counsel",
            group="Adversary",
        )
        assert text(outcome).startswith("- Added contact: **Dana Whitfield**")
        contact = Contact.objects.get(name="Dana Whitfield")
        rel = Relationship.objects.get(matter=matter, contact=contact)
        assert rel.group == group
        again = call(access_token, "add_contact", name="dana whitfield")
        assert "Already in contacts" in text(again)
        assert Contact.objects.filter(name__iexact="dana whitfield").count() == 1

    def test_list_read_and_update_event(self, access_token, user, matter):
        from datetime import date, time

        event = Event.objects.create(
            matter=matter,
            date=date(2026, 12, 20),
            start_time=time(10, 0),
            end_time=time(11, 0),
            description="Status hearing",
            status="Pending",
        )
        handle = f"[event:{event.id}]"
        listed = text(
            call(access_token, "list_events", start="2026-12-01", end="2026-12-31")
        )
        assert handle in listed
        section = text(
            call(access_token, "read_matter", matter_id=matter.id, section="events")
        )
        assert f"- {handle} [2026-12-20 10:00-11:00] Status hearing" in section
        outcome = text(
            call(
                access_token,
                "update_event",
                event_id=event.id,
                start_time="14:00",
                end_date=None,
                assigned_to=[user.username],
            )
        )
        assert "- start_time: 10:00 -> 14:00" in outcome
        assert "- end_time: 11:00 -> 15:00" in outcome
        event.refresh_from_db()
        assert event.user == user and list(event.assignees.all()) == [user]
        read = text(call(access_token, "read_event", event_id=event.id))
        assert "start_time: 14:00" in read

    def test_update_event_refusal_changes_nothing(self, access_token):
        from datetime import date

        event = Event.objects.create(date=date(2026, 12, 20), description="Closed")
        outcome = call(
            access_token,
            "update_event",
            event_id=event.id,
            location="Office",
            status="Done",
        )
        assert outcome["isError"] is True
        assert "Unknown status" in outcome["content"][0]["text"]
        event.refresh_from_db()
        assert event.location is None

    def test_update_event_with_no_fields_is_invalid_params(self, access_token):
        from datetime import date

        event = Event.objects.create(date=date(2026, 12, 20), description="Closed")
        response = rpc(
            access_token,
            "tools/call",
            {"name": "update_event", "arguments": {"event_id": event.id}},
        )
        assert response.json()["error"]["code"] == -32602

    def test_list_read_and_update_task(self, access_token, user, matter):
        task = Task.objects.create(
            user=user, matter=matter, description="Call the clerk", status="Pending"
        )
        assert f"[task:{task.id}]" in text(call(access_token, "list_tasks"))
        outcome = call(
            access_token,
            "update_task",
            task_id=task.id,
            due="2026-12-20",
            matter_id=None,
        )
        assert "- due: (blank) -> 2026-12-20" in text(outcome)
        assert "- matter: Test Matter -> Admin" in text(outcome)
        task.refresh_from_db()
        assert task.matter is None and task.updated_by == user
        read = text(call(access_token, "read_task", task_id=task.id))
        assert "due: 2026-12-20" in read and "matter: Admin" in read

    def test_update_task_refusal_changes_nothing(self, access_token, user):
        task = Task.objects.create(user=user, description="Call the clerk")
        outcome = call(
            access_token, "update_task", task_id=task.id, importance=6, status="Done"
        )
        assert outcome["isError"] is True
        assert "Unknown status" in outcome["content"][0]["text"]
        task.refresh_from_db()
        assert task.importance == 4

    def test_update_task_with_no_fields_is_invalid_params(self, access_token, user):
        task = Task.objects.create(user=user, description="Call the clerk")
        response = rpc(
            access_token,
            "tools/call",
            {"name": "update_task", "arguments": {"task_id": task.id}},
        )
        assert response.json()["error"]["code"] == -32602

    def test_add_and_update_task_note(self, access_token, user):
        task = Task.objects.create(user=user, description="Call the clerk")
        added = text(
            call(access_token, "add_task_note", task_id=task.id, details="Rang once")
        )
        note = task.notes.get()
        assert f"[note:{note.id}]" in added and note.user == user
        assert f"[note:{note.id}]" in text(
            call(access_token, "read_task", task_id=task.id)
        )
        edited = text(
            call(
                access_token, "update_task_note", note_id=note.id, details="Rang twice"
            )
        )
        assert "It read: Rang once" in edited
        note.refresh_from_db()
        assert note.details == "Rang twice"

    def test_read_and_update_contact(self, access_token, user):
        contact = Contact.objects.create(
            name="Dana Whitfield", email="dana@whitfield.example", phone1="404.555.0100"
        )
        read = text(call(access_token, "read_contact", contact_id=contact.id))
        assert "email: dana@whitfield.example" in read and "phone2: (blank)" in read
        outcome = call(
            access_token,
            "update_contact",
            contact_id=contact.id,
            company="Whitfield Law",
            email=None,
        )
        assert "- company: (blank) -> Whitfield Law" in text(outcome)
        contact.refresh_from_db()
        assert (contact.company, contact.email) == ("Whitfield Law", None)
        assert contact.phone1 == "404.555.0100"
        assert contact.user == user

    def test_update_contact_refusal_changes_nothing(self, access_token):
        contact = Contact.objects.create(name="Dana Whitfield")
        outcome = call(
            access_token,
            "update_contact",
            contact_id=contact.id,
            company="Whitfield Law",
            phone="555",
        )
        assert outcome["isError"] is True
        assert "phone:" in outcome["content"][0]["text"]
        contact.refresh_from_db()
        assert contact.company is None

    def test_update_contact_with_no_fields_is_invalid_params(self, access_token):
        contact = Contact.objects.create(name="Dana Whitfield")
        body = rpc(
            access_token,
            "tools/call",
            {"name": "update_contact", "arguments": {"contact_id": contact.id}},
        ).json()
        assert body["error"]["code"] == -32602

    def test_list_and_read_intake(self, access_token):
        intake = Intake.objects.create(name="Ada Lovelace", email="ada@example.com")
        listed = text(call(access_token, "list_intakes"))
        assert f"[intake:{intake.id}] Ada Lovelace" in listed
        read = text(call(access_token, "read_intake", intake_id=intake.id))
        assert "Email: ada@example.com" in read and "(no notes)" in read

    def test_intakes_need_the_intakes_permission(self, access_token, user):
        intake = Intake.objects.create(name="Ada Lovelace")
        user.perm_intakes = False
        user.save()
        for tool, arguments in (
            ("list_intakes", {}),
            ("read_intake", {"intake_id": intake.id}),
            ("update_intake", {"intake_id": intake.id, "status": "Pending"}),
            ("add_intake_note", {"intake_id": intake.id, "details": "x"}),
            ("set_intake_referral", {"intake_id": intake.id, "source_name": "x"}),
        ):
            outcome = call(access_token, tool, **arguments)
            assert outcome["isError"] is True, tool
            assert "(403)" in outcome["content"][0]["text"]
        intake.refresh_from_db()
        assert intake.status == "Open" and not Note.objects.exists()

    def test_update_intake(self, access_token, user):
        intake = Intake.objects.create(name="Ada Lovelace", email="ada@example.com")
        outcome = call(
            access_token,
            "update_intake",
            intake_id=intake.id,
            status="Pending",
            importance=6,
            email="",
            value=None,
        )
        assert "- status: Open -> Pending" in text(outcome)
        intake.refresh_from_db()
        assert (intake.status, intake.importance, intake.email) == ("Pending", 6, None)
        assert intake.name == "Ada Lovelace"
        assert intake.updated_by == user

    def test_update_intake_refusal_changes_nothing(self, access_token):
        intake = Intake.objects.create(name="Ada Lovelace")
        outcome = call(
            access_token,
            "update_intake",
            intake_id=intake.id,
            importance=6,
            status="Closed",
        )
        assert outcome["isError"] is True
        assert "Statuses:" in outcome["content"][0]["text"]
        intake.refresh_from_db()
        assert intake.importance == 4

    def test_update_intake_with_no_fields_is_invalid_params(self, access_token):
        intake = Intake.objects.create(name="Ada Lovelace")
        body = rpc(
            access_token,
            "tools/call",
            {"name": "update_intake", "arguments": {"intake_id": intake.id}},
        ).json()
        assert body["error"]["code"] == -32602

    def test_add_intake_note_as_the_user(self, access_token, user):
        intake = Intake.objects.create(name="Ada Lovelace")
        outcome = call(
            access_token,
            "add_intake_note",
            intake_id=intake.id,
            details="Called back; wants a consult.",
            type="Call Out",
        )
        note = Note.objects.get(intake=intake)
        assert f"[note:{note.id}]" in text(outcome)
        assert (note.user, note.type) == (user, "Call Out")
        assert note.details == "Called back; wants a consult."

    def test_set_intake_referral(self, access_token):
        from apps.contacts.models import Contact

        intake = Intake.objects.create(name="Ada Lovelace")
        Contact.objects.create(name="Ann Attorney", source_type="attorney")
        outcome = call(
            access_token,
            "set_intake_referral",
            intake_id=intake.id,
            source_name="Ann Attorney",
        )
        assert "referred by Ann Attorney" in text(outcome)
        assert intake.referral.source.name == "Ann Attorney"

    def test_the_retired_assessment_tool_is_gone(self, access_token):
        listed = result(rpc(access_token, "tools/list"))["tools"]
        assert "write_intake_assessment" not in {t["name"] for t in listed}

    def test_unknown_tool_is_invalid_params(self, access_token):
        body = rpc(access_token, "tools/call", {"name": "drop_tables"}).json()
        assert body["error"]["code"] == -32602

    def test_missing_argument_is_invalid_params(self, access_token):
        body = rpc(
            access_token, "tools/call", {"name": "read_matter", "arguments": {}}
        ).json()
        assert body["error"]["code"] == -32602
        assert "matter_id" in body["error"]["message"]

    def test_wrong_hours_type_is_invalid_params(self, access_token, matter):
        body = rpc(
            access_token,
            "tools/call",
            {
                "name": "add_time_entry",
                "arguments": {"matter_id": matter.id, "actions": "x", "hours": True},
            },
        ).json()
        assert body["error"]["code"] == -32602
        assert "hours" in body["error"]["message"]

    def test_wrong_argument_type_is_invalid_params(self, access_token):
        body = rpc(
            access_token,
            "tools/call",
            {
                "name": "read_matter",
                "arguments": {"matter_id": "abc", "section": "overview"},
            },
        ).json()
        assert body["error"]["code"] == -32602


class TestTheMatterRecordTools:
    """One call through the endpoint for each family added on 2026-12-21;
    the rules are tested with the service functions."""

    def test_a_proceeding_added_edited_and_deleted(self, access_token, matter):
        from apps.matters.proceedings.models import Proceeding

        added = text(
            call(
                access_token,
                "add_proceeding",
                matter_id=matter.id,
                date_filed="2026-11-02",
                forum="Cobb Superior",
                case_number="26CV0001",
            )
        )
        made = Proceeding.objects.get()
        assert f"[proceeding:{made.id}] Main: Cobb Superior" in added
        section = text(
            call(
                access_token, "read_matter", matter_id=matter.id, section="proceedings"
            )
        )
        assert f"[proceeding:{made.id}]" in section and "[PRIMARY]" in section
        edited = text(
            call(
                access_token,
                "update_proceeding",
                proceeding_id=made.id,
                status="Stayed",
            )
        )
        assert "- status: Ongoing -> Stayed" in edited
        nothing_named = rpc(
            access_token,
            "tools/call",
            {"name": "update_proceeding", "arguments": {"proceeding_id": made.id}},
        ).json()
        assert nothing_named["error"]["code"] == -32602
        assert "It read:" in text(
            call(access_token, "delete_proceeding", proceeding_id=made.id)
        )
        assert not Proceeding.objects.exists()

    def test_an_unknown_field_is_a_protocol_error(self, access_token, matter):
        response = rpc(
            access_token,
            "tools/call",
            {
                "name": "update_matter",
                "arguments": {"matter_id": matter.id, "name": "Renamed"},
            },
        )
        body = response.json()
        refused = "error" in body or body["result"]["isError"]
        assert refused
        matter.refresh_from_db()
        assert matter.name == "Test Matter"

    def test_a_settlement_entry(self, access_token, matter):
        from apps.matters.settlement.models import SettlementEntry

        added = text(
            call(
                access_token,
                "add_settlement_entry",
                matter_id=matter.id,
                type="Demand",
                amount=25000,
                date="2026-12-01",
            )
        )
        row = SettlementEntry.objects.get()
        assert f"[settlement:{row.id}] [2026-12-01] Demand: $25,000.00" in added
        section = text(
            call(access_token, "read_matter", matter_id=matter.id, section="settlement")
        )
        assert f"[settlement:{row.id}]" in section
        assert "$25,000.00 -> $20,000.00" in text(
            call(
                access_token,
                "update_settlement_entry",
                settlement_id=row.id,
                amount=20000,
            )
        )
        text(call(access_token, "delete_settlement_entry", settlement_id=row.id))
        assert not SettlementEntry.objects.exists()

    def test_a_party_assigned_moved_and_removed(self, access_token, matter, user):
        role = Role.objects.create(name="Adjuster")
        Group.objects.create(name="Insurers", order=5)
        Group.objects.create(name="Adverse", order=6)
        contact = Contact.objects.create(user=user, name="Opal Posing")
        text(
            call(
                access_token,
                "assign_contact",
                matter_id=matter.id,
                contact_id=contact.id,
                role="Adjuster",
                group="Insurers",
            )
        )
        party = Relationship.objects.get(contact=contact)
        section = text(
            call(access_token, "read_matter", matter_id=matter.id, section="contacts")
        )
        assert f"Opal Posing (Adjuster, Insurers) [party:{party.id}]" in section
        assert "(the matter's client)" in section
        moved = text(
            call(
                access_token,
                "update_matter_contact",
                party_id=party.id,
                group="Adverse",
            )
        )
        assert "Adjuster in Insurers -> Adjuster in Adverse" in moved
        text(call(access_token, "remove_matter_contact", party_id=party.id))
        assert not Relationship.objects.filter(role=role).exists()

    def test_update_matter(self, access_token, matter):
        outcome = text(
            call(
                access_token,
                "update_matter",
                matter_id=matter.id,
                work_status="Brief due Friday",
            )
        )
        assert "-> Brief due Friday" in outcome
        overview = text(
            call(access_token, "read_matter", matter_id=matter.id, section="overview")
        )
        assert "Work Status: Brief due Friday" in overview

    def test_time_listed_edited_and_deleted(self, access_token, matter, user):
        entry = TimeEntry.objects.create(
            user=user,
            matter=matter,
            date=timezone.localdate(),
            actions="Draft motion",
            hours=1,
            rate=300,
        )
        assert f"[time:{entry.id}]" in text(call(access_token, "list_time_entries"))
        assert f"[time:{entry.id}]" in text(
            call(access_token, "read_matter", matter_id=matter.id, section="activity")
        )
        assert "- hours: 1.0 -> 1.5" in text(
            call(access_token, "update_time_entry", time_id=entry.id, hours=1.5)
        )
        text(call(access_token, "delete_time_entry", time_id=entry.id))
        assert not TimeEntry.objects.exists()

    def test_an_expense(self, access_token, matter):
        from apps.activity.expenses.models import ExpenseEntry

        outcome = text(
            call(
                access_token,
                "add_expense",
                matter_id=matter.id,
                description="Complaint filing fee",
                amount=402,
                category="Filing Fee",
            )
        )
        assert "($402.00)" in outcome
        assert ExpenseEntry.objects.get().user is not None

    def test_a_task_deleted_and_a_checklist_item_ticked(
        self, access_token, matter, user
    ):
        from apps.checklists.models import Checklist, ChecklistItem

        task = Task.objects.create(
            user=user, matter=matter, description="File the answer", status="Pending"
        )
        item = ChecklistItem.objects.create(
            checklist=Checklist.objects.create(task=task, name="Steps"),
            description="Draft it",
        )
        assert "Ticked Draft it" in text(
            call(access_token, "check_task_item", item_id=item.id)
        )
        assert "Unticked Draft it" in text(
            call(access_token, "check_task_item", item_id=item.id, done=False)
        )
        assert "its checklist" in text(
            call(access_token, "delete_task", task_id=task.id)
        )
        assert not Task.objects.exists()

    def test_an_event_deleted(self, access_token, matter, user):
        event = Event.objects.create(
            user=user,
            matter=matter,
            date=timezone.localdate(),
            description="Status hearing",
            status="Pending",
        )
        assert "Status hearing" in text(
            call(access_token, "delete_event", event_id=event.id)
        )
        assert not Event.objects.exists()

    def test_an_intake_opened(self, access_token):
        outcome = text(call(access_token, "add_intake", name="Grace Hopper"))
        assert f"[intake:{Intake.objects.get().id}] Grace Hopper" in outcome
