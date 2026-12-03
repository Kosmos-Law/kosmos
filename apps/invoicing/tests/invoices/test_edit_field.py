"""The invoice's Details tab edits its discount, message and comment one at
a time. The discount and message print on the invoice, so they change only
while it is Draft or Approved (and remake its PDF); the comment is the
firm's own and changes at any time."""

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

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "invoiceDetailsChanged"
    invoice.refresh_from_db()
    assert getattr(invoice, field) == expected
    # Only what prints on the invoice remakes its PDF
    assert refresh.called == (field != "comment")


def test_the_modal_shows_the_one_field(client, invoice):
    _set_status(invoice, "DRAFT")
    response = client.get(_url(invoice, "message"))

    assert response.status_code == 200
    html = response.content.decode()
    assert 'name="message"' in html
    assert 'name="comment"' not in html
    assert 'name="discount"' not in html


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

    assert response.status_code == 204
    invoice.refresh_from_db()
    assert invoice.comment == "Called twice."
    refresh.assert_not_called()


def test_a_negative_discount_is_refused(client, invoice):
    _set_status(invoice, "DRAFT")
    response = client.post(_url(invoice, "discount"), {"discount": "-10"})

    assert response.status_code == 200
    assert "cannot be negative" in response.content.decode()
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


@pytest.mark.parametrize(
    "status, editable",
    [("DRAFT", True), ("APPROVED", True), ("SENT", False), ("PAID", False)],
)
def test_the_details_tab_offers_what_can_change(client, invoice, status, editable):
    _set_status(invoice, status)
    response = client.get(
        reverse(
            "invoicing:invoice-tab-content", kwargs={"pk": invoice.pk, "tab": "details"}
        )
    )

    html = response.content.decode()
    assert (_url(invoice, "discount") in html) == editable
    assert (_url(invoice, "message") in html) == editable
    assert _url(invoice, "comment") in html
