"""The settings pages pick their choices from dropdowns, not selects: a
DropdownSelect renders the app's dropdown over a hidden field that posts
the choice as the select did."""

import pytest
from django import forms
from django.urls import reverse

from apps.calendar.widgets import DropdownSelect
from apps.settings.models import Firm

pytestmark = pytest.mark.django_db


class Basis(forms.Form):
    basis = forms.ChoiceField(
        choices=[("cash", "Cash"), ("accrual", "Accrual")], widget=DropdownSelect
    )


def test_the_hidden_field_carries_the_choice_and_the_button_reads_it():
    html = str(Basis(initial={"basis": "accrual"})["basis"])

    assert '<input type="hidden"' in html
    assert 'name="basis"' in html
    assert 'value="accrual"' in html
    assert "<select" not in html
    # The button takes the field's id, so its label points at it
    assert 'class="dropdown-select-button"\n            id="id_basis"' in html
    assert '<span x-text="label">Accrual</span>' in html
    assert 'data-value="cash"' in html and 'data-value="accrual"' in html


def test_with_nothing_chosen_it_reads_the_first_choice_as_a_select_would():
    html = str(Basis()["basis"])

    assert 'value="cash"' in html
    assert '<span x-text="label">Cash</span>' in html


def test_the_choice_posts_as_the_select_did():
    form = Basis(data={"basis": "accrual"})

    assert form.is_valid()
    assert form.cleaned_data["basis"] == "accrual"


def _firm(**values):
    firm = Firm.objects.first() or Firm.objects.create(name="Firm")
    for name, value in values.items():
        setattr(firm, name, value)
    firm.save()
    return firm


def test_the_settings_pages_offer_no_selects(admin_client):
    # (Settings > Accounting is there only while the ledger is on)
    _firm(accounting_enabled=True)
    for name in (
        "settings:features-index",
        "settings:accounting-index",
        "settings:tasks-index",
    ):
        body = admin_client.get(reverse(name)).content.decode()

        assert "<select" not in body, name
        assert "dropdown-select" in body, name


def test_a_feature_is_switched_off_through_its_dropdown(admin_client):
    _firm(case_file_enabled=True, accounting_enabled=False)

    admin_client.post(
        reverse("settings:features-index"),
        {"case_file_enabled": "False", "accounting_enabled": "True"},
    )

    firm = Firm.objects.first()
    assert firm.case_file_enabled is False
    assert firm.accounting_enabled is True
