from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .aggregation import RANGES, build_referrals_context


@login_required
def referrals_index(request):
    return render(
        request, "reports/referrals/main.html", build_referrals_context(request)
    )


@login_required
def referrals_list(request):
    return render(
        request, "reports/referrals/list.html", build_referrals_context(request)
    )


@login_required
@require_POST
def referrals_range(request, key):
    """Choose the range of referral dates the report counts."""
    if key in RANGES:
        request.session["referrals_range"] = key
    return HttpResponse(status=204, headers={"HX-Trigger": "referralsChanged"})
