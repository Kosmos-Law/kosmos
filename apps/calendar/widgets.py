"""The form's counterparts of the app's dropdowns, in place of the
browser's select, whose open list no theme reaches.

CheckSelect: a set of choices behind a button, ticked in a dropdown of
check rows (templates/components/check-select.html), the counterpart of
the toolbar's check menus. The boxes are real checkboxes, so the form
posts them as a multiple choice; the button reads what is ticked.

DropdownSelect: one choice, picked from a dropdown as a task's status is
(templates/components/dropdown-select.html). A hidden field carries the
value, so the form posts it as it would a select's."""

from django import forms


class CheckSelect(forms.CheckboxSelectMultiple):
    template_name = "components/check-select.html"

    def __init__(
        self, attrs=None, choices=(), *, empty_label="None", many_label="assigned"
    ):
        super().__init__(attrs, choices)
        # What the button reads with nothing ticked, and the word after the
        # count when more than one is ("3 assigned", "2 copied")
        self.empty_label = empty_label
        self.many_label = many_label

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"]["empty_label"] = self.empty_label
        context["widget"]["many_label"] = self.many_label
        return context


class DropdownSelect(forms.Select):
    template_name = "components/dropdown-select.html"

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        # What the button reads: the chosen option's label, or the first's
        # when nothing is chosen (as a select shows its first option)
        options = [
            option
            for _group, group_options, _index in context["widget"]["optgroups"]
            for option in group_options
        ]
        chosen = next(
            (o for o in options if o["selected"]), options[0] if options else None
        )
        context["widget"]["options"] = options
        context["widget"]["chosen"] = chosen
        return context
