import uuid

from django.db import models
from simple_history.models import HistoricalRecords

from apps.matters.models import Matter
from utils.models import AuditMixin


def invoice_upload_path(instance, filename):
    return f"invoices/{instance.matter_id}/{instance.pk}.pdf"


INVOICE_STATUS = (
    ("DRAFT", "Draft"),
    ("APPROVED", "Approved"),
    ("SENT", "Sent"),
    ("DEFERRED", "Deferred"),
    ("PAID", "Paid"),
    ("UNCOLLECTIBLE", "Uncollectible"),
    ("VOID", "Void"),
)

# Assembled but not yet issued to the client. Work on these invoices is still
# work in progress, not a receivable: it stays out of the ledger and balance due.
UNSENT_STATUSES = ("DRAFT", "APPROVED")

# Issued and awaiting payment: the statuses a payment or credit can be
# applied to, and the only ones a reopened invoice goes back to.
OPEN_STATUSES = ("SENT", "DEFERRED")


class Invoice(AuditMixin, models.Model):
    # Opaque public identifier for tokenized payment links (never expose the
    # sequential pk publicly). Rotating it invalidates outstanding links.
    uuid = models.UUIDField(default=uuid.uuid4, editable=False, null=True, unique=True)
    matter = models.ForeignKey(Matter, on_delete=models.SET_NULL, null=True, blank=True)
    date_limit = models.DateField()
    date_issued = models.DateField()
    message = models.TextField(null=True, blank=True)
    comment = models.TextField(null=True, blank=True)
    show_comp = models.BooleanField(default=True)
    discount = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=INVOICE_STATUS, default="DRAFT")
    pdf_file = models.FileField(upload_to=invoice_upload_path, null=True, blank=True)
    # Last time the invoice was successfully emailed to the client. NULL = never
    # sent from the app; see InvoiceTransmission for the full send history.
    date_sent = models.DateTimeField(null=True, blank=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"Invoice #{self.id}"

    class Meta:
        indexes = [models.Index(fields=["matter"])]
        db_table = "app_invoicing_invoice"

    def unapproved_time(self):
        """The invoice's time entries still waiting for a person's approval
        (ones the AI logged). A Draft cannot be approved or sent while any
        remain: see approval_hold()."""
        from apps.activity.time.models import TimeEntry

        return TimeEntry.objects.filter(invoice=self, needs_approval=True)

    def approval_hold(self):
        """Why this invoice cannot leave Draft, or None when it can: a
        sentence naming the time entries that need approval. Only a Draft
        is held; once approved, its entries were approved first."""
        if self.status != "DRAFT":
            return None
        count = self.unapproved_time().count()
        if not count:
            return None
        return (
            f"Invoice #{self.id} has {count} time "
            f"{'entry' if count == 1 else 'entries'} that need approval. "
            "Approve them on the Activity tab first."
        )

    def save(self, *args, **kwargs):
        from apps.activity.expenses.models import ExpenseEntry
        from apps.activity.flat_fees.models import FlatFeeEntry
        from apps.activity.time.models import TimeEntry

        invoice = super().save(*args, **kwargs)

        if self.status == "DRAFT":
            TimeEntry.objects.filter(
                matter=self.matter,
                date__lte=self.date_limit,
                invoice__isnull=True,
                entered=False,
            ).update(invoice_id=self.id)

            ExpenseEntry.objects.filter(
                matter=self.matter,
                date__lte=self.date_limit,
                invoice__isnull=True,
                entered=False,
            ).update(invoice_id=self.id)

            FlatFeeEntry.objects.filter(
                matter=self.matter,
                date__lte=self.date_limit,
                invoice__isnull=True,
                entered=False,
            ).update(invoice_id=self.id)

        return invoice

    def void(self):
        """Void this invoice: release entries, remove applications, set status."""
        from apps.activity.expenses.models import ExpenseEntry
        from apps.activity.flat_fees.models import FlatFeeEntry
        from apps.activity.time.models import TimeEntry

        TimeEntry.objects.filter(invoice=self).update(invoice=None)
        ExpenseEntry.objects.filter(invoice=self).update(invoice=None)
        FlatFeeEntry.objects.filter(invoice=self).update(invoice=None)

        self.applications.all().delete()
        self.credit_applications.all().delete()

        Invoice.objects.filter(pk=self.pk).update(status="VOID")
        self.status = "VOID"

    @property
    def is_draft(self):
        return self.status == "DRAFT"

    @property
    def is_unsent(self):
        """Not yet gone out (Draft or Approved): what prints on it can change."""
        return self.status in UNSENT_STATUSES

    @property
    def status_display(self):
        return dict(INVOICE_STATUS).get(self.status)

    @property
    def has_pending_payment(self):
        """True if an applied online payment is still awaiting settlement
        (eCheck/ACH). While true, a PAID status is provisional — the payment can
        still be returned, which reverts the invoice to unpaid."""
        return self.applications.filter(payment__processor_status="pending").exists()

    def reopen_if_no_longer_covered(self):
        """After a payment or credit is taken off: a Paid invoice that is no
        longer covered goes back to the status it was paid from, Sent or
        Deferred.

        ``amount_remaining`` alone cannot decide this. It counts a Paid
        invoice with no allocations as paid in full (invoices from before
        allocations existed look like that), so an invoice whose *last*
        allocation was just removed would stay Paid. Removing an allocation
        proves the invoice is not one of those, hence the explicit check."""
        if self.status != "PAID":
            return
        has_allocations = (
            self.applications.exists() or self.credit_applications.exists()
        )
        if not has_allocations or self.amount_remaining > 0:
            self.status = self.status_before_paid
            self.save(update_fields=["status"])

    @property
    def status_before_paid(self):
        """The status this invoice was paid from, read from its history: a
        Deferred invoice whose payment falls through is still deferred. Sent
        when the history does not say (an invoice that was never Sent or
        Deferred, or one from before its history was kept)."""
        previous = (
            self.history.exclude(status="PAID")
            .order_by("-history_date", "-history_id")
            .values_list("status", flat=True)
            .first()
        )
        return previous if previous in OPEN_STATUSES else "SENT"

    @property
    def amount_remaining(self):
        """
        Calculate the amount still owed on this invoice after allocations.

        Hybrid approach for backward compatibility:
        - If status is "VOID" or "UNCOLLECTIBLE", return 0 (cancelled / written off
          as bad debt — nothing collectible)
        - If status is "PAID" and no allocations exist, return 0 (legacy invoices)
        - Otherwise, calculate based on allocations (new allocation system)
        """
        if self.status in ("VOID", "UNCOLLECTIBLE"):
            return 0

        total = self.value["final_total"]
        payment_allocated = (
            self.applications.aggregate(models.Sum("amount_applied"))[
                "amount_applied__sum"
            ]
            or 0
        )
        credit_allocated = (
            self.credit_applications.aggregate(models.Sum("amount_applied"))[
                "amount_applied__sum"
            ]
            or 0
        )

        # Legacy support: PAID invoices without allocations are considered fully paid
        if self.status == "PAID" and payment_allocated == 0 and credit_allocated == 0:
            return 0

        return total - payment_allocated - credit_allocated

    @property
    def value(self):
        from django.db.models import Case, DecimalField, F, Sum, Value, When

        from apps.activity.expenses.models import ExpenseEntry
        from apps.activity.flat_fees.models import FlatFeeEntry
        from apps.activity.time.models import TimeEntry

        # Aggregate fees using database-level calculation
        fee_result = TimeEntry.objects.filter(invoice=self.id).aggregate(
            gross_fees=Sum(
                F("hours") * F("rate"),
                output_field=DecimalField(max_digits=10, decimal_places=2),
            ),
            comp_fees=Sum(
                Case(
                    When(comp=True, then=F("hours") * F("rate")),
                    default=Value(0),
                    output_field=DecimalField(max_digits=10, decimal_places=2),
                )
            ),
        )
        gross_fees = fee_result["gross_fees"] or 0
        comp_fees = fee_result["comp_fees"] or 0
        net_fees = gross_fees - comp_fees

        # Aggregate expenses using database-level calculation
        expense_result = ExpenseEntry.objects.filter(invoice=self.id).aggregate(
            gross_expenses=Sum("amount"),
            comp_expenses=Sum(
                Case(
                    When(comp=True, then=F("amount")),
                    default=Value(0),
                    output_field=DecimalField(max_digits=10, decimal_places=2),
                )
            ),
        )
        gross_expenses = expense_result["gross_expenses"] or 0
        comp_expenses = expense_result["comp_expenses"] or 0
        net_expenses = gross_expenses - comp_expenses

        # Aggregate flat fees using database-level calculation
        flat_fee_result = FlatFeeEntry.objects.filter(invoice=self.id).aggregate(
            gross_flat_fees=Sum("amount"),
            comp_flat_fees=Sum(
                Case(
                    When(comp=True, then=F("amount")),
                    default=Value(0),
                    output_field=DecimalField(max_digits=10, decimal_places=2),
                )
            ),
        )
        gross_flat_fees = flat_fee_result["gross_flat_fees"] or 0
        comp_flat_fees = flat_fee_result["comp_flat_fees"] or 0
        net_flat_fees = gross_flat_fees - comp_flat_fees

        pre_discount_total = net_fees + net_expenses + net_flat_fees
        final_total = pre_discount_total - self.discount

        return {
            "gross_fees": gross_fees,
            "comp_fees": comp_fees,
            "net_fees": net_fees,
            "gross_expenses": gross_expenses,
            "comp_expenses": comp_expenses,
            "net_expenses": net_expenses,
            "gross_flat_fees": gross_flat_fees,
            "comp_flat_fees": comp_flat_fees,
            "net_flat_fees": net_flat_fees,
            "pre_discount_total": pre_discount_total,
            "final_total": final_total,
        }


class InvoiceTransmission(AuditMixin, models.Model):
    """One record per attempt to email an invoice to the client. Provides the
    send/audit history; Invoice.date_sent mirrors the latest successful send."""

    STATUS_CHOICES = (
        ("sent", "Sent"),
        ("failed", "Failed"),
    )
    KIND_CHOICES = (
        ("invoice", "Invoice"),
        ("reminder", "Reminder"),
        # A payment request that attached this invoice's PDF — the invoice was
        # delivered, so it counts toward the send tally and the days-since
        # clock, but the history distinguishes it from a direct send.
        ("request", "Payment Request"),
    )

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="transmissions"
    )
    # What was emailed: the invoice itself, or a payment reminder about it.
    # Both count toward the list's ×N send tally, but only invoice/request
    # kinds reset the reminder email's "days since sent" clock.
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default="invoice")
    # Provenance for request/reminder rows that originate from a payment
    # request (which invoices it attached; which its reminders concern).
    # Null for direct sends and the invoice's own reminders.
    payment_request = models.ForeignKey(
        "invoicing.PaymentRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoice_transmissions",
    )
    sent_at = models.DateTimeField()
    # May hold several comma-separated addresses, so CharField rather than
    # EmailField (which validates a single address).
    to_email = models.CharField(max_length=500)
    cc_email = models.CharField(max_length=500, blank=True, default="")
    sent_by = models.ForeignKey(
        "accounts.CustomUser", on_delete=models.SET_NULL, null=True, blank=True
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    error = models.TextField(blank=True, default="")

    def __str__(self):
        return f"Invoice #{self.invoice_id} {self.status} to {self.to_email}"

    class Meta:
        db_table = "app_invoicing_invoice_transmission"
        ordering = ["-sent_at"]
        indexes = [models.Index(fields=["invoice"])]
