"""The invoice's Details tab edits its discount, message and comment in
place, one at a time, each added only while it is a Draft. The discount and message print
on the invoice, so they change only while it is Draft or Approved (and
remake its PDF); the comment is the firm's own and changes at any time."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

_REFRESH = "apps.invoicing.invoices.views.refresh_invoice_pdf_later"


def _url(invoice, field):
    return reverse(
        "invoicing:invoices-edit-field", kwargs={"pk": invoice.pk, "field": field}
    )


def _set_status(invoice, status):
    invoice.status = status
    invoice.save()


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("discount", "125.50", Decimal("125.50")),
        ("message", "Thank you for your business.", "Thank you for your business."),
        (
            "comment",
            "Client asked for a payment plan.",
            "Client asked for a payment plan.",
        ),
    ],
)
def test_an_unsent_invoice_saves_each_field(client, invoice, field, value, expected):
    _set_status(invoice, "APPROVED")
    with patch(_REFRESH) as refresh:
        response = client.post(_url(invoice, field), {field: value})

    if field == "discount":
        # The totals change, so the tab reloads
        assert response.status_code == 204
        assert response.headers["HX-Trigger"] == "invoiceDetailsChanged"
    else:
        assert response.status_code == 200
        assert "Saved" in response.content.decode()
    invoice.refresh_from_db()
    assert getattr(invoice, field) == expected
    # Only what prints on the invoice remakes its PDF
    assert refresh.called == (field != "comment")


def test_a_get_is_refused(client, invoice):
    _set_status(invoice, "DRAFT")
    assert client.get(_url(invoice, "message")).status_code == 405


@pytest.mark.parametrize("field", ["discount", "message"])
def test_a_sent_invoice_refuses_what_prints(client, invoice, field):
    _set_status(invoice, "SENT")
    before = getattr(invoice, field)
    response = client.post(_url(invoice, field), {field: "5"})

    assert response.status_code == 403
    invoice.refresh_from_db()
    assert getattr(invoice, field) == before


def test_a_sent_invoice_takes_a_comment(client, invoice):
    _set_status(invoice, "SENT")
    with patch(_REFRESH) as refresh:
        response = client.post(_url(invoice, "comment"), {"comment": "Called twice."})

    assert response.status_code == 200
    invoice.refresh_from_db()
    assert invoice.comment == "Called twice."
    refresh.assert_not_called()


def test_a_negative_discount_is_refused(client, invoice):
    _set_status(invoice, "DRAFT")
    response = client.post(_url(invoice, "discount"), {"discount": "-10"})

    # Refused with a toast, and the tab reloads to put back what is saved
    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "invoiceDetailsChanged"
    assert "cannot be negative" in response.headers["HX-Toast"]
    invoice.refresh_from_db()
    assert invoice.discount == 0


def test_a_cleared_discount_is_none(client, invoice):
    invoice.discount = Decimal("40")
    _set_status(invoice, "DRAFT")
    with patch(_REFRESH):
        response = client.post(_url(invoice, "discount"), {"discount": ""})

    assert response.status_code == 204
    invoice.refresh_from_db()
    assert invoice.discount == 0


def test_other_fields_are_not_editable_here(client, invoice):
    _set_status(invoice, "DRAFT")
    response = client.post(_url(invoice, "status"), {"status": "PAID"})

    assert response.status_code == 404


@pytest.mark.parametrize("status", ["DRAFT", "APPROVED", "SENT", "PAID"])
def test_only_a_draft_offers_to_add(client, invoice, status):
    """An empty discount, message or comment is offered only on a Draft;
    after it, the empty ones are left out."""
    _set_status(invoice, status)
    html = _details(client, invoice)

    for field in ("discount", "message", "comment"):
        assert (_url(invoice, field) in html) == (status == "DRAFT")


@pytest.mark.parametrize(
    "status, printed_editable",
    [("APPROVED", True), ("SENT", False), ("PAID", False)],
)
def test_what_is_there_stays_editable_as_far_as_it_can(
    client, invoice, status, printed_editable
):
    invoice.discount = Decimal("10")
    invoice.message = "Thank you."
    invoice.comment = "Slow payer."
    _set_status(invoice, status)
    html = _details(client, invoice)

    assert "Thank you." in html
    assert "Slow payer." in html
    assert (_url(invoice, "discount") in html) == printed_editable
    assert (_url(invoice, "message") in html) == printed_editable
    assert _url(invoice, "comment") in html


def _details(client, invoice):
    response = client.get(
        reverse(
            "invoicing:invoice-tab-content", kwargs={"pk": invoice.pk, "tab": "details"}
        )
    )
    return response.content.decode()


def test_a_discount_shows_the_total_before_and_after(client, invoice):
    invoice.discount = Decimal("10")
    _set_status(invoice, "APPROVED")
    value = invoice.value
    html = _details(client, invoice)

    assert "Before discount" in html
    assert f"{value['pre_discount_total']:,.2f}" in html
    assert f"{value['final_total']:,.2f}" in html


def test_no_discount_shows_no_before(client, invoice):
    _set_status(invoice, "DRAFT")
    assert "Before discount" not in _details(client, invoice)
