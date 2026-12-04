from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render

from apps.contacts.access import matters_for_user, show_referrals_tab
from apps.contacts.contacts import get_list_data


@login_required
def index(request, contact_id):
    """Contact detail - Referrals tab: what this source has sent the firm,
    every referral (an intake, and the matter it became, if it did), the
    latest first. A firm's takes in its people's referrals made while they
    were there (Referral.firm), with a column for who referred."""
    request.session["selected_contact_id"] = contact_id
    context = get_list_data(request)
    contact = context["selected_contact"]
    if not show_referrals_tab(request.user, contact):
        return redirect("contacts:detail-details", contact_id=contact_id)

    # A matter the user may not see (one limited to assigned matters) is
    # left out, as on All Matters: the row keeps its intake
    from apps.intakes.models import Referral

    mine = Q(source=contact) | Q(firm=contact)
    visible = set(
        matters_for_user(request.user)
        .filter(Q(referrals__source=contact) | Q(referrals__firm=contact))
        .values_list("pk", flat=True)
    )
    referrals = list(
        Referral.objects.filter(mine)
        .select_related("intake", "matter", "source", "firm")
        .order_by("-date", "-id")
    )
    for referral in referrals:
        referral.shown_matter = (
            referral.matter if referral.matter_id in visible else None
        )
        referral.status = (
            referral.matter.status
            if referral.matter
            else (referral.intake.status if referral.intake else "")
        )

    context["contact_subapp"] = "referrals"
    context["referrals"] = referrals
    context["referral_people"] = any(r.source_id != contact.pk for r in referrals)
    context["referral_matters"] = sum(1 for r in referrals if r.matter_id)
    context["referral_last"] = max((r.date for r in referrals if r.date), default=None)
    return render(request, "contacts/main.html", context)
