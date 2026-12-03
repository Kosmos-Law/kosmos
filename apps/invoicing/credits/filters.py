import django_filters

from apps.invoicing.credits.models import Credit
from apps.matters.models import Matter
from config.helpers import MultipleOrderingFilter


class CreditsFilter(django_filters.FilterSet):
    # Every matter with credits, closed ones too: their credits stay on the
    # list, and a filter saved on a matter that later closed must still hold
    matter = django_filters.ModelChoiceFilter(
        queryset=Matter.objects.filter(credit__isnull=False)
        .distinct()
        .order_by("name"),
        empty_label="All",
    )
    date = django_filters.DateFromToRangeFilter(
        widget=django_filters.widgets.RangeWidget(attrs={"type": "date"})
    )
    order_by = MultipleOrderingFilter(
        fields=[
            (("date", "id"), "date"),
            ("matter__name", "matter"),
            ("detail", "detail"),
        ],
        empty_label=None,
    )

    class Meta:
        model = Credit
        fields = ["matter", "date"]
