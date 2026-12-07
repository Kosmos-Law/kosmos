"""The task form's matter combobox: Admin (no matter), then the matters."""

import pytest
from django.urls import reverse

from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def test_the_form_offers_admin_then_matters(client, user, matter):
    task = Task.objects.create(user=user, description="Order toner")

    body = client.get(reverse("tasks:edit", kwargs={"id": task.id})).content.decode()

    assert "matter-combobox-input" in body
    assert 'value="Admin"' in body
    assert body.index('data-value=""') < body.index(f'data-value="{matter.id}"')
    assert ">Admin<" in body


def test_the_forms_admin_is_no_matter(client, user, matter):
    task = Task.objects.create(user=user, matter=matter, description="Order toner")
    client.post(
        reverse("tasks:edit", kwargs={"id": task.id}),
        {
            "description": "Order toner",
            "user": user.id,
            "status": "Pending",
            "importance": 4,
            "matter": "",
        },
    )
    task.refresh_from_db()
    assert task.matter is None
