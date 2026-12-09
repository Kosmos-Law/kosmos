"""The Activity report's By Matter table: the same window and totals as the
By User table, one row a matter."""

from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import CustomUser
from apps.activity.time.models import TimeEntry
from apps.matters.models import Matter

pytestmark = pytest.mark.django_db


def _report():
    user = CustomUser.objects.create(
        username="Rae", first_name="Rae", email="rae@example.com", perm_reports=True
    )
    today = timezone.localdate()
    busy = Matter.objects.create(name="Acme v. Roe", billable=True)
    quiet = Matter.objects.create(name="Estate of Poe", billable=True)
    unbilled = Matter.objects.create(name="Office", billable=False)
    for matter, hours in (
        (quiet, "1.0"),
        (busy, "2.5"),
        (busy, "1.5"),
        (unbilled, "9.0"),
    ):
        TimeEntry.objects.create(
            user=user, matter=matter, date=today, hours=Decimal(hours), rate=100
        )
    client = Client()
    client.force_login(user)
    client.get("/dash/")
    return client.get("/reports/activity/"), busy


def test_the_matter_table_lists_each_billable_matter_busiest_first():
    response, _ = _report()

    rows = response.context["matter_rows"]
    assert [(r["label"], r["total_hours"]) for r in rows] == [
        ("Acme v. Roe", Decimal("4.0")),
        ("Estate of Poe", Decimal("1.0")),
    ]
    assert rows[0]["cells"][-1] == {
        "hours": Decimal("4.0"),
        "fees": Decimal("400"),
        "entries_count": 2,
    }
    assert rows[0]["cells"][0]["hours"] == 0


def test_the_matter_table_adds_up_to_the_user_table():
    response, busy = _report()

    context = response.context
    assert (
        sum(r["total_hours"] for r in context["matter_rows"])
        == context["grand_total_hours"]
    )
    assert (
        reverse("matters:detail", kwargs={"id": busy.id}) in response.content.decode()
    )
