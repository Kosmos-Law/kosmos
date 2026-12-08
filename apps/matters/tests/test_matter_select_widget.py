"""MatterSelect, the matter combobox: what it renders for a form field."""

import pytest
from django import forms

from apps.matters.models import Matter
from apps.matters.widgets import MatterSelect

pytestmark = pytest.mark.django_db


def _form(required, **attrs):
    class Form(forms.Form):
        matter = forms.ModelChoiceField(
            queryset=Matter.objects.all(),
            required=required,
            widget=MatterSelect(attrs=attrs),
        )

    return Form


def test_the_hidden_field_keeps_the_id_and_the_text_field_takes_the_label(matter):
    form = _form(True, onchange="updateRate()", tabindex="1", title="Matter")()
    html = str(form["matter"])
    hidden = html[html.index('type="hidden"') : html.index('type="text"')]
    shown = html[html.index('type="text"') :]

    # A script written for the select finds the value and hears the change
    assert 'id="id_matter"' in hidden
    assert ' onchange="updateRate()" title="Matter"' in hidden
    assert "tabindex" not in hidden
    # The label points at what the user types in
    assert form["matter"].id_for_label == "id_matter_text"
    assert 'id="id_matter_text"' in shown
    assert 'tabindex="1"' in shown


def test_a_required_field_has_no_blank_choice_and_starts_empty(matter):
    html = str(_form(True)()["matter"])
    assert 'data-value=""' not in html
    assert f'data-value="{matter.id}"' in html
    assert "---------" not in html


def test_an_optional_field_offers_no_matter_first(matter):
    html = str(_form(False)()["matter"])
    assert "---------" not in html
    assert html.index(">No matter<") < html.index(f'data-value="{matter.id}"')


def test_the_chosen_matter_is_shown_and_carried(matter):
    html = str(_form(True)(initial={"matter": matter})["matter"])
    assert f'value="{matter.id}"' in html
    assert f'value="{matter.name}"' in html


@pytest.mark.parametrize(
    "url_name",
    [
        "activity:time-add",
        "activity:expenses-add",
        "activity:flat-fees-add",
        "calendar:add",
    ],
)
def test_the_entry_modals_use_it(client, matter, url_name):
    from django.urls import reverse

    body = client.get(reverse(url_name)).content.decode()
    assert "matter-combobox-input" in body
    assert '<select name="matter"' not in body
