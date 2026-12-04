"""Payments run by date, then by id, before any column sort is picked and
after the Filter dialog saves."""

import pytest
from django.urls import reverse

from apps.invoicing.payments.models import Payment

pytestmark = pytest.mark.django_db


def _listed(client):
    response = client.get(reverse("invoicing:payments-list"))
    return list(response.context["pagination"].get_object_list())


def _save_filter(client, data):
    session = client.session
    session["payments_filter"] = data
    session.save()


@pytest.fixture
def same_day(matter):
    return [
        Payment.objects.create(
            matter=matter, date="2024-05-01", amount=10, payment_method="CARD"
        )
        for _ in range(3)
    ]


def test_filtered_without_sort_runs_by_date_then_id(client, matter, same_day):
    later = Payment.objects.create(
        matter=matter, date="2024-06-01", amount=10, payment_method="CARD"
    )
    _save_filter(client, {"payment_method": "CARD"})

    assert _listed(client) == [later, *reversed(same_day)]


def test_date_sort_breaks_ties_by_id(client, same_day):
    _save_filter(client, {"order_by": "date"})
    assert _listed(client) == same_day

    _save_filter(client, {"order_by": "-date"})
    assert _listed(client) == list(reversed(same_day))


def test_filter_dialog_keeps_the_sort(client):
    _save_filter(client, {"order_by": "matter"})

    client.post(reverse("invoicing:payments-filter"), {"payment_method": "CARD"})

    assert client.session["payments_filter"] == {
        "payment_method": "CARD",
        "order_by": "matter",
    }
