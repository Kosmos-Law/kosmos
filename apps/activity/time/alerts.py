"""Low-hours alerts: each morning, the employees whose recorded time for a
period just finished came in under a minimum an administrator set for
them (HoursAlert, Settings > Users). Each administrator gets one email
listing the shortfalls on their own alerts.

Which periods finish on a given morning:

- a day: on a court day, the court day before it. Run only on court
  days, every court day is checked exactly once, the Friday on Monday
  (or on Tuesday after a Monday holiday), and weekends and holidays are
  never checked.
- a week: on Monday, Monday to Sunday of the week before.
- a month: on the 1st, the month before.

The morning run gives a day's time until the next morning to be entered.
"""

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.core.mail import send_mail
from django.db.models import Sum
from django.template.loader import render_to_string
from django.utils import timezone

from apps.activity.time.models import HoursAlert, TimeEntry
from apps.calendar.holidays import is_court_day

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Period:
    kind: str  # "daily", "weekly" or "monthly": names the minimum field
    first: date
    last: date

    @property
    def label(self):
        if self.kind == "daily":
            return self.first.strftime("%A, %B %-d")
        if self.kind == "weekly":
            return f"the week of {self.first.strftime('%B %-d')}"
        return self.first.strftime("%B %Y")

    @property
    def unit(self):
        return {"daily": "day", "weekly": "week", "monthly": "month"}[self.kind]


@dataclass(frozen=True)
class Shortfall:
    employee: object
    period: Period
    hours: Decimal
    minimum: Decimal


def periods_ending(today):
    """The periods that finished in time to be checked this morning."""
    periods = []
    if is_court_day(today):
        day = today - timedelta(days=1)
        while not is_court_day(day):
            day -= timedelta(days=1)
        periods.append(Period("daily", day, day))
    if today.weekday() == 0:
        periods.append(
            Period("weekly", today - timedelta(days=7), today - timedelta(days=1))
        )
    if today.day == 1:
        last = today - timedelta(days=1)
        periods.append(Period("monthly", last.replace(day=1), last))
    return periods


def hours_recorded(employee, period):
    """Every hour the employee recorded in the period, comp and
    non-billable included."""
    total = TimeEntry.objects.filter(
        user=employee, date__gte=period.first, date__lte=period.last
    ).aggregate(total=Sum("hours"))["total"]
    return total or Decimal("0")


def shortfalls_by_recipient(today):
    """{recipient: [Shortfall, ...]} for the periods finished this morning.
    Only an active administrator with an address gets one, and only for
    active employees."""
    periods = periods_ending(today)
    if not periods:
        return {}

    alerts = (
        HoursAlert.objects.filter(
            employee__is_active=True,
            recipient__is_active=True,
            recipient__role="ADMIN",
        )
        .exclude(recipient__email="")
        .select_related("employee", "recipient")
        .order_by("recipient_id", "employee__username")
    )

    found = {}
    for alert in alerts:
        for period in periods:
            minimum = getattr(alert, f"min_{period.kind}")
            if minimum is None:
                continue
            hours = hours_recorded(alert.employee, period)
            if hours < minimum:
                found.setdefault(alert.recipient, []).append(
                    Shortfall(alert.employee, period, hours, minimum)
                )
    return found


def send_hours_alerts(today=None):
    """Entry point called by the Django-Q2 schedule."""
    today = today or timezone.localdate()
    for recipient, shortfalls in shortfalls_by_recipient(today).items():
        # One address that bounces must not cost the other administrators
        # their alert.
        try:
            send_alert(recipient, shortfalls)
        except Exception:
            logger.exception("Hours alert failed for user %s", recipient.pk)


def send_alert(recipient, shortfalls):
    context = {"recipient": recipient, "shortfalls": shortfalls}
    names = sorted({s.employee.full_name for s in shortfalls})
    subject = (
        f"Low hours: {names[0]}"
        if len(names) == 1
        else f"Low hours: {len(names)} employees"
    )
    send_mail(
        subject=subject,
        message=render_to_string("emails/hours_alert.txt", context),
        from_email=None,
        recipient_list=[recipient.email],
        html_message=render_to_string("emails/hours_alert.html", context),
    )
