from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import CustomUser
from apps.matters.models import Matter
from apps.matters.widgets import MatterSelect
from apps.tasks.access import can_change_due_date, matters_for_task_form
from apps.tasks.constants import (
    BULK_STATUS_CHOICES,
    DESCRIPTION_MAX_LENGTH,
    DESCRIPTION_MIN_LENGTH,
    FORM_STATUS_CHOICES,
    NO_CHANGE,
    NOTE_MAX_LENGTH,
)
from apps.tasks.models import Task, TaskNote
from config.settings import CustomFormRendererCompact


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task

        fields = (
            "matter",
            "description",
            "user",
            "importance",
            "status",
            "date_due",
            "date_completed",
        )

        STATUSES = FORM_STATUS_CHOICES

        labels = {
            "description": "Task",
            # Matches the list's From and To columns: who holds the task.
            "user": "To",
        }

        IMPORTANCE_CHOICES = (
            (7, "Highest"),
            (6, "Higher"),
            (5, "High"),
            (4, "Normal"),
            (3, "Low"),
            (2, "Lower"),
            (1, "Lowest"),
        )

        widgets = {
            "description": forms.TextInput(
                attrs={
                    "onfocus": "moveFocusToEnd(this)",
                    "class": "span3",
                }
            ),
            "user": forms.Select(attrs={"class": ""}),
            "status": forms.Select(choices=STATUSES),
            "date_due": forms.DateInput(attrs={"type": "date", "class": ""}),
            "importance": forms.Select(choices=IMPORTANCE_CHOICES),
            "date_completed": forms.DateInput(attrs={"type": "date", "class": ""}),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        # The matter the form was opened from: offered whatever its status.
        include_matter = kwargs.pop("include_matter", None)
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()
        self.fields["importance"].initial = 4
        # The matter: Admin (no matter: office work), then the matters,
        # typed into the matter combobox at the form's full width, as the
        # task's description is; the modal opens with the cursor in it
        self.fields["matter"].empty_label = "Admin"
        self.fields["matter"].widget = MatterSelect(
            attrs={
                "class": "span3",
                "autofocus": True,
                "placeholder": "Type a matter, or leave blank for Admin",
            }
        )
        # A new task's field opens empty, not reading "Admin"; a task
        # being edited reads what it is on
        self.fields["matter"].widget.start_empty = not (
            self.instance.pk or self.is_bound
        )
        # Customize user field to display title case usernames
        self.fields["user"].label_from_instance = lambda obj: obj.username.title()
        if user:
            # Built once, for the user: the same list is what the select
            # offers and what a posted matter id is checked against.
            self.fields["matter"].queryset = matters_for_task_form(
                user, include_id=include_matter or self.instance.matter_id
            )
            # The date of a task someone else assigned is shown, not
            # editable. A disabled field keeps its initial value whatever
            # is posted.
            if self.instance.pk and not can_change_due_date(self.instance, user):
                field = self.fields["date_due"]
                field.disabled = True
                field.widget.attrs["title"] = (
                    f"Assigned by {self.instance.assigned_by.username.title()}. "
                    "Only they can move the date."
                )

    def clean_description(self):
        # An empty description arrives as None (the column is nullable).
        description = self.cleaned_data.get("description") or ""
        if len(description) < DESCRIPTION_MIN_LENGTH:
            raise ValidationError(
                f"Description must be {DESCRIPTION_MIN_LENGTH} or more characters."
            )
        if len(description) > DESCRIPTION_MAX_LENGTH:
            raise ValidationError(
                f"Description is limited to {DESCRIPTION_MAX_LENGTH} characters."
            )
        return description


class BulkTasksForm(forms.Form):
    STATUS_CHOICES = BULK_STATUS_CHOICES

    IMPORTANCE_CHOICES = [
        ("", NO_CHANGE),
        ("7", "Highest"),
        ("6", "Higher"),
        ("5", "High"),
        ("4", "Normal"),
        ("3", "Low"),
        ("2", "Lower"),
        ("1", "Lowest"),
    ]

    status = forms.ChoiceField(choices=STATUS_CHOICES, required=False, label="Status")
    importance = forms.ChoiceField(
        choices=IMPORTANCE_CHOICES, required=False, label="Priority"
    )
    date_due = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        required=False,
        label="Due Date",
    )
    user = forms.ModelChoiceField(
        queryset=CustomUser.objects.filter(is_active=True).order_by("username"),
        required=False,
        empty_label=NO_CHANGE,
        label="User",
    )
    matter = forms.ModelChoiceField(
        queryset=Matter.objects.filter(status__in=["Pending", "Open"]).order_by("name"),
        required=False,
        empty_label=NO_CHANGE,
        label="Matter",
    )

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        self.renderer = CustomFormRendererCompact()
        self.fields["user"].label_from_instance = lambda obj: obj.username.title()
        if user:
            self.fields["matter"].queryset = matters_for_task_form(user)


class TaskNoteForm(forms.ModelForm):
    class Meta:
        model = TaskNote
        fields = ("date", "time", "details")
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "details": forms.Textarea(
                attrs={
                    "class": "span3",
                    "rows": "4",
                    "maxlength": str(NOTE_MAX_LENGTH),
                    "placeholder": "",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()

    def clean_details(self):
        details = self.cleaned_data.get("details", "")
        if details and len(details) > NOTE_MAX_LENGTH:
            raise ValidationError(f"Note is limited to {NOTE_MAX_LENGTH} characters.")
        return details
