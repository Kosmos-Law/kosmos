from django import forms

from apps.calendar.widgets import DropdownSelect
from apps.settings.models import Firm
from config.helpers import YESNO_CHOICES


def _switch(label, help_text):
    # The choice posts "True"/"False" strings, and bool("False") is True,
    # so coerce compares. Not required: a partial post reads as off.
    return forms.TypedChoiceField(
        coerce=lambda v: v in (True, "True"),
        choices=YESNO_CHOICES,
        required=False,
        label=label,
        help_text=help_text,
        widget=DropdownSelect,
    )


class FeaturesForm(forms.ModelForm):
    """The firm-wide feature switches (Settings > Features)."""

    case_file_enabled = _switch(
        "Case File",
        "The case builder's workspace on each matter: documents, highlights, "
        "timeline, witnesses, emails, labels, search and the AI tab. Off "
        "removes Case from the sidebar and the link from the matter; the "
        "data stays.",
    )
    accounting_enabled = _switch(
        "Accounting",
        "The firm's ledger: the chart of accounts, journal entries and the "
        "financial statements behind invoicing and trust. On adds Accounting to "
        "the sidebar for users with the Accounting permission.",
    )

    class Meta:
        model = Firm
        fields = ["case_file_enabled", "accounting_enabled"]

    def clean_accounting_enabled(self):
        return self.cleaned_data.get("accounting_enabled") or False

    def clean_case_file_enabled(self):
        return self.cleaned_data.get("case_file_enabled") or False
