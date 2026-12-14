"""The seed is written against the models as they are. This runs it, so a
model change that breaks it fails here and not in the demo's next build."""

import pytest

from apps.demo import DEMO_USER_EMAIL
from apps.demo.seed import MATTERS, seed


@pytest.mark.django_db
def test_the_seed_builds_and_every_section_has_something_in_it():
    from apps.accounts.models import CustomUser
    from apps.activity.time.models import TimeEntry
    from apps.calendar.models import Event
    from apps.intakes.models import Intake
    from apps.invoicing.invoices.models import Invoice
    from apps.matters.models import Matter
    from apps.tasks.models import Task
    from apps.trust.models import Transaction

    seed()

    demo_user = CustomUser.objects.get(email=DEMO_USER_EMAIL)
    assert demo_user.is_admin and not demo_user.has_usable_password()
    assert Matter.objects.filter(billable=True).count() == len(MATTERS)
    for model in (Task, Event, TimeEntry, Intake, Transaction):
        assert model.objects.exists(), model.__name__
    statuses = set(Invoice.objects.values_list("status", flat=True))
    assert {"DRAFT", "SENT", "PAID"} <= statuses
    assert all(
        invoice.amount_remaining == 0
        for invoice in Invoice.objects.filter(status="PAID")
    )
