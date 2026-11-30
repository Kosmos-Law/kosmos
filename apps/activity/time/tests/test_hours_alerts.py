"""Low-hours alerts: an administrator's minimums on an employee's recorded
time, checked each morning for the day, week and month just finished,
emailed to that administrator alone."""

from datetime import date
from decimal import Decimal

import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.activity.time.alerts import periods_ending, send_hours_alerts
from apps.activity.time.models import HoursAlert, TimeEntry

pytestmark = pytest.mark.django_db

# Tuesday 2026-12-01: a court day, the 1st, the morning after Monday.
TUESDAY_THE_1ST = date(2026, 12, 1)
MONDAY = date(2026, 11, 30)


@pytest.fixture
def admin():
    return CustomUser.objects.create(
        username="boss", email="boss@example.com", role="ADMIN"
    )


@pytest.fixture
def other_admin():
    return CustomUser.objects.create(
        username="partner", email="partner@example.com", role="ADMIN"
    )


@pytest.fixture
def employee():
    return CustomUser.objects.create(
        username="ann", email="ann@example.com", first_name="ann", last_name="lee"
    )


def _log(employee, day, hours):
    TimeEntry.objects.create(user=employee, date=day, hours=Decimal(hours), rate=100)


def _client(user):
    c = Client()
    c.force_login(user)
    c.get("/dash/")
    return c


# Which periods a morning checks


def test_a_tuesday_checks_monday():
    kinds = {p.kind: (p.first, p.last) for p in periods_ending(date(2026, 11, 24))}
    assert kinds == {"daily": (date(2026, 11, 23), date(2026, 11, 23))}


def test_a_monday_checks_friday_and_the_week_before():
    kinds = {p.kind: (p.first, p.last) for p in periods_ending(MONDAY)}
    assert kinds == {
        "daily": (date(2026, 11, 27), date(2026, 11, 27)),
        "weekly": (date(2026, 11, 23), date(2026, 11, 29)),
    }


def test_the_1st_checks_the_month_before():
    kinds = {p.kind: (p.first, p.last) for p in periods_ending(TUESDAY_THE_1ST)}
    assert kinds["monthly"] == (date(2026, 11, 1), date(2026, 11, 30))


def test_weekends_and_holidays_check_no_day():
    assert periods_ending(date(2026, 11, 28)) == []  # a Saturday
    # Thanksgiving: no check that morning; the Friday after checks Wednesday.
    assert periods_ending(date(2026, 11, 26)) == []
    (friday,) = periods_ending(date(2026, 11, 27))
    assert friday.first == date(2026, 11, 25)


# Sending


def test_under_the_daily_minimum_emails_the_admin_who_set_it(
    admin, other_admin, employee
):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=6)
    _log(employee, MONDAY, "4.5")

    send_hours_alerts(TUESDAY_THE_1ST)

    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.to == ["boss@example.com"]
    assert message.subject == "Low hours: Ann Lee"
    assert "4.5 hours (minimum 6.0 per day)" in message.body


def test_meeting_every_minimum_sends_nothing(admin, employee):
    HoursAlert.objects.create(
        employee=employee, recipient=admin, min_daily=4, min_monthly=4
    )
    _log(employee, MONDAY, "4")

    send_hours_alerts(TUESDAY_THE_1ST)

    assert mail.outbox == []


def test_all_recorded_time_counts_comp_included(admin, employee):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=4)
    _log(employee, MONDAY, "2")
    TimeEntry.objects.create(
        user=employee, date=MONDAY, hours=Decimal("2"), rate=100, comp=True
    )

    send_hours_alerts(TUESDAY_THE_1ST)

    assert mail.outbox == []


def test_one_email_lists_every_shortfall(admin, employee):
    second = CustomUser.objects.create(username="bo", email="bo@example.com")
    HoursAlert.objects.create(
        employee=employee, recipient=admin, min_daily=6, min_monthly=100
    )
    HoursAlert.objects.create(employee=second, recipient=admin, min_daily=6)

    send_hours_alerts(TUESDAY_THE_1ST)

    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    assert mail.outbox[0].subject == "Low hours: 2 employees"
    assert "Ann Lee, Monday, November 30: 0 hours" in body
    assert "Ann Lee, November 2026: 0 hours (minimum 100.0 per month)" in body
    assert "Bo, Monday, November 30" in body


def test_no_alert_when_the_recipient_is_no_longer_an_admin(admin, employee):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=6)
    admin.role = "USER"
    admin.save()

    send_hours_alerts(TUESDAY_THE_1ST)

    assert mail.outbox == []


def test_no_alert_for_an_inactive_employee(admin, employee):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=6)
    employee.is_active = False
    employee.save()

    send_hours_alerts(TUESDAY_THE_1ST)

    assert mail.outbox == []


# Settings > Users


def test_an_admin_sets_their_own_alert(admin, other_admin, employee):
    url = reverse("settings:hours-alert", args=[employee.id])
    response = _client(admin).post(
        url, {"min_daily": "6", "min_weekly": "", "min_monthly": "120"}
    )

    assert response.status_code == 204
    alert = HoursAlert.objects.get(employee=employee)
    assert alert.recipient == admin
    assert (alert.min_daily, alert.min_weekly, alert.min_monthly) == (
        Decimal("6"),
        None,
        Decimal("120"),
    )

    # Another admin's form starts empty and saves a separate alert.
    assert 'value="6' not in _client(other_admin).get(url).content.decode()


def test_clearing_every_minimum_removes_the_alert(admin, employee):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=6)
    _client(admin).post(
        reverse("settings:hours-alert", args=[employee.id]),
        {"min_daily": "", "min_weekly": "", "min_monthly": ""},
    )

    assert not HoursAlert.objects.exists()


def test_a_non_admin_cannot_reach_it(employee):
    response = _client(employee).get(
        reverse("settings:hours-alert", args=[employee.id])
    )

    assert response.status_code in (302, 403)
    assert not HoursAlert.objects.exists()


def test_the_users_table_marks_the_employees_you_watch(admin, employee):
    HoursAlert.objects.create(employee=employee, recipient=admin, min_daily=6)
    html = _client(admin).get(reverse("settings:users-index")).content.decode()

    assert "hours-alert-mark" in html
    assert reverse("settings:hours-alert", args=[employee.id]) in html
