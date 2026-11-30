import pytest
from pytest_django.asserts import assertTemplateUsed

from apps.matters.settlement.models import SettlementEntry

pytestmark = pytest.mark.django_db


def test_index(client, matter, entry):
    response = client.get(f"/matters/{matter.id}/settlement")
    assert response.status_code == 301
    assertTemplateUsed("matters/settlement/list.html")


def test_add_get(client, matter):
    response = client.get(f"/matters/{matter.id}/settlement/add")
    assert response.status_code == 200
    assertTemplateUsed(response, "matters/settlement/form.html")


def test_add_post(client, matter, entry_data):
    response = client.post(f"/matters/{matter.id}/settlement/add", entry_data)
    assert response.status_code == 204
    found = SettlementEntry.objects.filter(amount=entry_data["amount"]).first()
    assert found


def test_edit_get(client, matter, entry):
    response = client.get(f"/matters/{matter.id}/settlement/{entry.id}/edit")
    assert response.status_code == 200
    assertTemplateUsed(response, "matters/settlement/form.html")


def test_edit_post(client, matter, entry):
    from decimal import Decimal

    data = {
        "date": "2020-08-12",
        "medium": "Call In",
        "type": "Demand",
        "amount": "500000",
        "notes": "With full release",
    }
    response = client.post(f"/matters/{matter.id}/settlement/{entry.id}/edit", data)
    assert response.status_code == 204
    found = SettlementEntry.objects.filter(amount=Decimal("500000")).exists()
    assert found


def test_delete(client, matter, entry):
    response = client.get(f"/matters/{matter.id}/settlement/{entry.id}/delete")
    assert response.status_code == 204
    found = SettlementEntry.objects.filter(pk=entry.id).exists()
    assert not found


def test_an_entry_keeps_the_time_it_was_made(client, matter):
    from datetime import time

    data = {
        "date": "2020-08-12",
        "time": "14:30",
        "medium": "Phone",
        "type": "Offer",
        "amount": "25000",
        "notes": "",
    }
    response = client.post(f"/matters/{matter.id}/settlement/add", data)
    assert response.status_code == 204
    assert SettlementEntry.objects.get(matter=matter).time == time(14, 30)


def test_the_time_is_optional(client, matter):
    data = {"date": "2020-08-12", "medium": "Email", "type": "Demand", "amount": "1"}
    response = client.post(f"/matters/{matter.id}/settlement/add", data)
    assert response.status_code == 204
    assert SettlementEntry.objects.get(matter=matter).time is None


def test_the_list_orders_one_dates_entries_by_time(client, matter, user):
    from datetime import date, time
    from decimal import Decimal

    day = date(2020, 8, 12)
    for hour, kind in ((16, "Offer"), (9, "Demand")):
        SettlementEntry.objects.create(
            user=user,
            matter=matter,
            date=day,
            time=time(hour, 0),
            type=kind,
            amount=Decimal("1"),
        )

    html = client.get(f"/matters/{matter.id}/settlement/list/").content.decode()

    assert "9:00 AM" in html and "4:00 PM" in html
    assert html.index("9:00 AM") < html.index("4:00 PM")


def test_the_settlement_row_opens_its_entry(client, matter, entry):
    """The row is the target: the table is marked for it and the Type
    cell holds the button that opens the entry's edit dialog."""
    html = client.get(f"/matters/{matter.id}/settlement/list/").content.decode()

    assert "row-targets" in html
    edit_url = f"/matters/{matter.id}/settlement/{entry.id}/edit"
    assert (
        f'class="button-link row-primary"\n                      hx-get="{edit_url}"'
        in html
    )
