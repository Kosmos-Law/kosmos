from django import forms
from django.core.exceptions import ValidationError

from apps.accounts.models import CustomUser
from apps.matters.widgets import MatterSelect
from config.settings import CustomFormRendererCompact

from .events import EVENT_PARTIES
from .models import Event
from .widgets import CheckSelect

# The longest description the column holds. The field refuses anything
# longer before clean_description runs, so the limit is stated once.
DESCRIPTION_MAX_LENGTH = Event._meta.get_field("description").max_length


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        # In the order shown: what nearly every event needs, then the
        # fields under More options (MORE_FIELDS)
        fields = (
            "matter",
            "assignees",
            "description",
            "status",
            "date",
            "start_time",
            "end_time",
            "end_date",
            "party",
            "location",
            "meeting_url",
            "details",
        )
        labels = {
            "assignees": "Assigned to",
            "end_date": "Through",
            "location": "Location",
            "meeting_url": "Meeting link",
            "details": "Details",
        }
        # Whose event it is: the client's to meet, the other side's to
        # await, or everyone's. Blank is allowed, so nothing is claimed
        # for an event nobody chose a party for
        PARTIES = (("", "Not set"), *((party, party) for party in EVENT_PARTIES))
        STATUSES = (
            ("Pending", "Pending"),
            ("Complete", "Complete"),
            ("Missed", "Missed"),
        )
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
            "description": forms.TextInput(
                attrs={
                    "onfocus": "moveFocusToEnd(this)",
                    "class": "span3",
                }
            ),
            # Typed into the matter combobox; it spans the first two of
            # the three columns, and Assigned to takes the third
            "matter": MatterSelect(attrs={"class": "span2"}),
            # The assignees ticked in a dropdown of check rows; nobody
            # ticked reads as the firm's
            "assignees": CheckSelect(empty_label="Firm"),
            "party": forms.Select(choices=PARTIES),
            "status": forms.Select(choices=STATUSES),
            "location": forms.TextInput(
                attrs={
                    "class": "span2",
                    "placeholder": "Courthouse address and courtroom",
                }
            ),
            "meeting_url": forms.URLInput(
                attrs={
                    "class": "span3",
                    "placeholder": "Zoom, Teams or Meet link",
                }
            ),
            "details": forms.Textarea(
                attrs={
                    "class": "span3",
                    "rows": 4,
                    "placeholder": "Passcode, dial-in numbers, agenda",
                }
            ),
        }

    # The form in two parts (calendar/form-fields.html): the fields
    # seldom filled sit under More options, closed
    template_name = "calendar/form-fields.html"
    MORE_FIELDS = ("end_date", "party", "location", "meeting_url", "details")

    def __init__(self, *args, matters=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.renderer = CustomFormRendererCompact()

        # A new event is Pending, so its Status waits under More options
        # and the description takes the row; an event being edited keeps
        # Status beside the description, where it is most often changed
        self.status_first = bool(self.instance.pk)
        # A new event's Matter opens empty to type into, not reading
        # "No matter"; left empty, the event is on no matter
        self.fields["matter"].widget.start_empty = not (
            self.instance.pk or self.is_bound
        )
        if self.status_first:
            self.fields["description"].widget.attrs["class"] = "span2"

        # A party from outside the list (Claude may write any text) is
        # offered too, so saving the form does not drop it
        party = self.instance.party
        if party and party not in dict(self.Meta.PARTIES):
            self.fields["party"].widget.choices = [
                *self.Meta.PARTIES,
                (party, party),
            ]

        # The view passes the matters this user may put an event on. They
        # are set here, before validation, so a posted matter outside the
        # list is refused instead of saved.
        if matters is not None:
            self.fields["matter"].queryset = matters

        self.fields["description"].error_messages["max_length"] = (
            f"Description is limited to {DESCRIPTION_MAX_LENGTH} characters."
        )

        # The assignees offered: the active users, alphabetical, by full name
        self.fields["assignees"].queryset = CustomUser.objects.filter(
            is_active=True
        ).order_by("first_name", "last_name")
        self.fields["assignees"].label_from_instance = lambda u: u.full_name

    @property
    def more_names(self):
        if self.status_first:
            return self.MORE_FIELDS
        return ("status", *self.MORE_FIELDS)

    @property
    def main_fields(self):
        return [self[name] for name in self.fields if name not in self.more_names]

    @property
    def more_fields(self):
        return [self[name] for name in self.fields if name in self.more_names]

    @property
    def more_open(self):
        """Whether More options is the section open, in place of Event:
        only when there are errors to fix and all of them are in it. One
        section is open at a time."""
        if not self.errors:
            return False
        return all(name in self.more_names for name in self.errors)

    @property
    def more_summary(self):
        """What More options holds, said on its line while it is folded:
        the labels of its fields that have a value. A new event's Status
        is not worth saying."""
        return ", ".join(
            str(self[name].label) for name in self.MORE_FIELDS if self[name].value()
        )

    def clean_description(self):
        # A blank description arrives as None (the column is nullable).
        description = self.cleaned_data["description"] or ""
        if len(description) < 4:
            raise ValidationError("Description must be 4 or more characters.")
        return description

    def clean(self):
        cleaned_data = super().clean()
        start_time = cleaned_data.get("start_time")
        end_time = cleaned_data.get("end_time")
        date = cleaned_data.get("date")
        end_date = cleaned_data.get("end_date")
        # An event over several days ends on a later day; one that ends the
        # day it starts has no end date, so "is it multi-day" is one check.
        # A timed event over several days ends at its end time on its last
        # day, so the times may stand in any order then.
        if date and end_date:
            if end_date < date:
                self.add_error("end_date", "The last day must be on or after the date.")
            elif end_date == date:
                cleaned_data["end_date"] = None
                end_date = None
        if start_time and end_time and start_time >= end_time and not end_date:
            self.add_error("end_time", "End time must be after start time.")
        return cleaned_data
