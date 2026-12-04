"""The Referrals report: by source and by kind of source, over a range of
referral dates, how many referrals became matters and what those matters
have collected (and billed), each matter counted once."""

import datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.contacts.models import Contact
from apps.intakes.models import Intake, Referral
from apps.invoicing.payments.models import Payment
from apps.matters.models import Matter
from apps.reports.referrals.aggregation import build_referrals_context, resolve_range

pytestmark = pytest.mark.django_db

TODAY = datetime.date(2026, 12, 4)


def _context(range_key="all"):
    return build_referrals_context(
        SimpleNamespace(session={"referrals_range": range_key})
    )


@pytest.fixture
def ann():
    return Contact.objects.create(name="Ann Attorney", source_type="attorney")


@pytest.fixture
def abe():
    return Contact.objects.create(name="Abe Agent", source_type="agent")


def _referral(source, date, matter=None):
    intake = Intake.objects.create(name=f"Intake {date}", date=date, status="Open")
    return Referral.objects.create(
        source=source, intake=intake, matter=matter, date=date
    )


def test_ranges():
    assert resolve_range("12m", TODAY)[2] == datetime.date(2026, 1, 1)
    assert resolve_range("year", TODAY)[2:] == (datetime.date(2026, 1, 1), None)
    assert resolve_range("last-year", TODAY)[2:] == (
        datetime.date(2025, 1, 1),
        datetime.date(2026, 1, 1),
    )
    assert resolve_range("all", TODAY)[2:] == (None, None)
    assert resolve_range("nonsense", TODAY)[0] == "12m"


def test_by_source_and_by_kind(ann, abe):
    client = Contact.objects.create(name="Client")
    matter = Matter.objects.create(
        name="Client v. Neighbor", status="Open", client=client
    )
    Payment.objects.create(
        matter=matter,
        date="2026-06-01",
        amount=Decimal("1500.00"),
        payment_method="CHECK",
    )
    _referral(ann, "2026-03-01", matter)
    _referral(ann, "2026-05-01")
    _referral(abe, "2026-04-01")

    context = _context()

    ann_row, abe_row = context["source_rows"]
    assert ann_row["source"] == ann
    assert (ann_row["referrals"], ann_row["matter_count"], ann_row["conversion"]) == (
        2,
        1,
        50,
    )
    assert ann_row["collected"] == Decimal("1500.00")
    assert ann_row["last"] == datetime.date(2026, 5, 1)
    assert abe_row["referrals"] == 1
    kinds = {row["kind"]: row for row in context["kind_rows"]}
    assert kinds["Attorney"]["sources"] == 1
    assert kinds["Real estate agent"]["referrals"] == 1
    assert context["totals"]["referrals"] == 3
    assert context["totals"]["collected"] == Decimal("1500.00")


def test_a_matter_is_counted_once(ann, abe):
    client = Contact.objects.create(name="Client")
    matter = Matter.objects.create(name="Shared", status="Open", client=client)
    Payment.objects.create(
        matter=matter,
        date="2026-06-01",
        amount=Decimal("900.00"),
        payment_method="CHECK",
    )
    _referral(ann, "2026-03-01", matter)
    Referral.objects.create(source=abe, matter=matter, date="2026-03-02")

    totals = _context()["totals"]

    assert totals["matter_count"] == 1
    assert totals["collected"] == Decimal("900.00")


def test_the_range_counts_referral_dates(ann):
    _referral(ann, "2019-01-01")
    _referral(ann, datetime.date.today())

    assert _context("all")["totals"]["referrals"] == 2
    assert _context("12m")["totals"]["referrals"] == 1


def test_the_page_and_the_range_control(ann):
    user = CustomUser.objects.create(
        username="Rae", email="rae@example.com", perm_reports=True
    )
    client = Client()
    client.force_login(user)
    client.get("/dash/")
    _referral(ann, datetime.date.today())

    page = client.get(reverse("reports:referrals-index"))
    assert page.status_code == 200
    assert "Ann Attorney" in page.content.decode()

    response = client.post(reverse("reports:referrals-range", args=["all"]))
    assert response.status_code == 204
    assert client.session["referrals_range"] == "all"


def test_by_firm_with_its_people(ann, abe):
    firm = Contact.objects.create(name="Campbell & Brannon", source_type="attorney")
    ann.source_firm = firm
    ann.save()
    _referral(ann, "2026-03-01").__class__.objects.filter(source=ann).update(firm=firm)
    Referral.objects.create(source=firm, date="2026-04-01")
    _referral(abe, "2026-04-02")

    [row] = _context()["firm_rows"]

    assert row["source"] == firm
    assert row["referrals"] == 2
    people = {p["name"]: p for p in row["people"]}
    assert people["Ann Attorney"]["referrals"] == 1
    assert people["Campbell & Brannon"]["is_firm"]


def test_a_referral_counts_under_the_firm_it_was_made_at(ann):
    old = Contact.objects.create(name="Old Firm", source_type="attorney")
    new = Contact.objects.create(name="New Firm", source_type="attorney")
    Referral.objects.create(source=ann, firm=old, date="2026-03-01")
    ann.source_firm = new
    ann.save()

    rows = {r["name"]: r for r in _context()["firm_rows"]}

    assert rows["Old Firm"]["referrals"] == 1
    assert "New Firm" not in rows
