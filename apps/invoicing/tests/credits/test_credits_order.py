"""Credits and invoices run by date, then by id, before any column sort is
picked; the credits Filter dialog keeps the sort."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.invoicing.credits.models import Credit
from apps.invoicing.invoices.models import Invoice

pytestmark = pytest.mark.django_db


def _listed(client, name):
    response = client.get(reverse(f"invoicing:{name}-list"))
    return list(response.context["pagination"].get_object_list())


def _save_filter(client, key, data):
    session = client.session
    session[key] = data
    session.save()


def _credit(matter, date):
    return Credit.objects.create(
        matter=matter, date=date, amount=Decimal("10.00"), detail="Credit"
    )


def test_credits_filtered_without_sort_run_by_date_then_id(client, matter):
    same_day = [_credit(matter, "2024-05-01") for _ in range(3)]
    later = _credit(matter, "2024-06-01")
    _save_filter(client, "credits_filter", {"matter": matter.id})

    assert _listed(client, "credits") == [later, *reversed(same_day)]


def test_credits_filter_dialog_keeps_the_sort(client, matter):
    _save_filter(client, "credits_filter", {"order_by": "-date"})

    client.post(reverse("invoicing:credits-filter"), {"matter": matter.id})

    assert client.session["credits_filter"]["order_by"] == "-date"


def test_invoices_without_sort_run_by_issue_date_then_id(client, user, matter):
    def invoice(issued):
        return Invoice.objects.create(
            created_by=user,
            matter=matter,
            date_limit="2024-12-31",
            date_issued=issued,
            status="SENT",
        )

    # Created first but issued last: issue date, not creation, leads
    later = invoice("2024-06-01")
    same_day = [invoice("2024-05-01") for _ in range(3)]

    assert _listed(client, "invoices") == [later, *reversed(same_day)]
