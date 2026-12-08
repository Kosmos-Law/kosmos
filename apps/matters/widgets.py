"""MatterSelect: a matter typed into a text field with the matching
matters listed below it, a combobox (templates/components/matter-combobox.html).
Clicking or tabbing in opens the list; typing narrows it; Enter, or Tab
after typing, takes the highlighted matter and moves to the next field.

A hidden field carries the value, as a select's would, and keeps the
field's id (id_matter) and its other attributes, an onchange among them,
so a script written for the select still finds the value and hears the
change. The text field takes the id with "_text", which is where the
label points, and the tabindex and autofocus; the class goes on the
whole.

The field's blank choice: required, there is none, and the text field
starts empty; optional, it is listed first under the field's empty_label
("No matter" for Django's dashes)."""

from django.forms.utils import flatatt

from apps.calendar.widgets import DropdownSelect

# Attributes that belong to what the user sees, not to the hidden field
_SHOWN = {"id", "class", "tabindex", "autofocus", "required", "placeholder"}
_DASHES = "---------"


class MatterSelect(DropdownSelect):
    template_name = "components/matter-combobox.html"
    # An optional field with nothing chosen reads its blank choice ("No
    # matter", a task's "Admin"). With this set it opens empty instead,
    # showing its placeholder; left empty, it is still the blank choice.
    start_empty = False

    def id_for_label(self, id_):
        return f"{id_}_text" if id_ else id_

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        widget = context["widget"]
        options = widget["options"]
        blank = next((o for o in options if o["value"] in ("", None)), None)
        if blank is not None:
            if self.is_required:
                options.remove(blank)
                if widget["chosen"] is blank:
                    widget["chosen"] = {"value": "", "label": ""}
            else:
                if blank["label"] == _DASHES:
                    blank["label"] = "No matter"
                if self.start_empty and widget["chosen"] is blank:
                    widget["chosen"] = {"value": "", "label": ""}
        widget["text_id"] = self.id_for_label(widget["attrs"].get("id"))
        # Written out here (flatatt escapes them): a loop in the template
        # is at the mercy of its formatter's spaces
        widget["field_attrs"] = flatatt(
            {
                key: value
                for key, value in widget["attrs"].items()
                if key not in _SHOWN and value is not False
            }
        )
        return context
