"""Who referred a piece of work: the Referred By dialog, opened from the
intake's table and from the matter's overview. It picks any contact (the
search lists those who are sources already first; being on a referral is
what makes a contact a source), or adds a new one by name and kind, with
the referral's date and notes. One referrer an intake
(Referral.intake is one-to-one). The referral also records the firm the
source was at (picking a source fills in its Contact.source_firm, which can
be changed; a source with no firm yet takes the one chosen).

An intake's referral follows it to the matter it becomes: the matter made
for the intake's contact takes it (link_new_matter, on the matter's first
save), and a referral recorded after the matter exists takes the matter
when the intake's contact has just the one (link_existing_matter).

Every route is under /intakes/, so PermissionMiddleware gates it on the
Intakes permission, as the Sources list and the Referral source field are;
a matter's routes also check the user may see the matter."""

import datetime
from dataclasses import dataclass

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from apps.contacts.access import matter_for_user
from apps.contacts.models import SOURCE_TYPES, Contact
from apps.intakes.models import Intake, Referral
from apps.matters.models import Matter

RESULTS = 8


# ---------------------------------------------------------------------------
# What a referral hangs from: an intake, or a matter
# ---------------------------------------------------------------------------


@dataclass
class Target:
    kind: str  # "intake" or "matter"
    obj: object
    referral: Referral | None
    default_date: datetime.date | None
    changed: str  # the event that redraws the page the dialog was opened from

    def url(self, action):
        name = {"intake": "intakes:referral", "matter": "intakes:matter-referral"}
        suffix = "" if action == "open" else f"-{action}"
        return reverse(name[self.kind] + suffix, args=[self.obj.pk])


def referral_for_intake(intake):
    return (
        Referral.objects.filter(intake=intake).select_related("source", "firm").first()
    )


def firms():
    """The sources a referral's firm is chosen from: those with no firm of
    their own."""
    return (
        Contact.objects.referral_sources()
        .filter(source_firm__isnull=True)
        .order_by("name")
    )


def referral_for_matter(matter):
    """The matter's referral (the latest, should it come to have more)."""
    return (
        Referral.objects.filter(matter=matter)
        .select_related("source", "firm")
        .order_by("-date", "-id")
        .first()
    )


def _intake_target(pk):
    intake = get_object_or_404(Intake, pk=pk)
    return Target(
        "intake",
        intake,
        referral_for_intake(intake),
        intake.date,
        "intakeDetailChanged",
    )


def _matter_target(pk, user):
    matter = matter_for_user(pk, user)
    return Target(
        "matter",
        matter,
        referral_for_matter(matter),
        matter.date_start,
        "mattersChanged",
    )


# ---------------------------------------------------------------------------
# Following an intake to its matter
# ---------------------------------------------------------------------------


@receiver(post_save, sender=Matter, dispatch_uid="referral-follows-intake")
def link_new_matter(sender, instance, created, **kwargs):
    """A new matter for a client who came through a referred intake takes
    that referral, when it has no matter yet."""
    if not created or not instance.client_id:
        return
    intake_id = (
        Contact.objects.filter(pk=instance.client_id)
        .values_list("intake_id", flat=True)
        .first()
    )
    if intake_id:
        Referral.objects.filter(intake_id=intake_id, matter__isnull=True).update(
            matter=instance
        )


def link_existing_matter(referral):
    """A referral recorded on an intake already converted: it takes the
    matter, when the intake's contacts have just the one."""
    if referral.matter_id or not referral.intake_id:
        return
    matters = list(
        Matter.objects.filter(client__intake_id=referral.intake_id).values_list(
            "pk", flat=True
        )[:2]
    )
    if len(matters) == 1:
        referral.matter_id = matters[0]
        referral.save(update_fields=["matter"])


# ---------------------------------------------------------------------------
# The dialog
# ---------------------------------------------------------------------------


def _dialog(request, target, **extra):
    referral = target.referral
    context = {
        "target": target,
        "referral": referral,
        "source_types": SOURCE_TYPES,
        "firms": firms(),
        "firm_id": referral.firm_id if referral else None,
        "save_url": target.url("save"),
        "clear_url": target.url("clear"),
        "date": (referral and referral.date)
        or target.default_date
        or datetime.date.today(),
        "notes": referral.notes if referral else "",
    } | extra
    return render(request, "intakes/referral-dialog.html", context)


def _parse_date(value):
    try:
        return datetime.date.fromisoformat(value) if value else None
    except ValueError:
        return None


def intake_target(intake):
    """An intake as what a referral hangs from, for a caller that already
    holds it (the MCP tool, apps/intakes/api.py)."""
    return Target(
        "intake",
        intake,
        referral_for_intake(intake),
        intake.date,
        "intakeDetailChanged",
    )


def record(target, source, firm, date, notes, save=None):
    """Write the target's referral: its one record, made or changed. The
    dialog and the MCP tool both end here, inside their own transaction.
    save, when given, saves the record in place of its own save() (the MCP
    tool's, which names the acting user)."""
    if firm and firm.pk == source.pk:
        firm = None
    if firm and source.source_firm_id is None and not source.firm_members.exists():
        # Set once: the source's later referrals fill it in
        source.source_firm = firm
        source.save(update_fields=["source_firm"])

    referral = target.referral
    if referral is None and target.kind == "matter":
        # A matter's client may have come through an intake not yet
        # marked referred: the referral is the intake's too
        intake_id = target.obj.client.intake_id if target.obj.client else None
        if intake_id:
            existing = Referral.objects.filter(intake_id=intake_id).first()
            if existing is None:
                referral = Referral(intake_id=intake_id)
            elif existing.matter_id is None:
                referral = existing
    if referral is None:
        referral = Referral(**{target.kind: target.obj})
    if target.kind == "matter":
        referral.matter = target.obj
    referral.source = source
    referral.firm = firm
    referral.date = date
    referral.notes = notes
    if save:
        save(referral)
    else:
        referral.save()
    if target.kind == "intake":
        link_existing_matter(referral)
    return referral


def _save(request, target):
    """Save the referral: the source picked, or a new source made from the
    name and kind given."""
    new_name = request.POST.get("new_name", "").strip()
    new_kind = request.POST.get("new_kind", "")
    source_id = request.POST.get("source_id", "")
    firm_id = request.POST.get("firm_id", "")
    firm = firms().filter(pk=firm_id).first() if firm_id.isdigit() else None
    date = _parse_date(request.POST.get("date", ""))
    notes = request.POST.get("notes", "").strip()

    def refuse(error):
        return _dialog(
            request,
            target,
            error=error,
            date=date or request.POST.get("date", ""),
            notes=notes,
            new_name=new_name,
            new_kind=new_kind,
            firm_id=firm.pk if firm else None,
        )

    with transaction.atomic():
        if new_name:
            if new_kind not in dict(SOURCE_TYPES):
                return refuse("Choose what kind of source this is.")
            source = Contact.objects.create(
                user=request.user,
                name=new_name,
                source_type=new_kind,
                source_firm=firm,
            )
        else:
            source = (
                Contact.objects.filter(pk=source_id).first()
                if source_id.isdigit()
                else None
            )
            if source is None:
                return refuse("Choose a source, or add a new one.")
        record(target, source, firm, date, notes)

    return HttpResponse(status=204, headers={"HX-Trigger": target.changed})


def _clear(target):
    """It was not referred after all: the referral goes (from the intake
    and the matter both, being the one record)."""
    if target.referral:
        target.referral.delete()
    return HttpResponse(status=204, headers={"HX-Trigger": target.changed})


@login_required
@require_GET
def referral(request, pk):
    return _dialog(request, _intake_target(pk))


@login_required
@require_POST
def referral_save(request, pk):
    return _save(request, _intake_target(pk))


@login_required
@require_POST
def referral_clear(request, pk):
    return _clear(_intake_target(pk))


@login_required
@require_GET
def matter_referral(request, pk):
    return _dialog(request, _matter_target(pk, request.user))


@login_required
@require_POST
def matter_referral_save(request, pk):
    return _save(request, _matter_target(pk, request.user))


@login_required
@require_POST
def matter_referral_clear(request, pk):
    return _clear(_matter_target(pk, request.user))


@login_required
@require_GET
def referral_search(request):
    """The contacts whose names match what is typed, those who are sources
    already first, the first few by name (the sources alone, by name,
    before anything is typed)."""
    q = request.GET.get("q", "").strip()
    sources = (
        Contact.objects.with_source_flag()
        .select_related("source_firm")
        .order_by("-is_source", "name")
    )
    if q:
        sources = sources.filter(name__icontains=q)
    else:
        sources = sources.filter(is_source=True)
    sources = list(sources[: RESULTS + 1])
    return render(
        request,
        "intakes/referral-results.html",
        {"sources": sources[:RESULTS], "more": len(sources) > RESULTS, "q": q},
    )
