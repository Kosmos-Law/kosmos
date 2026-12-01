"""A contact downloaded as a vCard: what Copy all carries, escaped and
folded as RFC 6350 asks, and never the firm's notes."""

import pytest
from django.urls import reverse

from apps.contacts.models import Contact
from apps.contacts.vcard import build, filename

pytestmark = pytest.mark.django_db


@pytest.fixture
def person(user):
    return Contact.objects.create(
        user=user,
        name="Ada M. Vance",
        company="Vance; Holdings, LLC",
        address="1 Main St\nAtlanta, GA 30303",
        phone1="4045550123",
        phone1_label="Mobile",
        phone2="7705550100",
        phone2_label="Front desk",
        email="ada@vance.example",
        website="vance.example",
        notes="Settlement authority: $40k",
    )


def test_the_download_is_a_vcard_file(client, person):
    response = client.get(reverse("contacts:vcard", args=[person.id]))

    assert response.status_code == 200
    assert response["Content-Type"] == "text/vcard; charset=utf-8"
    assert 'filename="Ada M Vance.vcf"' in response["Content-Disposition"]
    assert response.content.decode().startswith("BEGIN:VCARD\r\nVERSION:3.0\r\n")


def test_the_card_carries_the_details(person):
    card = build(person)

    assert "FN:Ada M. Vance\r\n" in card
    assert "N:Vance;Ada M.;;;\r\n" in card
    assert "ORG:Vance\\; Holdings\\, LLC\r\n" in card
    assert "ADR;TYPE=WORK:;;1 Main St\\nAtlanta\\, GA 30303;;;;\r\n" in card
    assert "TEL;TYPE=CELL:(404) 555-0123\r\n" in card
    assert "TEL;TYPE=VOICE:(770) 555-0100\r\n" in card
    assert "EMAIL;TYPE=INTERNET:ada@vance.example\r\n" in card
    assert "URL:https://vance.example\r\n" in card
    assert card.endswith("END:VCARD\r\n")


def test_the_notes_stay_in_kosmos(person):
    assert "Settlement" not in build(person)


def test_a_company_has_no_persons_name(user):
    firm = Contact.objects.create(user=user, name="Acme LLC", company="Acme LLC")

    assert "N:;;;;\r\n" in build(firm)


def test_long_lines_are_folded(user):
    long = Contact.objects.create(user=user, name="Ada", address="x" * 200)

    for line in build(long).split("\r\n"):
        assert len(line.encode()) <= 75


def test_a_name_with_no_letters_still_names_the_file(user):
    assert filename(Contact(name="!!!")) == "contact.vcf"


def test_the_vcard_needs_a_login(client, person):
    client.logout()

    response = client.get(reverse("contacts:vcard", args=[person.id]))

    assert response.status_code == 302


@pytest.mark.parametrize(
    "name", ["Campbell & Brannon", "Acme, LLC", "Cobb Superior Court", "Smith Law Firm"]
)
def test_a_business_name_is_a_company_card(user, name):
    card = build(Contact.objects.create(user=user, name=name))

    assert "N:;;;;\r\n" in card
    assert "X-ABShowAs:COMPANY\r\n" in card
    assert "ORG:" in card


def test_a_persons_name_is_not_a_company(user):
    card = build(Contact.objects.create(user=user, name="Corey Dept"))

    assert "N:Dept;Corey;;;\r\n" in card
    assert "X-ABShowAs" not in card
