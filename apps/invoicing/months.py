"""The month dropdown on the invoicing lists: a month is held in the
session as the list's date range (its first and last days), the same range
the list's Filter dialog edits, so the two cannot disagree."""

import calendar
from datetime import date

# This month and the two before it: the months a firm still works in
RECENT = 3


def recent_months(today=None, count=RECENT):
    """This month and the ones before it, newest first, as (value, label):
    ("2026-12", "This month"), ("2026-11", "Last month"), then the month's
    name ("2026-10", "October")."""
    today = today or date.today()
    year, month = today.year, today.month
    months = []
    for i in range(count):
        if i == 0:
            label = "This month"
        elif i == 1:
            label = "Last month"
        else:
            label = calendar.month_name[month]
        months.append((f"{year}-{month:02d}", label))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return months


def month_range(value):
    """The first and last days of a month given as "YYYY-MM", or None."""
    try:
        year, month = (int(part) for part in value.split("-"))
        first = date(year, month, 1)
    except (TypeError, ValueError):
        return None
    last = date(year, month, calendar.monthrange(year, month)[1])
    return first, last


def selected_month(after, before):
    """What the dropdown shows for a range: the month it spans exactly
    ("2026-11"), "custom" for any other range, or "" for none."""
    if not after and not before:
        return ""
    span = month_range((after or "")[:7])
    if span and (str(span[0]), str(span[1])) == (after, before):
        return after[:7]
    return "custom"


def month_label(value, months=None):
    """The button's words for a month: its label in the menu (months, from
    recent_months) if it is there, else "November 2025"."""
    for option, label in months or ():
        if option == value:
            return label
    span = month_range(value)
    if not span:
        return ""
    return f"{calendar.month_name[span[0].month]} {span[0].year}"


def month_keys(field):
    """The session filter's keys for a date range field (the Filter dialog's
    RangeWidget): "date" -> ("date_min", "date_max")."""
    return f"{field}_min", f"{field}_max"


def month_context(filter_data, field):
    """The dropdown's context for a list whose filter holds `field`'s range."""
    low, high = month_keys(field)
    month = selected_month(filter_data.get(low, ""), filter_data.get(high, ""))
    months = recent_months()
    return {
        "months": months,
        "selected_month": month,
        "selected_month_label": month_label(month, months),
        # A month older than the menu's (set in the Filter dialog)
        "selected_month_listed": any(value == month for value, _ in months),
    }


def shown_by_month(filter_data, field):
    """The range's keys when the dropdown shows them as a month, so the
    Filter button does not light for them too; else nothing."""
    low, high = month_keys(field)
    month = selected_month(filter_data.get(low, ""), filter_data.get(high, ""))
    return {low, high} if month and month != "custom" else set()


def month_filter_view(session_key, field, trigger, pagination_key, default=None):
    """A view setting a list's month ("YYYY-MM") or clearing it ("all"),
    back on the first page. default is what an unfiltered list stands on,
    kept when the month is the first thing set."""
    from django.contrib.auth.decorators import login_required
    from django.http import HttpResponse
    from django.views.decorators.http import require_POST

    @login_required
    @require_POST
    def view(request, month):
        filter_data = request.session.get(session_key) or dict(default or {})
        low, high = month_keys(field)
        span = month_range(month)
        if span:
            filter_data[low], filter_data[high] = str(span[0]), str(span[1])
        else:
            filter_data.pop(low, None)
            filter_data.pop(high, None)
        request.session[session_key] = filter_data
        request.session[pagination_key] = 1
        return HttpResponse(status=204, headers={"HX-Trigger": trigger})

    return view
