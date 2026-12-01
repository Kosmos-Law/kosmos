"""A task's description edited in place, on the firm-wide Tasks list and on
a matter's Tasks tab.

What's typed is saved as one line, and an empty or overlong description
is refused with a toast while the task keeps the one it had. A user
limited to assigned matters can't reach a task on someone else's
matter, and a GET changes nothing.
"""

import json

import pytest
from django.urls import reverse

from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def task(user, matter):
    return Task.objects.create(
        user=user, matter=matter, description="File the brief", status="Pending"
    )


def firm_url(task):
    return reverse("tasks:description", args=[task.id])


def matter_url(task):
    return reverse("matters:tasks-description", args=[task.matter_id, task.id])


URLS = pytest.mark.parametrize("url", [firm_url, matter_url], ids=["firm", "matter"])


@URLS
def test_saves_the_description(client, task, url):
    response = client.post(url(task), {"description": "File the reply brief"})

    assert response.status_code in (200, 204)
    assert "HX-Toast" not in response
    task.refresh_from_db()
    assert task.description == "File the reply brief"


@URLS
def test_saves_one_line(client, task, url):
    client.post(url(task), {"description": "  file the\nreply   brief  "})

    task.refresh_from_db()
    # Whitespace runs become one space; the model capitalizes the first letter.
    assert task.description == "File the reply brief"


@URLS
@pytest.mark.parametrize("text", ["", "   ", "x" * 201])
def test_refuses_empty_or_overlong(client, task, url, text):
    response = client.post(url(task), {"description": text})

    assert json.loads(response["HX-Toast"])["type"] == "warning"
    task.refresh_from_db()
    assert task.description == "File the brief"


def test_the_firm_list_comes_back_after_a_save(client, task):
    session = client.session
    session["tasks_filter"] = {
        "status": ["Pending", "In progress", "On hold", "Complete"],
        "order_by": "date_due",
        "filter_label": "all",
    }
    session.save()

    response = client.post(firm_url(task), {"description": "File the reply brief"})

    assert response.status_code == 200
    assert "File the reply brief" in response.content.decode()


def test_the_matter_list_is_told_to_reload(client, task):
    response = client.post(matter_url(task), {"description": "File the reply brief"})

    assert response.status_code == 204
    assert response["HX-Trigger"] == "tasksListChanged"


@URLS
def test_get_changes_nothing(client, task, url):
    response = client.get(url(task), {"description": "Changed"})

    assert response.status_code == 405
    task.refresh_from_db()
    assert task.description == "File the brief"


@URLS
def test_a_restricted_user_cannot_reach_another_matters_task(
    restricted_client, user, other_matter, url
):
    other = Task.objects.create(
        user=user, matter=other_matter, description="Theirs", status="Pending"
    )

    response = restricted_client.post(url(other), {"description": "Mine now"})

    assert response.status_code in (302, 403, 404)
    other.refresh_from_db()
    assert other.description == "Theirs"
