"""Referrals report: who sends the firm work, and what it has come to.

For the referrals dated in the chosen range (the session's
"referrals_range", one of RANGES), one row a referral source and one a kind
of source: how many referrals, how many became matters (the conversion
rate), and what those matters have billed and collected to date; and one a
firm, its people under it. Billed and
collected are the matter's own figures (Matter.value: issued invoices net of
comps and discounts, and payments), counted once a matter.

A referral's firm is the firm its source was at when it was made
(Referral.firm); a referral from a firm itself, with no one person named,
is the firm's own.
"""

import datetime
from collections import defaultdict
from decimal import Decimal

from django.utils import timezone

from apps.contacts.models import SOURCE_TYPES, Contact
from apps.intakes.models import Referral

RANGES = {
    "12m": "Last 12 months",
    "year": "This year",
    "last-year": "Last year",
    "all": "All time",
}
DEFAULT_RANGE = "12m"


def resolve_range(key, today=None):
    """The range's key, label and dates (start inclusive, end exclusive;
    None for no bound)."""
    today = today or timezone.localdate()
    if key not in RANGES:
        key = DEFAULT_RANGE
    if key == "12m":
        start, end = _months_back(today, 12), None
    elif key == "year":
        start, end = datetime.date(today.year, 1, 1), None
    elif key == "last-year":
        start = datetime.date(today.year - 1, 1, 1)
        end = datetime.date(today.year, 1, 1)
    else:
        start = end = None
    return key, RANGES[key], start, end


def _months_back(today, months):
    """The first of the month, ``months`` months before this one's next
    (the last 12 months take in this month and the eleven before it)."""
    year, month = today.year, today.month - (months - 1)
    while month < 1:
        month += 12
        year -= 1
    return datetime.date(year, month, 1)


class Tally:
    """One row's figures: its referrals, its matters (each once) and their
    billed and collected, and its latest referral."""

    def __init__(self, money):
        self.money = money
        self.referrals = 0
        self.matters = set()
        self.last = None
        self.sources = set()

    def add(self, referral):
        self.referrals += 1
        self.sources.add(referral.source_id)
        if referral.matter_id:
            self.matters.add(referral.matter_id)
        if referral.date and (self.last is None or referral.date > self.last):
            self.last = referral.date

    def row(self, **extra):
        matters = len(self.matters)
        return {
            "referrals": self.referrals,
            "matter_count": matters,
            "conversion": round(matters / self.referrals * 100)
            if self.referrals
            else 0,
            "billed": sum((self.money[m][0] for m in self.matters), Decimal("0")),
            "collected": sum((self.money[m][1] for m in self.matters), Decimal("0")),
            "last": self.last,
            "sources": len(self.sources),
        } | extra


def _money(matters):
    """Each matter's billed and collected to date."""
    money = {}
    for matter in matters:
        invoices = matter.value["invoices"]
        money[matter.pk] = (
            Decimal(invoices["billed"] or 0),
            Decimal(invoices["payment_sum"] or 0),
        )
    return money


def _ranked(rows):
    return sorted(rows, key=lambda r: (-r["referrals"], -r["matter_count"], r["name"]))


def build_referrals_context(request):
    key, label, start, end = resolve_range(request.session.get("referrals_range"))

    referrals = Referral.objects.select_related("source", "firm", "matter")
    if start:
        referrals = referrals.filter(date__gte=start)
    if end:
        referrals = referrals.filter(date__lt=end)
    referrals = list(referrals)
    money = _money({r.matter_id: r.matter for r in referrals if r.matter}.values())

    # The contacts that are firms: one someone works at, or one a referral
    # was made under
    firm_ids = set(
        Contact.objects.filter(firm_members__isnull=False).values_list("pk", flat=True)
    ) | {r.firm_id for r in referrals if r.firm_id}

    totals = Tally(money)
    by_source = defaultdict(lambda: Tally(money))
    by_kind = defaultdict(lambda: Tally(money))
    by_firm = defaultdict(lambda: Tally(money))
    in_firm = defaultdict(lambda: defaultdict(lambda: Tally(money)))
    contacts = {}
    for referral in referrals:
        source = referral.source
        contacts[source.pk] = source
        totals.add(referral)
        by_source[source.pk].add(referral)
        by_kind[source.source_type].add(referral)
        firm = referral.firm or (source if source.pk in firm_ids else None)
        if firm:
            contacts[firm.pk] = firm
            by_firm[firm.pk].add(referral)
            in_firm[firm.pk][source.pk].add(referral)

    kinds = dict(SOURCE_TYPES)
    gone = "No longer a source"
    source_rows = _ranked(
        tally.row(
            source=contacts[pk],
            name=contacts[pk].name,
            kind=kinds.get(contacts[pk].source_type, gone),
        )
        for pk, tally in by_source.items()
    )
    firm_rows = _ranked(
        tally.row(
            source=contacts[pk],
            name=contacts[pk].name,
            people_count=sum(1 for source_pk in in_firm[pk] if source_pk != pk),
            people=_ranked(
                member.row(
                    source=contacts[source_pk],
                    name=contacts[source_pk].name,
                    is_firm=source_pk == pk,
                )
                for source_pk, member in in_firm[pk].items()
            ),
        )
        for pk, tally in by_firm.items()
    )
    kind_rows = [
        by_kind[value].row(kind=kind_label)
        for value, kind_label in SOURCE_TYPES
        if value in by_kind
    ]
    if "" in by_kind:
        kind_rows.append(by_kind[""].row(kind=gone))

    return {
        "app": "reports",
        "subapp": "referrals",
        "range": key,
        "range_label": label,
        "ranges": RANGES,
        "source_rows": source_rows,
        "firm_rows": firm_rows,
        "kind_rows": kind_rows,
        "totals": totals.row(),
    }
