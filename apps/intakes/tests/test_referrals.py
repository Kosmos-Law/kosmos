"""Referred By: an intake's referral source, picked from the contacts or
added new, with a date and notes; one referrer an intake."""

import datetime

import pytest
from django.db.models.deletion import ProtectedError
from django.urls import reverse

from apps.contacts.models import Contact
from apps.intakes.models import Referral
from apps.matters.models import Matter

pytestmark = pytest.mark.django_db


@pytest.fixture
def source(user):
    return Contact.objects.create(
        user=user, name="Ann Attorney", source_type="attorney"
    )


def _save(client, intake, **data):
    return client.post(reverse("intakes:referral-save", args=[intake.id]), data)


def test_the_intake_offers_referred_by(client, intake):
    body = client.get(reverse("intakes:detail", args=[intake.id])).content.decode()
    assert "Referred by" in body
    assert reverse("intakes:referral", args=[intake.id]) in body


def test_the_dialog_opens_on_the_intakes_date(client, intake):
    response = client.get(reverse("intakes:referral", args=[intake.id]))
    assert response.status_code == 200
    assert response.context["date"] == datetime.date(2020, 1, 1)


def test_search_finds_any_contact_sources_first(client, user, intake, source):
    plain = Contact.objects.create(user=user, name="Ann Aardvark")
    response = client.get(reverse("intakes:referral-search"), {"q": "ann"})
    assert list(response.context["sources"]) == [source, plain]
    assert [c.is_source for c in response.context["sources"]] == [True, False]


def test_before_typing_the_search_lists_the_sources_alone(client, user, intake, source):
    Contact.objects.create(user=user, name="Ann Aardvark")
    response = client.get(reverse("intakes:referral-search"))
    assert list(response.context["sources"]) == [source]


def test_picking_a_source(client, intake, source):
    response = _save(
        client, intake, source_id=source.id, date="2026-11-02", notes="At the bar lunch"
    )

    assert response.status_code == 204
    assert response["HX-Trigger"] == "intakeDetailChanged"
    referral = Referral.objects.get(intake=intake)
    assert referral.source == source
    assert referral.date == datetime.date(2026, 11, 2)
    assert referral.notes == "At the bar lunch"


def test_one_referrer_an_intake(client, user, intake, source):
    other = Contact.objects.create(user=user, name="Abe Agent", source_type="agent")
    _save(client, intake, source_id=source.id)
    _save(client, intake, source_id=other.id)

    assert Referral.objects.filter(intake=intake).count() == 1
    assert Referral.objects.get(intake=intake).source == other


def test_adding_a_new_source(client, intake):
    _save(client, intake, new_name="Rita Realtor", new_kind="agent")

    rita = Contact.objects.get(name="Rita Realtor")
    assert rita.source_type == "agent"
    assert Referral.objects.get(intake=intake).source == rita


def test_a_new_source_needs_a_kind(client, intake):
    response = _save(client, intake, new_name="Rita Realtor", new_kind="")

    assert response.status_code == 200
    assert response.context["error"]
    assert not Contact.objects.filter(name="Rita Realtor").exists()
    assert not Referral.objects.exists()


def test_picking_an_ordinary_contact_makes_it_a_source(client, user, intake):
    plain = Contact.objects.create(user=user, name="Ann Ordinary")
    assert not plain.is_referral_source
    response = _save(client, intake, source_id=plain.id)

    assert response.status_code == 204
    assert Referral.objects.get(intake=intake).source == plain
    assert plain.is_referral_source and plain.source_type == ""
    assert list(Contact.objects.referral_sources()) == [plain]

    # ...and it stops being one when its only referral goes
    client.post(reverse("intakes:referral-clear", args=[intake.id]))
    assert not plain.is_referral_source
    assert not Contact.objects.referral_sources().exists()


def test_removing_the_referral(client, intake, source):
    _save(client, intake, source_id=source.id)
    response = client.post(reverse("intakes:referral-clear", args=[intake.id]))

    assert response.status_code == 204
    assert not Referral.objects.exists()


def test_a_link_cannot_save_or_remove(client, intake):
    assert (
        client.get(reverse("intakes:referral-save", args=[intake.id])).status_code
        == 405
    )
    assert (
        client.get(reverse("intakes:referral-clear", args=[intake.id])).status_code
        == 405
    )


def test_a_source_with_referrals_is_kept(client, intake, source):
    _save(client, intake, source_id=source.id)

    assert "has made referrals" in source.deletion_blockers()
    with pytest.raises(ProtectedError):
        source.delete()


def test_without_intakes_there_is_no_dialog(client, user, intake):
    type(user).objects.filter(pk=user.pk).update(perm_intakes=False)
    response = client.get(reverse("intakes:referral", args=[intake.id]))
    assert response.status_code in (302, 403, 404)


# -----------------------------------------------------
# the referral follows the intake to its matter
# -----------------------------------------------------


@pytest.fixture
def client_of_intake(user, intake):
    return Contact.objects.create(user=user, name=intake.name, intake=intake)


def _matter(client_contact, practice_area, name="Gandhi v. Porbandar"):
    return Matter.objects.create(
        name=name, status="Open", client=client_contact, practice_area=practice_area
    )


def test_a_new_matter_takes_its_intakes_referral(
    client, intake, source, client_of_intake, practice_area
):
    _save(client, intake, source_id=source.id)

    matter = _matter(client_of_intake, practice_area)

    assert Referral.objects.get(intake=intake).matter == matter


def test_a_second_matter_does_not_take_it(
    client, intake, source, client_of_intake, practice_area
):
    _save(client, intake, source_id=source.id)
    first = _matter(client_of_intake, practice_area)
    _matter(client_of_intake, practice_area, name="Gandhi II")

    assert Referral.objects.get(intake=intake).matter == first


def test_a_referral_recorded_after_conversion_takes_the_one_matter(
    client, intake, source, client_of_intake, practice_area
):
    matter = _matter(client_of_intake, practice_area)

    _save(client, intake, source_id=source.id)

    assert Referral.objects.get(intake=intake).matter == matter


def test_the_overview_shows_referred_by(
    client, intake, source, client_of_intake, practice_area
):
    _save(client, intake, source_id=source.id)
    matter = _matter(client_of_intake, practice_area)

    response = client.get(reverse("matters:overview-index", args=[matter.id]))

    assert response.context["referral"].source == source
    assert reverse("intakes:matter-referral", args=[matter.id]) in (
        response.content.decode()
    )


def test_the_overview_keeps_it_from_users_without_intakes(
    client, user, client_of_intake, practice_area
):
    matter = _matter(client_of_intake, practice_area)
    type(user).objects.filter(pk=user.pk).update(perm_intakes=False)

    response = client.get(reverse("matters:overview-index", args=[matter.id]))

    assert "show_referral" not in response.context


def test_saving_on_the_matter_is_the_intakes_referral_too(
    client, intake, source, client_of_intake, practice_area
):
    matter = _matter(client_of_intake, practice_area)

    response = client.post(
        reverse("intakes:matter-referral-save", args=[matter.id]),
        {"source_id": source.id},
    )

    assert response["HX-Trigger"] == "mattersChanged"
    referral = Referral.objects.get()
    assert referral.matter == matter
    assert referral.intake == intake


def test_a_matter_without_an_intake_can_be_referred(
    client, user, source, practice_area
):
    walk_in = Contact.objects.create(user=user, name="Walk In")
    matter = _matter(walk_in, practice_area)

    client.post(
        reverse("intakes:matter-referral-save", args=[matter.id]),
        {"source_id": source.id},
    )

    referral = Referral.objects.get()
    assert referral.matter == matter
    assert referral.intake is None


def test_removing_on_the_matter(
    client, intake, source, client_of_intake, practice_area
):
    _save(client, intake, source_id=source.id)
    matter = _matter(client_of_intake, practice_area)

    client.post(reverse("intakes:matter-referral-clear", args=[matter.id]))

    assert not Referral.objects.exists()


# -----------------------------------------------------
# the source's Referrals tab
# -----------------------------------------------------


def test_a_sources_referrals_tab(
    client, intake, source, client_of_intake, practice_area
):
    _save(client, intake, source_id=source.id, notes="Met at the bar lunch")
    matter = _matter(client_of_intake, practice_area)

    response = client.get(reverse("contacts:detail-referrals", args=[source.id]))

    assert response.status_code == 200
    assert response.context["show_referrals"]
    [referral] = response.context["referrals"]
    assert referral.shown_matter == matter
    assert referral.status == "Open"
    assert response.context["referral_matters"] == 1
    body = response.content.decode()
    assert "Met at the bar lunch" in body
    assert reverse("matters:overview-index", args=[matter.id]) in body


def test_a_referral_with_no_matter_links_to_the_intakes_page(client, intake, source):
    """The intake's page, not the part of it that loads inside the page
    (intakes/<id>/detail/), which opened bare."""
    _save(client, intake, source_id=source.id)

    response = client.get(reverse("contacts:detail-referrals", args=[source.id]))

    body = response.content.decode()
    assert f'href="{reverse("intakes:detail-index", args=[intake.id])}"' in body
    assert reverse("intakes:detail", args=[intake.id]) not in body


def test_an_ordinary_contact_has_no_referrals_tab(client, user):
    plain = Contact.objects.create(user=user, name="Ann Ordinary")

    response = client.get(reverse("contacts:detail-referrals", args=[plain.id]))

    assert response.status_code == 302
    page = client.get(reverse("contacts:detail-details", args=[plain.id]))
    assert not page.context["show_referrals"]


def test_without_intakes_there_is_no_referrals_tab(client, user, source):
    type(user).objects.filter(pk=user.pk).update(perm_intakes=False)

    response = client.get(reverse("contacts:detail-referrals", args=[source.id]))

    assert response.status_code == 302


# -----------------------------------------------------
# firms
# -----------------------------------------------------


@pytest.fixture
def firm(user):
    return Contact.objects.create(
        user=user, name="Campbell & Brannon", source_type="attorney"
    )


def test_a_referral_records_the_firm_chosen(client, intake, source, firm):
    _save(client, intake, source_id=source.id, firm_id=firm.id)

    referral = Referral.objects.get(intake=intake)
    assert referral.firm == firm
    # A source with no firm yet takes it, for its later referrals
    source.refresh_from_db()
    assert source.source_firm == firm


def test_the_firm_stays_with_the_referral_when_the_source_moves(
    client, intake, source, firm, user
):
    source.source_firm = firm
    source.save()
    _save(client, intake, source_id=source.id, firm_id=firm.id)
    elsewhere = Contact.objects.create(
        user=user, name="Other Firm", source_type="attorney"
    )

    source.source_firm = elsewhere
    source.save()

    assert Referral.objects.get(intake=intake).firm == firm


def test_the_search_shows_a_sources_firm(client, source, firm):
    source.source_firm = firm
    source.save()

    body = client.get(reverse("intakes:referral-search"), {"q": "Ann"}).content
    assert b"Campbell &amp; Brannon" in body


def test_a_firms_tab_lists_its_peoples_referrals(client, intake, source, firm):
    _save(client, intake, source_id=source.id, firm_id=firm.id)

    response = client.get(reverse("contacts:detail-referrals", args=[firm.id]))

    assert response.status_code == 200
    assert [r.source for r in response.context["referrals"]] == [source]
    assert response.context["referral_people"]


def test_a_firm_with_referrals_cannot_be_deleted(client, intake, source, firm):
    _save(client, intake, source_id=source.id, firm_id=firm.id)
    firm.refresh_from_db()

    assert "has made referrals" in firm.deletion_blockers()


def test_the_contact_form_sets_a_sources_firm(user, source, firm):
    from apps.contacts.forms import ContactForm

    form = ContactForm(
        {"name": source.name, "source_type": "attorney", "source_firm": firm.id},
        instance=source,
        user=user,
    )
    assert form.is_valid(), form.errors
    assert form.save().source_firm == firm
    # Not a source: no firm
    form = ContactForm(
        {"name": source.name, "source_type": "", "source_firm": firm.id},
        instance=source,
        user=user,
    )
    assert form.is_valid(), form.errors
    assert form.save().source_firm is None
    # A firm is not offered its own members' firm, nor itself
    form = ContactForm(instance=firm, user=user)
    assert firm not in form.fields["source_firm"].queryset
