"""The old /tasks address, which only redirected to the index, is gone; the
one link that used it (the Admin link on a matterless row) is plain text."""

import pytest
from django.template.loader import render_to_string
from django.urls import NoReverseMatch, reverse

from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def test_select_route_is_gone(client):
    with pytest.raises(NoReverseMatch):
        reverse("tasks:select")
    response = client.get("/tasks")
    assert response.status_code == 301
    assert response["Location"] == reverse("tasks:index")


def test_admin_is_plain_text(user):
    task = Task(user=user, description="Order toner", status="Pending")
    html = render_to_string("tasks/matter.html", {"task": task})
    assert "Admin" in html
    assert "<a " not in html
