from django import forms

from apps.accounts.forms import UniqueEmailMixin
from apps.accounts.models import CustomUser
from config.helpers import YESNO_CHOICES
from config.settings import CustomFormRendererCompact


class UserForm(UniqueEmailMixin, forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_attorney",
            "title",
            "initials",
            "user_rate",
            "is_active",
        ]

        ACTIVE_CHOICES = (
            (True, "Active"),
            (False, "Inactive"),
        )

        widgets = {
            "is_attorney": forms.Select(choices=YESNO_CHOICES),
            "is_active": forms.Select(choices=ACTIVE_CHOICES),
        }

        labels = {
            "is_attorney": "Attorney",
            "user_rate": "Hourly Rate",
            "is_active": "Status",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()


class CreateUserForm(UniqueEmailMixin, forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = [
            "username",
            "password",
            "first_name",
            "last_name",
            "email",
            "role",
        ]
        widgets = {
            "username": forms.TextInput(attrs={"class": ""}),
            "password": forms.PasswordInput(attrs={"class": ""}),
        }
        help_texts = {
            "email": "The address the user signs in with.",
            "username": "A short display name, shown on tasks and entries.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])

        if commit:
            user.save()

        return user


class HoursAlertForm(forms.Form):
    """The signed-in administrator's minimums for one employee. A blank
    minimum is off; all three blank removes the alert."""

    min_daily = forms.DecimalField(
        label="Hours per day",
        required=False,
        min_value=0,
        max_value=24,
        decimal_places=1,
        widget=forms.NumberInput(attrs={"step": "0.5", "placeholder": "Off"}),
    )
    min_weekly = forms.DecimalField(
        label="Hours per week",
        required=False,
        min_value=0,
        max_value=168,
        decimal_places=1,
        widget=forms.NumberInput(attrs={"step": "0.5", "placeholder": "Off"}),
    )
    min_monthly = forms.DecimalField(
        label="Hours per month",
        required=False,
        min_value=0,
        max_value=744,
        decimal_places=1,
        widget=forms.NumberInput(attrs={"step": "0.5", "placeholder": "Off"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
