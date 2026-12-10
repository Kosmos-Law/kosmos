"""Referral sources: contacts on a referral or given a source kind, kept
and listed for the users who see intakes."""

import pytest
from django.urls import reverse

from apps.contacts.forms import ContactForm
from apps.contacts.models import Contact

pytestmark = pytest.mark.django_db


@pytest.fixture
def intake_user(user):
    type(user).objects.filter(pk=user.pk).update(perm_intakes=True)
    user.refresh_from_db()
    return user


@pytest.fixture
def no_intakes(user):
    type(user).objects.filter(pk=user.pk).update(perm_intakes=False)
    user.refresh_from_db()
    return user


def _set(client, **values):
    session = client.session
    for key, value in values.items():
        session[key] = value
    session.save()


def _source(name, kind="attorney", **extra):
    return Contact.objects.create(name=name, source_type=kind, **extra)


# -----------------------------------------------------
# the field
# -----------------------------------------------------


def test_the_form_offers_the_field_to_intake_users(intake_user):
    form = ContactForm(user=intake_user)
    assert "source_type" in form.fields
    assert form.fields["source_type"].choices[0] == ("", "No")


def test_the_form_leaves_it_out_for_everyone_else(no_intakes):
    assert "source_type" not in ContactForm(user=no_intakes).fields
    assert "source_type" not in ContactForm().fields


def test_an_intake_user_marks_a_source(client, intake_user, contact, contact_data):
    data = {**contact_data, "source_type": "agent"}
    response = client.post(f"/contacts/{contact.id}/edit", data)

    assert response.status_code in (204, 302)
    contact.refresh_from_db()
    assert contact.source_type == "agent"
    assert contact.is_referral_source


def test_an_edit_without_the_field_keeps_the_mark(
    client, no_intakes, contact, contact_data
):
    Contact.objects.filter(pk=contact.pk).update(source_type="attorney")
    # Posted with a type, as if forged: a user without intakes has no field
    data = {**contact_data, "source_type": "", "notes": "Changed"}

    client.post(f"/contacts/{contact.id}/edit", data)

    contact.refresh_from_db()
    assert contact.notes == "Changed"
    assert contact.source_type == "attorney"


# -----------------------------------------------------
# the Sources list
# -----------------------------------------------------


def test_sources_lists_only_sources(client, intake_user, contact):
    source = _source("Jane Referrer")
    _set(client, contacts_client_status="Sources")

    page = client.get(reverse("contacts:index"))

    assert list(page.context["contacts"]) == [source]
    assert contact not in page.context["contacts"]
    assert page.context["sidebar_tab"] == "sources"
    body = page.content.decode()
    assert reverse("folders:client", args=["Sources"]) in body
    assert reverse("folders:client", args=["Sources-attorney"]) in body


def test_sources_is_not_offered_without_intakes(client, no_intakes):
    _source("Jane Referrer")
    _set(client, contacts_client_status="Sources")

    page = client.get(reverse("contacts:index"))

    assert client.session["contacts_client_status"] is None
    assert reverse("folders:client", args=["Sources"]) not in page.content.decode()
    # The page falls back to Unsorted, where a source with no folder is
    # an ordinary contact
    assert page.context["client_status"] is None


def test_opening_a_source_stays_on_sources(client, intake_user, folder):
    source = _source("Jane Referrer", folder=folder)
    _set(client, contacts_client_status="Sources")

    client.get(reverse("contacts:select", args=[source.id]))

    assert client.session["contacts_client_status"] == "Sources"
    assert client.session["contacts_selected_folder_id"] is None


def test_opening_another_contact_leaves_sources(client, intake_user, contact):
    _set(client, contacts_client_status="Sources")

    client.get(reverse("contacts:select", args=[contact.id]))

    assert client.session["contacts_client_status"] is None
    assert client.session["contacts_selected_folder_id"] == contact.folder_id


def test_a_source_added_from_sources_stays_there(client, intake_user):
    _set(client, contacts_client_status="Sources")

    client.post(
        "/contacts/add",
        {"name": "New Referrer", "source_type": "professional"},
        HTTP_HX_REQUEST="true",
    )

    assert Contact.objects.get(name="New Referrer").source_type == "professional"
    assert client.session["contacts_client_status"] == "Sources"


def test_the_header_names_the_source(client, intake_user):
    source = _source("Jane Referrer", kind="client")
    body = client.get(
        reverse("contacts:detail-details", args=[source.id])
    ).content.decode()
    assert 'title="Referral source · Former client"' in body
    assert "icon-handshake" in body


# -----------------------------------------------------
# the sidebar's tabs and the Sources kinds
# -----------------------------------------------------


def test_the_sidebar_opens_on_folders(client, intake_user):
    _set(client, contacts_client_status=None, contacts_selected_folder_id=None)
    page = client.get(reverse("contacts:index"))
    assert page.context["sidebar_tab"] == "folders"


def test_the_sidebar_opens_on_the_tab_of_the_list(client, intake_user):
    _set(client, contacts_client_status="Current")
    assert client.get(reverse("contacts:index")).context["sidebar_tab"] == "clients"


def test_a_kind_lists_only_its_sources(client, intake_user):
    attorney = _source("Ann Attorney", kind="attorney")
    _source("Abe Agent", kind="agent")
    _set(client, contacts_client_status="Sources-attorney")

    page = client.get(reverse("contacts:index"))

    assert list(page.context["contacts"]) == [attorney]
    kinds = {value: count for value, _, count in page.context["source_kinds"]}
    assert kinds["Sources-attorney"] == 1
    assert kinds["Sources-agent"] == 1
    assert kinds["Sources-other"] == 0
    assert page.context["sources_total"] == 2


def test_an_unknown_kind_falls_back(client, intake_user):
    _set(client, contacts_client_status="Sources-astronaut")
    page = client.get(reverse("contacts:index"))
    assert page.context["client_status"] is None
    assert page.context["sidebar_tab"] == "folders"


def test_opening_a_source_of_another_kind_follows_it(client, intake_user):
    agent = _source("Abe Agent", kind="agent")
    _set(client, contacts_client_status="Sources-attorney")

    client.get(reverse("contacts:select", args=[agent.id]))

    assert client.session["contacts_client_status"] == "Sources-agent"


def test_all_sources_stays_on_all(client, intake_user):
    agent = _source("Abe Agent", kind="agent")
    _set(client, contacts_client_status="Sources")

    client.get(reverse("contacts:select", args=[agent.id]))

    assert client.session["contacts_client_status"] == "Sources"


def test_without_intakes_there_is_no_sources_tab(client, no_intakes):
    body = client.get(reverse("contacts:index")).content.decode()
    assert "tab = 'sources'" not in body
    assert "tab = 'clients'" in body


# -----------------------------------------------------
# a source by its referrals, with no kind
# -----------------------------------------------------


@pytest.fixture
def referrer():
    from apps.intakes.models import Intake, Referral

    plain = Contact.objects.create(name="Pat Plain")
    firm = Contact.objects.create(name="Plain & Co")
    Referral.objects.create(
        intake=Intake.objects.create(name="Ada Lovelace"),
        source=plain,
        firm=firm,
        date="2026-12-01",
    )
    return plain


def test_a_contact_on_a_referral_is_listed_unclassified(client, intake_user, referrer):
    _source("Ann Attorney")
    _set(client, contacts_client_status="Sources-unclassified")

    page = client.get(reverse("contacts:index"))

    # The firm the source was at is a source too
    assert [c.name for c in page.context["contacts"]] == ["Pat Plain", "Plain & Co"]
    kinds = {value: count for value, _, count in page.context["source_kinds"]}
    assert kinds["Sources-unclassified"] == 2
    assert page.context["sources_total"] == 3


def test_no_unclassified_list_without_one(client, intake_user):
    _source("Ann Attorney")
    page = client.get(reverse("contacts:index"))
    assert "Sources-unclassified" not in {v for v, _, _ in page.context["source_kinds"]}


def test_the_form_keeps_the_firm_of_a_source_with_no_kind(intake_user, referrer):
    firm = Contact.objects.get(name="Plain & Co")
    form = ContactForm(
        {"name": "Pat Plain", "source_type": "", "source_firm": firm.pk},
        instance=referrer,
        user=intake_user,
    )
    assert form.fields["source_type"].choices[0] == ("", "Yes, unclassified")
    form.is_valid()
    assert form.cleaned_data["source_firm"] == firm
