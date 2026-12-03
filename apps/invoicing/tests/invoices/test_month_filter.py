"""The Invoices list's month dropdown: a month is the Filter dialog's
issue-date range, set to that month's first and last days."""

from datetime import date

import pytest
from django.urls import reverse

from apps.invoicing.months import month_range, recent_months, selected_month

pytestmark = pytest.mark.django_db


def test_recent_months_run_back_across_the_year():
    months = recent_months(date(2026, 2, 14), count=3)
    assert months == [
        ("2026-02", "This Month"),
        ("2026-01", "Last Month"),
        ("2025-12", "December"),
    ]


def test_month_range():
    assert month_range("2024-02") == (date(2024, 2, 1), date(2024, 2, 29))
    assert month_range("all") is None


def test_selected_month():
    assert selected_month("", "") == ""
    assert selected_month("2026-11-01", "2026-11-30") == "2026-11"
    assert selected_month("2026-11-01", "2026-11-15") == "custom"
    assert selected_month("2026-11-01", "") == "custom"


def _pick(client, month):
    return client.post(reverse("invoicing:invoices-filter-month", args=[month]))


def test_picking_a_month_sets_the_issue_dates_and_keeps_sent(client):
    response = _pick(client, "2026-11")

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "invoicesChanged"
    data = client.session["invoices_filter"]
    assert data["date_issued_min"] == "2026-11-01"
    assert data["date_issued_max"] == "2026-11-30"
    # The unfiltered list's Sent stays on
    assert data["status"] == "SENT"


def test_all_months_clears_the_dates_and_keeps_the_rest(client):
    session = client.session
    session["invoices_filter"] = {
        "status": "PAID",
        "date_issued_min": "2026-11-01",
        "date_issued_max": "2026-11-30",
    }
    session.save()

    _pick(client, "all")

    assert client.session["invoices_filter"] == {"status": "PAID"}


def test_the_list_shows_the_month_and_only_its_invoices(client, invoice):
    invoice.status = "SENT"
    invoice.date_issued = date(2025, 11, 10)
    invoice.save()
    _pick(client, "2025-11")
    html = client.get(reverse("invoicing:invoices-list")).content.decode()
    # Older than the menu's months, so named in full
    assert '<span class="shown">November 2025</span>' in html
    assert f'id="invoice-{invoice.id}"' in html

    _pick(client, "2025-10")
    html = client.get(reverse("invoicing:invoices-list")).content.decode()
    assert f'id="invoice-{invoice.id}"' not in html


def test_a_month_lights_the_dropdown_not_the_filter_button(client):
    _pick(client, "2026-11")
    response = client.get(reverse("invoicing:invoices-list"))
    assert response.context["filter_active"] is False
    assert response.context["selected_month"] == "2026-11"


def test_a_recent_month_is_named_as_the_menu_names_it():
    from apps.invoicing.months import month_label

    months = recent_months(date(2026, 12, 3))
    assert month_label("2026-11", months) == "Last Month"
    assert month_label("2025-11", months) == "November 2025"


@pytest.mark.parametrize("name", ["payments", "credits"])
def test_payments_and_credits_take_a_month_on_their_dates(client, name):
    response = client.post(reverse(f"invoicing:{name}-filter-month", args=["2026-02"]))

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == f"{name}Changed"
    assert client.session[f"{name}_filter"] == {
        "date_min": "2026-02-01",
        "date_max": "2026-02-28",
    }
    html = client.get(reverse(f"invoicing:{name}-list")).content.decode()
    assert '<span class="shown">February 2026</span>' in html or "Last Month" in html
    assert (
        client.get(reverse(f"invoicing:{name}-list")).context["filter_active"] is False
    )


@pytest.mark.parametrize("name", ["payments", "credits"])
def test_a_filter_on_a_closed_matter_still_holds(name, matter):
    from apps.invoicing.credits.filters import CreditsFilter
    from apps.invoicing.credits.models import Credit
    from apps.invoicing.payments.filters import PaymentFilter
    from apps.invoicing.payments.models import Payment

    model, filterset = (
        (Payment, PaymentFilter) if name == "payments" else (Credit, CreditsFilter)
    )
    model.objects.create(matter=matter, amount=10, date=date(2026, 11, 2))
    matter.status = "Closed"
    matter.save()

    form = filterset({"matter": str(matter.id)}).form
    assert form.is_valid(), form.errors
