from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render

from apps.accounts.access import matter_access_required
from apps.accounts.models import CustomUser
from apps.matters.models import Matter
from apps.matters.rates.forms import RateForm
from apps.matters.rates.models import Rate


@login_required
@matter_access_required
def rate_index(request, id):
    matter = get_object_or_404(Matter, pk=id)

    rates = Rate.objects.filter(matter=matter).order_by("user__username")

    context = {
        "app": "matters",
        "subapp": "rates",
        "matter": matter,
        "tab_template": "matters/rates/list.html",
        "rates": rates,
    }

    return render(request, "matters/includes/tab-page.html", context)


@login_required
@matter_access_required
def rate_list(request, id):
    matter = get_object_or_404(Matter, pk=id)

    rates = Rate.objects.filter(matter=matter).order_by("user__username")

    context = {
        "app": "matters",
        "subapp": "rates",
        "matter": matter,
        "rates": rates,
    }

    return render(request, "matters/rates/list.html", context)


@login_required
@matter_access_required
def add(request, id):
    matter = get_object_or_404(Matter, pk=id)

    # if applicable, process any post data submitted by user
    if request.method == "POST":
        form = RateForm(request.POST, matter=matter, use_required_attribute=False)
        if form.is_valid():
            rate = form.save(commit=False)
            rate.matter = matter
            rate.save()

            return HttpResponse(status=204, headers={"HX-Trigger": "matterRateChanged"})

    # if no post data has been submitted, show the proceeding form
    else:
        form = RateForm(
            initial={"user": request.user}, matter=matter, use_required_attribute=False
        )

    # Offer only the users who have no rate on this matter yet.
    form.fields["user"].queryset = CustomUser.objects.exclude(
        rate__matter=matter
    ).order_by("username")

    context = {
        "app": "matters",
        "subapp": "rates",
        "matter": matter,
        "edit": False,
        "add": True,
        "action": f"/matters/{id}/rates/add",
        "form": form,
    }

    return render(request, "matters/rates/form.html", context)


@login_required
@matter_access_required
def edit(request, id, rate_id):
    matter = get_object_or_404(Matter, pk=id)

    # The rate must be this matter's: the access check above was made
    # against the matter in the URL.
    rate = get_object_or_404(Rate, pk=rate_id, matter_id=matter.id)

    # if applicable, process any post data submitted by user
    if request.method == "POST":
        form = RateForm(
            request.POST, instance=rate, matter=matter, use_required_attribute=False
        )
        if form.is_valid():
            rate = form.save(commit=False)
            rate.save()

            return HttpResponse(status=204, headers={"HX-Trigger": "matterRateChanged"})

    # if no post data has been submitted, show the proceeding form
    else:
        form = RateForm(instance=rate, matter=matter, use_required_attribute=False)

    context = {
        "app": "matters",
        "subapp": "rates",
        "matter": matter,
        "rate": rate,
        "edit": True,
        "add": False,
        "action": f"/matters/{id}/rates/{rate_id}/edit",
        "form": form,
    }

    return render(request, "matters/rates/form.html", context)


@login_required
@matter_access_required
def delete(request, matter_id, rate_id):
    rate = get_object_or_404(Rate, pk=rate_id, matter_id=matter_id)
    rate.delete()

    return HttpResponse(status=204, headers={"HX-Trigger": "matterRateChanged"})
