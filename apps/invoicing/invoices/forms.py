from datetime import timedelta

from django import forms
from django.utils import timezone

from apps.invoicing.invoices.models import Invoice
from config.helpers import YESNO_CHOICES
from config.settings import CustomFormRendererCompact


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = [
            "matter",
            "date_limit",
            "date_issued",
            "message",
            "comment",
            "show_comp",
            "discount",
        ]
        widgets = {
            "matter": forms.Select(attrs={"class": "span2"}),
            "date_issued": forms.DateInput(attrs={"type": "date"}),
            "date_limit": forms.DateInput(attrs={"type": "date"}),
            "message": forms.Textarea(attrs={"rows": 3, "class": "span2"}),
            "comment": forms.Textarea(attrs={"rows": 3, "class": "span2"}),
            "discount": forms.TextInput(attrs={"class": ""}),
        }

    def clean_matter(self):
        matter = self.cleaned_data.get("matter")

        if not matter:
            raise forms.ValidationError("This field is required")

        return matter

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
        self.fields["show_comp"].widget = forms.Select(choices=YESNO_CHOICES)

        today = timezone.localdate()

        first_day_of_current_month = today.replace(day=1)

        last_day_of_previous_month = first_day_of_current_month - timedelta(days=1)

        self.fields["date_issued"].initial = today
        self.fields["date_issued"].label = "Issue Date"
        self.fields["show_comp"].initial = True

        self.fields["date_limit"].initial = last_day_of_previous_month
        self.fields["date_limit"].label = "Limit Date"


class EditInvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice

        fields = [
            "date_limit",
            "date_issued",
            "message",
            "comment",
            "show_comp",
            "discount",
        ]
        widgets = {
            "date_issued": forms.DateInput(attrs={"type": "date"}),
            "date_limit": forms.DateInput(attrs={"type": "date"}),
            "message": forms.Textarea(attrs={"rows": 3, "class": "span2"}),
            "comment": forms.Textarea(attrs={"rows": 3, "class": "span2"}),
            "discount": forms.TextInput(attrs={"class": ""}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
        self.fields["show_comp"].widget = forms.Select(choices=YESNO_CHOICES)


# The fields the invoice's Details tab edits in place, one at a time: the
# discount in its table, the message and comment in their cards. The
# discount and message print on the invoice, so they change only while it
# has not gone out (UNSENT_STATUSES); the comment is the firm's own note
# and can change at any time.
INVOICE_FIELDS = ("discount", "message", "comment")


class InvoiceFieldForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Clearing the discount takes it off
        if "discount" in self.fields:
            self.fields["discount"].required = False

    def clean_discount(self):
        discount = self.cleaned_data.get("discount")
        if discount is None:
            return 0
        if discount < 0:
            raise forms.ValidationError("A discount cannot be negative")
        return discount


def invoice_field_form(field):
    """An InvoiceFieldForm for the one field named."""
    return forms.modelform_factory(Invoice, form=InvoiceFieldForm, fields=[field])
