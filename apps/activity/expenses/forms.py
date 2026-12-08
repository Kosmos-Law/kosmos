from django import forms

from apps.accounts.access import filter_matters_for_user
from apps.matters.widgets import MatterSelect
from config.helpers import YESNO_CHOICES
from config.settings import CustomFormRendererCompact

from .models import ExpenseEntry


class ExpenseEntryForm(forms.ModelForm):
    class Meta:
        model = ExpenseEntry

        fields = (
            "matter",
            "date",
            "description",
            "amount",
            "category",
            "comp",
            "entered",
        )

        CATEGORY_CHOICES = (
            (None, "----------"),
            ("Contract Services", "Contract Services"),
            ("Court Reporters", "Court Reporters"),
            ("Filing Fee", "Filing Fee"),
            ("Outside Counsel", "Outside Counsel"),
            ("Postage", "Postage"),
            ("Process Server", "Process Server"),
        )

        widgets = {
            "matter": MatterSelect(),
            "date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(
                attrs={
                    "onfocus": "moveFocusToEnd(this)",
                    "rows": "3",
                    "class": "span2",
                    "autofocus": True,
                }
            ),
            "comp": forms.Select(choices=YESNO_CHOICES),
            "entered": forms.Select(choices=YESNO_CHOICES),
            "category": forms.Select(choices=CATEGORY_CHOICES),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
        if user:
            self.fields["matter"].queryset = filter_matters_for_user(
                self.fields["matter"].queryset, user
            )
        # With no matter yet the cursor starts in Matter; with one (the
        # matter's own tab, an edit), where it did before
        if not (self.is_bound or self.initial.get("matter") or self.instance.matter_id):
            self.fields["matter"].widget.attrs["autofocus"] = True
