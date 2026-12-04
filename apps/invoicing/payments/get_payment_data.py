from decimal import Decimal

from django.db.models import DecimalField, F, Sum
from django.db.models.functions import Coalesce

from apps.invoicing.months import month_context, shown_by_month
from apps.invoicing.payments.filters import PaymentFilter
from apps.invoicing.payments.models import Payment
from apps.management.pagination import CustomPaginator
from config.helpers import sort_is_desc


def get_payment_data(request):
    filter_data = request.session.get("payments_filter", {})

    # Newest first, same-day payments in the order they were entered, until a
    # column's sort is picked (the filter's order_by replaces this)
    payments = Payment.objects.all().select_related("matter").order_by("-date", "-id")
    if filter_data:
        payments = PaymentFilter(filter_data, queryset=payments).qs

    # Applied / Unapplied is computed from PaymentApplication sums (amount vs the
    # amount applied), not a stored column, so annotate and filter on it here.
    # The default ("") shows all payments.
    selected_application = filter_data.get("applied", "")
    if selected_application in ("applied", "unapplied"):
        payments = payments.annotate(
            applied_total=Coalesce(
                Sum("applications__amount_applied"),
                Decimal("0"),
                output_field=DecimalField(),
            )
        )
        if selected_application == "applied":
            payments = payments.filter(applied_total__gte=F("amount"))
        else:
            payments = payments.filter(applied_total__lt=F("amount"))

    payments_total = sum(payment.amount for payment in payments)

    pagination = CustomPaginator(
        payments, per_page=10, request=request, session_key="payments_pagination"
    )

    # Get current order and strip leading '-' for comparison
    current_order = filter_data.get("order_by", "date") if filter_data else "date"
    current_order = current_order.lstrip("-")

    # With no sort stored the list runs newest first (the queryset's -date,
    # -id), though the Date chip's key reads plain "date".
    sort_desc = sort_is_desc(filter_data.get("order_by") or "-date")

    # A month in the dropdown lights it, not the Filter button
    shown_elsewhere = {"order_by", "applied"} | shown_by_month(filter_data, "date")
    filter_active = bool(
        filter_data
        and any(
            v
            for k, v in filter_data.items()
            if k not in shown_elsewhere and v not in (None, "")
        )
    )

    context = {
        "pagination": pagination,
        "session_key": "payments_pagination",
        "trigger_key": "paymentsChanged",
        "objects": pagination.get_object_list(),
        "payments_total": payments_total,
        "current_order": current_order,
        "sort_desc": sort_desc,
        "filter_active": filter_active,
        "selected_application": selected_application,
    }

    return context | month_context(filter_data, "date")
