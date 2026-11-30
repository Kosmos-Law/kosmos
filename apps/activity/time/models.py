from django.db import models
from simple_history.models import HistoricalRecords

from apps.accounts.models import CustomUser
from apps.activity.models import ActivityCategory
from apps.invoicing.invoices.models import Invoice
from apps.matters.models import Matter
from utils.models import AuditMixin


class TimeEntry(AuditMixin, models.Model):
    date = models.DateField(null=True)
    matter = models.ForeignKey(Matter, on_delete=models.CASCADE, null=True)
    user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True)
    actions = models.TextField(null=True)
    hours = models.DecimalField(max_digits=3, decimal_places=1, default=0)
    rate = models.IntegerField(null=True)
    comp = models.BooleanField(default=False)
    entered = models.BooleanField(default=False)
    # Set on an entry a person has not yet looked at: one the AI logged
    # over the MCP server. Cleared by the Approve bulk action, which the
    # entry's own user or an admin may run.
    needs_approval = models.BooleanField(default=False)
    invoice = models.ForeignKey(
        Invoice, on_delete=models.SET_NULL, null=True, blank=True
    )
    # One coding bucket per entry (accounting-style); null = uncategorized.
    category = models.ForeignKey(
        ActivityCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="time_entries",
    )
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.actions}"

    class Meta:
        db_table = "app_activity"
        indexes = [
            models.Index(fields=["date"]),
            models.Index(fields=["matter"]),
        ]

    @property
    def fee(self):
        return self.hours * self.rate

    @property
    def locked(self):
        """On an invoice that has left DRAFT — no longer eligible for
        editing (matter/comp/amount changes). Labels stay applicable."""
        return self.invoice_id is not None and self.invoice.status != "DRAFT"

    @property
    def discounted_fee(self):
        if self.comp:
            return self.hours * self.rate
        else:
            return 0


class AbbreviationCode(AuditMixin, models.Model):
    code = models.CharField(max_length=50, unique=True)
    expansion = models.TextField()
    is_active = models.BooleanField(default=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.code} → {self.expansion}"

    class Meta:
        db_table = "abbreviation_codes"
        ordering = ["code"]


class HoursAlert(AuditMixin, models.Model):
    """An administrator's watch on one employee's recorded hours: a minimum
    per day, per week and per month, each optional. When the employee's
    time for a finished period comes in under its minimum, the
    administrator who set the alert, and no one else, gets an email
    (apps/activity/time/alerts.py). Two administrators watching the same
    employee each keep their own alert. All recorded time counts: comp
    entries and time on non-billable matters included."""

    employee = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="hours_alerts"
    )
    recipient = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="hours_alerts_set"
    )
    min_daily = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True
    )
    min_weekly = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True
    )
    min_monthly = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "recipient"], name="one_hours_alert_per_pair"
            )
        ]

    def __str__(self):
        return f"{self.employee} hours alert for {self.recipient}"
