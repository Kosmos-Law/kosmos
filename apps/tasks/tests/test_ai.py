import json
from datetime import date

import pytest
from django.urls import reverse

from apps.tasks.ai import interpret_quick_add
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


class TestInterpretQuickAdd:
    def _mock_gemini(self, monkeypatch, reply):
        monkeypatch.setattr(
            "apps.llm.gemini_client.send_to_gemini_streaming",
            lambda *args, **kwargs: (reply, 10, 5),
        )

    def test_bare_json(self, user, monkeypatch):
        self._mock_gemini(
            monkeypatch, '{"description": "Call the client", "matter": null}'
        )
        entry = interpret_quick_add("call the client", user)
        assert entry["description"] == "Call the client"

    def test_fenced_json_tolerated(self, user, monkeypatch):
        self._mock_gemini(
            monkeypatch, '```json\n{"description": "Call the client"}\n```'
        )
        assert interpret_quick_add("call the client", user) is not None

    def test_garbage_returns_none(self, user, monkeypatch):
        self._mock_gemini(monkeypatch, "I cannot help with that.")
        assert interpret_quick_add("call the client", user) is None


class TestQuickAddView:
    def test_ai_entry_creates_task(self, client, user, matter, monkeypatch):
        monkeypatch.setattr(
            "apps.tasks.views._quick_add_ai_entry",
            lambda request: {
                "description": "Call the Smith client",
                "matter": matter.name,
                "user": None,
                "due": "2026-08-07",
                "importance": None,
            },
        )
        response = client.post(
            reverse("tasks:add-quick"), {"description": "whatever the user typed"}
        )
        assert response.status_code == 204
        assert response.headers["HX-Trigger"] == "tasksListChanged"
        task = Task.objects.get()
        assert task.description == "Call the Smith client"
        assert task.matter == matter
        assert task.date_due == date(2026, 8, 7)
        assert task.user == user
        assert task.importance == 4
        assert task.id in client.session["new_task_ids"]
        assert client.session["last_quick_task_matter"] == matter.id
        # The new row is the confirmation on desktop; only phones toast.
        assert json.loads(response.headers["HX-Toast"])["mobile_only"] is True

    def test_ai_unresolved_matter_files_under_admin(self, client, user, monkeypatch):
        monkeypatch.setattr(
            "apps.tasks.views._quick_add_ai_entry",
            lambda request: {
                "description": "Call about the fence",
                "matter": "No Such Matter",
                "user": None,
                "due": None,
                "importance": None,
            },
        )
        response = client.post(
            reverse("tasks:add-quick"), {"description": "call about the fence"}
        )
        assert response.status_code == 204
        task = Task.objects.get()
        assert task.matter is None
        assert task.date_due == date.today()
        # The confirmation stays desktop-silent; the misfiling warning rides
        # with it (toasts stack) and shows everywhere.
        assert json.loads(response.headers["HX-Toast"])["mobile_only"] is True
        toasts = json.loads(response.headers["HX-Toasts"])
        assert [t["type"] for t in toasts] == ["warning"]
        assert "mobile_only" not in toasts[0]

    def test_ai_failure_falls_back_to_legacy(self, client, user, monkeypatch):
        from apps.settings.models import Firm

        Firm.objects.create(name="Test Firm", quick_task_ai=True)

        def boom(text, user, recent_matter=None, model="gemini-flash"):
            raise Exception("Gemini down")

        monkeypatch.setattr("apps.tasks.ai.interpret_quick_add", boom)
        response = client.post(
            reverse("tasks:add-quick"), {"description": "Plain legacy task"}
        )
        assert response.status_code == 204
        task = Task.objects.get()
        assert task.description == "Plain legacy task"
        assert task.date_due == date.today()


class TestQuickAddAiOptIn:
    """The AI interpreter is a firm-level opt-in; fuzzy is the default."""

    def test_placeholder_teaches_the_active_syntax(self, client, user, task):
        from apps.settings.models import Firm

        response = client.get(reverse("tasks:index"))
        assert b"Matter - Description" in response.content

        Firm.objects.create(name="Test Firm", quick_task_ai=True)
        response = client.get(reverse("tasks:index"))
        assert b"Describe a task in plain language" in response.content

    def test_off_by_default_never_calls_ai(self, client, user, monkeypatch):
        called = []
        monkeypatch.setattr(
            "apps.tasks.ai.interpret_quick_add",
            lambda *args, **kwargs: called.append(1),
        )
        response = client.post(
            reverse("tasks:add-quick"), {"description": "Plain fuzzy task"}
        )
        assert response.status_code == 204
        assert not called
        assert Task.objects.get().description == "Plain fuzzy task"

    def test_opted_in_firm_routes_to_configured_model(self, client, user, monkeypatch):
        from apps.settings.models import Firm

        Firm.objects.create(
            name="Test Firm", quick_task_ai=True, quick_task_ai_model="claude-sonnet"
        )
        monkeypatch.setattr(
            "apps.llm.anthropic_client.send_to_claude",
            lambda *args, **kwargs: ('{"description": "Call the client"}', 10, 5),
        )
        response = client.post(
            reverse("tasks:add-quick"), {"description": "call the client"}
        )
        assert response.status_code == 204
        assert Task.objects.get().description == "Call the client"


class TestMatterContext:
    """The matters the model reads carry their people, so a line naming a
    person finds the matter that person is on."""

    def test_a_matter_lists_its_client_and_people(self, user, matter):
        from apps.contacts.models import Contact
        from apps.matters.models import Group, Relationship, Role
        from apps.tasks.ai import _matter_lines

        client = Contact.objects.create(user=user, name="Kannan Madasamy")
        adversary = Contact.objects.create(user=user, name="Mike Rucker")
        matter.client = client
        matter.description = "Construction"
        matter.save()
        Relationship.objects.create(
            matter=matter,
            contact=client,
            role=Role.objects.create(name="Client"),
            group=Group.objects.create(name="Client", order=1),
        )
        Relationship.objects.create(
            matter=matter,
            contact=adversary,
            role=Role.objects.create(name="Adversary"),
            group=Group.objects.create(name="Adversary", order=2),
        )

        lines = _matter_lines(user)

        assert (
            "- Sample Test Matter — client: Kannan Madasamy; "
            "people: Mike Rucker (Adversary, Adversary); Construction"
        ) in lines


class TestNearMissMatter:
    """A matter name from the model that is close but not exact is read
    as a typed prefix is: taken when one matter clearly fits."""

    def _entry(self, monkeypatch, name):
        monkeypatch.setattr(
            "apps.tasks.views._quick_add_ai_entry",
            lambda request: {
                "description": "Draft the counteroffer",
                "matter": name,
                "user": None,
                "due": None,
                "importance": None,
            },
        )

    @pytest.mark.parametrize("name", ["Sample-Test-Matter", "Sample Test"])
    def test_a_near_miss_finds_the_matter(self, client, matter, monkeypatch, name):
        self._entry(monkeypatch, name)
        client.post(reverse("tasks:add-quick"), {"description": "draft it"})
        assert Task.objects.get().matter == matter

    def test_two_close_matters_are_not_guessed_between(
        self, client, user, matter, practice_area, monkeypatch
    ):
        from apps.matters.models import Matter

        Matter.objects.create(
            user=user,
            name="Sample Test Matters",
            status="Open",
            practice_area=practice_area,
        )
        self._entry(monkeypatch, "Sample")
        client.post(reverse("tasks:add-quick"), {"description": "draft it"})
        assert Task.objects.get().matter is None
