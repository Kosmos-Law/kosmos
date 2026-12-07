"""MatterSelect: a matter typed into a text field with the matching
matters listed below it, a combobox (templates/components/matter-combobox.html).
Clicking or tabbing in opens the list; typing narrows it; Enter, or Tab
after typing, takes the highlighted matter and moves to the next field.
A hidden field carries the value, as a select's would."""

from apps.calendar.widgets import DropdownSelect


class MatterSelect(DropdownSelect):
    template_name = "components/matter-combobox.html"
