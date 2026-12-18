from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.intakes.access import contact_for_intake
from apps.intakes.assess import assessment_html
from apps.intakes.client_forms.models import submissions_for_intake
from apps.intakes.filter_intakes import ORDER_FIELDS, IntakeFilter
from apps.intakes.forms import IntakeForm, NoteForm
from apps.intakes.intakes import get_table_data
from apps.intakes.models import Intake, Note, UserIntakeView
from apps.intakes.notify import notify_new_intake
from apps.management.filter_manager import filter_data_from_post
from apps.matters.models import PracticeArea
from utils.safe_markdown import render_markdown
from utils.toasts import toast_error

# The website's client questionnaire arrives as a Markdown table (see
# api_views.receive_intake), and python-markdown only renders those with the
# tables extension — without it the pipes come through as literal text.
NOTE_MARKDOWN_EXTENSIONS = ["tables"]


def render_note_markdown(notes):
    """Render each note's Markdown body for display.

    A note's text may come from outside the firm (a forwarded email, a
    website inquiry) and the template emits it with |safe, so it goes
    through render_markdown, which lets no markup in the text through."""
    for note in notes:
        note.details = render_markdown(
            note.details, extensions=NOTE_MARKDOWN_EXTENSIONS
        )
    return notes


@login_required
def intakes_index(request):
    request.session["intakes-view"] = "list"

    table_data = get_table_data(request)

    context = {
        "app": "intakes",
    } | table_data

    return render(request, "intakes/main.html", context)


@login_required
def intakes_list(request):
    request.session["intakes-view"] = "list"

    table_data = get_table_data(request)

    context = {
        "app": "intakes",
    } | table_data

    return render(request, "intakes/list-table.html", context)


@login_required
def intake_filter(request):
    def get_filter(request):
        filter_data = request.session.get("intake_filter", request.POST)

        return IntakeFilter(filter_data, queryset=Intake.objects.all())

    if request.method == "POST":
        request.session["intake_filter"] = filter_data_from_post(request.POST)

        return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})

    else:
        filter = get_filter(request)

        return render(request, "intakes/intake-filter.html", {"filter": filter})


@login_required
def quick_filter_status(request, status):
    filter_data = request.session.get("intake_filter", {})
    filter_data["status"] = status
    filter_data["filter_label"] = status
    request.session["intake_filter"] = filter_data
    return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})


@login_required
def quick_filter_closed(request):
    """Every status an intake ends on, at once. The status filter holds one
    status, so it is cleared and the label carries the choice: the list
    narrows to the closed statuses when it reads this label."""
    filter_data = request.session.get("intake_filter", {})
    filter_data["status"] = ""
    filter_data["filter_label"] = "Closed"
    request.session["intake_filter"] = filter_data
    return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})


@login_required
def quick_filter_all(request):
    filter_data = request.session.get("intake_filter", {})
    filter_data["status"] = ""
    filter_data["filter_label"] = "all"
    request.session["intake_filter"] = filter_data
    return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})


@login_required
def order_by(request, order):
    # Only a sort the filter knows. Anything else used to sit in the session,
    # sort nothing, and open the Filter dialog on a validation error.
    if order.lstrip("-") not in ORDER_FIELDS:
        return HttpResponseBadRequest("Unknown sort order.")

    filter_data = request.session.get("intake_filter", {})

    current_order = filter_data.get("order_by", "")

    # A second click on the same column reverses it, whichever direction
    # the button posts (the flag button asks for -importance first).
    if current_order.lstrip("-") == order.lstrip("-"):
        new_order = (
            current_order[1:] if current_order.startswith("-") else f"-{current_order}"
        )
    else:
        new_order = order

    filter_data["order_by"] = new_order
    request.session["intake_filter"] = filter_data

    return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})


@login_required
def detail_index(request, id):
    request.session["intakes-view"] = "detail"

    # get the intake
    intake = get_object_or_404(Intake, pk=id)

    # Track view for badge notification system (only for open intakes)
    if intake.status == "Open":
        UserIntakeView.objects.update_or_create(
            user=request.user,
            intake=intake,
            # last_viewed_at auto-updates with auto_now=True
        )

    notes = render_note_markdown(
        Note.objects.filter(intake=intake).order_by("-date", "-time")
    )

    # check whether the intake has been added to contacts
    contact = contact_for_intake(intake)

    practice_areas = PracticeArea.objects.filter(is_active=True).order_by("name")

    context = {
        "app": "intakes",
        "intake": intake,
        "notes": notes,
        "contact": contact,
        "practice_areas": practice_areas,
        "submissions": submissions_for_intake(intake),
        "assessment_html": assessment_html(intake),
    }

    return render(request, "intakes/detail-index.html", context)


@login_required
def detail(request, id):
    request.session["intakes-view"] = "detail"

    # get the intake
    intake = get_object_or_404(Intake, pk=id)

    notes = render_note_markdown(
        Note.objects.filter(intake=intake).order_by("-date", "-time")
    )

    # check whether the intake has been added to contacts
    contact = contact_for_intake(intake)

    practice_areas = PracticeArea.objects.filter(is_active=True).order_by("name")

    context = {
        "app": "intakes",
        "intake": intake,
        "notes": notes,
        "contact": contact,
        "practice_areas": practice_areas,
        "submissions": submissions_for_intake(intake),
        "assessment_html": assessment_html(intake),
    }
    return render(request, "intakes/detail.html", context)


@login_required
def add(request):
    if request.method == "POST":
        form = IntakeForm(request.POST, use_required_attribute=False)

        if form.is_valid():
            intake = form.save(commit=False)
            intake.user_id = request.user.id
            intake.save()
            notify_new_intake(intake, creator=request.user, request=request)

            return HttpResponse(status=204, headers={"HX-Trigger": "intakesChanged"})

    else:
        today = timezone.localdate().strftime("%Y-%m-%d")
        form = IntakeForm(initial={"date": today}, use_required_attribute=False)

    context = {
        "app": "intakes",
        "edit": False,
        "add": True,
        "action": "/intakes/add",
        "form": form,
    }

    return render(request, "intakes/form.html", context)


@login_required
def edit(request, id):
    intake = get_object_or_404(Intake, pk=id)

    if request.method == "POST":
        form = IntakeForm(request.POST, instance=intake, use_required_attribute=False)
        if form.is_valid():
            intake = form.save(commit=False)
            intake.save()
            return HttpResponse(
                status=204, headers={"HX-Trigger": "intakeDetailChanged"}
            )

    else:
        form = IntakeForm(instance=intake, use_required_attribute=False)

    context = {
        "app": "intakes",
        "edit": True,
        "add": False,
        "action": f"/intakes/{id}/edit",
        "intake": intake,
        "form": form,
    }

    return render(request, "intakes/form.html", context)


@login_required
@require_POST
def delete(request, id):
    intake = get_object_or_404(Intake, pk=id)
    # The notes go with it. The database only detaches them (SET_NULL), which
    # left them stored with no intake and no screen that could reach them.
    with transaction.atomic():
        Note.objects.filter(intake=intake).delete()
        intake.delete()
    return redirect("/intakes")


@login_required
def add_note(request, id):
    intake = get_object_or_404(Intake, pk=id)

    # if applicable, process any post data submitted by user
    if request.method == "POST":
        form = NoteForm(request.POST, use_required_attribute=False)
        if form.is_valid():
            note = form.save(commit=False)
            note.intake = intake
            note.user = request.user
            note.save()

            return HttpResponse(
                status=204, headers={"HX-Trigger": "intakeDetailChanged"}
            )

    # if no post data has been submitted, show the intake form
    else:
        today = timezone.localdate().strftime("%Y-%m-%d")
        now = timezone.localtime().time()
        form = NoteForm(
            initial={"date": today, "time": now}, use_required_attribute=False
        )

    context = {
        "app": "intakes",
        "edit": False,
        "add": True,
        "action": f"/intakes/{intake.id}/add-note",
        "intake": intake,
        "form": form,
    }

    return render(request, "intakes/form_note.html", context)


@login_required
def edit_note(request, id):
    note = get_object_or_404(Note, pk=id)
    # A note whose intake was deleted before the delete view removed its
    # notes has no intake (SET_NULL); there is nothing to edit it under.
    if note.intake_id is None:
        raise Http404("This note's intake has been deleted.")
    intake = note.intake

    if request.method == "POST":
        form = NoteForm(request.POST, instance=note, use_required_attribute=False)
        if form.is_valid():
            note = form.save(commit=False)
            note.save()

            return HttpResponse(
                status=204, headers={"HX-Trigger": "intakeDetailChanged"}
            )

    else:
        form = NoteForm(instance=note, use_required_attribute=False)

    context = {
        "app": "intakes",
        "edit": True,
        "add": False,
        "action": f"/intakes/{id}/edit-note",
        "intake": intake,
        "note": note,
        "form": form,
    }

    return render(request, "intakes/form_note.html", context)


@login_required
@require_POST
def delete_note(_, id):
    Note.objects.filter(pk=id).delete()

    return HttpResponse(status=204, headers={"HX-Trigger": "intakeDetailChanged"})


@login_required
@require_POST
def intake_edit_status(request, pk, status):
    intake = get_object_or_404(Intake, pk=pk)

    # The status arrives in the URL: only the statuses the form offers.
    if status not in dict(IntakeForm.Meta.STATUSES):
        return HttpResponseBadRequest("Unknown status.")

    intake.status = status
    intake.save()

    # The status is a badge, larger on the detail ("lg"): whoever posts
    # asks for theirs back. Without the flag it is the plain control.
    badge = request.GET.get("badge", "")
    context = {"intake": intake, "as_badge": badge if badge in ("1", "lg") else ""}

    return render(request, "intakes/intake-status.html", context)


@login_required
@require_POST
def intake_edit_importance(request, pk, importance):
    intake = get_object_or_404(Intake, pk=pk)
    # The number arrives in the URL: hold it to the model's own range
    # (Lowest to Highest), which save() does not check.
    try:
        Intake._meta.get_field("importance").run_validators(importance)
    except ValidationError:
        return HttpResponseBadRequest("Unknown importance.")
    intake.importance = importance
    intake.save(update_fields=["importance"])
    # Both surfaces show importance: the list and the detail sidebar
    return HttpResponse(
        status=204, headers={"HX-Trigger": "intakesChanged, intakeDetailChanged"}
    )


@login_required
@require_POST
def intake_edit_practice_area(request, pk, practice_area_id=None):
    """Save an inline Practice Area pick, or clear it (the clear route
    carries no id), and re-render the cell."""
    intake = get_object_or_404(Intake, pk=pk)
    if practice_area_id is None:
        intake.practice_area = None
    else:
        intake.practice_area = get_object_or_404(PracticeArea, pk=practice_area_id)
    intake.save()

    practice_areas = PracticeArea.objects.filter(is_active=True).order_by("name")
    context = {"intake": intake, "practice_areas": practice_areas}

    return render(request, "intakes/intake-practice-area.html", context)


@login_required
def value_edit(request, pk):
    intake = get_object_or_404(Intake, pk=pk)
    context = {"intake": intake}
    return render(request, "intakes/value-edit.html", context)


@login_required
@require_POST
def value_update(request, pk):
    intake = get_object_or_404(Intake, pk=pk)
    value = request.POST.get("value", "").strip()
    problem = None
    if not value:
        intake.value = None
    else:
        # A whole number the column can hold. Anything else leaves the value
        # as it was: the display comes back unchanged, with the reason.
        try:
            number = int(value)
            Intake._meta.get_field("value").run_validators(number)
            intake.value = number
        except (ValueError, ValidationError):
            problem = "Value must be a whole number, with no commas or cents."
    if not problem:
        intake.save()
    response = render(request, "intakes/value-display.html", {"intake": intake})
    return toast_error(response, problem) if problem else response


@login_required
def value_display(request, pk):
    intake = get_object_or_404(Intake, pk=pk)
    context = {"intake": intake}
    return render(request, "intakes/value-display.html", context)
