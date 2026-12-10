import re

from django import forms
from django.core.exceptions import ValidationError

from apps.intakes.access import can_see_intakes
from config.helpers import normalize_phone
from config.settings import CustomFormRendererCompact

from .models import SOURCE_TYPES, Contact


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact

        fields = (
            "folder",
            "name",
            "company",
            "source_type",
            "source_firm",
            "email",
            "email2",
            "address",
            "phone1",
            "phone1_label",
            "phone2",
            "phone2_label",
            "phone3",
            "phone3_label",
            "website",
            "notes",
        )

        PHONE_LABELS = (
            ("Mobile", "Mobile"),
            ("Home", "Home"),
            ("Work", "Work"),
            ("Fax", "Fax"),
            ("Other", "Other"),
        )

        widgets = {
            "folder": forms.Select(attrs={"class": "span2"}),
            "name": forms.TextInput(
                attrs={
                    "onfocus": "moveFocusToEnd(this)",
                    "class": "span2",
                }
            ),
            "company": forms.TextInput(attrs={"class": "span2"}),
            "source_type": forms.Select(
                attrs={"class": "span2", "x-model": "sourceType"}
            ),
            "source_firm": forms.Select(attrs={"class": "span2"}),
            "email": forms.TextInput(attrs={"class": "span2"}),
            "email2": forms.TextInput(attrs={"class": "span2"}),
            "website": forms.URLInput(attrs={"class": "span2"}),
            "address": forms.Textarea(attrs={"class": "span2", "rows": "3"}),
            "notes": forms.Textarea(attrs={"class": "span2", "rows": "7"}),
            "phone1_label": forms.Select(choices=PHONE_LABELS),
            "phone2_label": forms.Select(choices=PHONE_LABELS),
            "phone3_label": forms.Select(choices=PHONE_LABELS),
        }

        labels = {
            "phone1": "Phone 1",
            "phone2": "Phone 2",
            "phone3": "Phone 3",
            "phone1_label": "For",
            "phone2_label": "For",
            "phone3_label": "For",
            "email2": "Email 2",
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
        self.refers = False
        # Referral sources are kept by those who see intakes; for anyone
        # else (or a caller that names no user) the field is left out, and
        # an edit leaves the contact's value as it was
        if user is None or not can_see_intakes(user):
            del self.fields["source_type"]
            del self.fields["source_firm"]
        else:
            # A contact already on a referral is a source whatever is
            # chosen here: for it the blank choice is "no kind", not "no"
            self.refers = bool(
                self.instance.pk
                and (
                    self.instance.referrals.exists()
                    or self.instance.firm_referrals.exists()
                )
            )
            blank = "Yes, unclassified" if self.refers else "No"
            self.fields["source_type"].choices = [("", blank)] + list(SOURCE_TYPES)
            # A firm is itself a source, and not one that has a firm of its own
            firms = Contact.objects.referral_sources().filter(source_firm__isnull=True)
            if self.instance.pk:
                firms = firms.exclude(pk=self.instance.pk)
            firm = self.fields["source_firm"]
            firm.queryset = firms.order_by("name")
            firm.empty_label = "None"
            firm.help_text = ""

    def clean(self):
        cleaned = super().clean()
        # Only a source (a kind, or already on a referral) has a firm; a firm's members cannot become a firm's
        if "source_firm" in cleaned:
            if not cleaned.get("source_type") and not self.refers:
                cleaned["source_firm"] = None
            elif cleaned["source_firm"] and self.instance.pk:
                if self.instance.firm_members.exists():
                    self.add_error(
                        "source_firm",
                        "This contact is a firm: its own sources work here.",
                    )
        return cleaned

    def clean_name(self):
        name = self.cleaned_data["name"]
        if len(name) < 2:
            raise ValidationError("Name must be at least 2 characters.")
        if len(name) > 50:
            raise ValidationError("Name must be 50 characters or fewer.")
        return name

    def clean_company(self):
        company = self.cleaned_data["company"]
        if company:
            if len(company) >= 50:
                raise ValidationError("Company must be fewer than 50 characters.")
        return company

    def clean_address(self):
        address = self.cleaned_data["address"]
        if address:
            if len(address) > 250:
                raise ValidationError("Address must be 250 characters or fewer.")
        return address

    def clean_phone1(self):
        value = self.cleaned_data.get("phone1")
        if value:
            normalized, is_valid = normalize_phone(value)
            if not is_valid:
                raise ValidationError("Enter a valid 10-digit US phone number.")
            return normalized
        return value

    def clean_phone2(self):
        value = self.cleaned_data.get("phone2")
        if value:
            normalized, is_valid = normalize_phone(value)
            if not is_valid:
                raise ValidationError("Enter a valid 10-digit US phone number.")
            return normalized
        return value

    def clean_phone3(self):
        value = self.cleaned_data.get("phone3")
        if value:
            normalized, is_valid = normalize_phone(value)
            if not is_valid:
                raise ValidationError("Enter a valid 10-digit US phone number.")
            return normalized
        return value

    def clean_website(self):
        website = self.cleaned_data.get("website")
        if website:
            # Ensure website has a scheme
            if not website.startswith(("http://", "https://")):
                website = "https://" + website
            # Basic URL validation
            url_pattern = re.compile(
                r"^https?://"
                r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|"
                r"localhost|"
                r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
                r"(?::\d+)?"
                r"(?:/?|[/?]\S+)$",
                re.IGNORECASE,
            )
            if not url_pattern.match(website):
                raise ValidationError("Enter a valid URL.")
            if len(website) > 255:
                raise ValidationError("Website URL must be 255 characters or fewer.")
        return website

    def clean_email(self):
        email = self.cleaned_data.get("email")
        if email:
            return email.lower()
        return email

    def clean_email2(self):
        email = self.cleaned_data.get("email2")
        if email:
            return email.lower()
        return email

    def clean_notes(self):
        notes = self.cleaned_data["notes"]
        if notes:
            if len(notes) >= 250:
                raise ValidationError("Notes must be fewer than 250 characters.")
        return notes
