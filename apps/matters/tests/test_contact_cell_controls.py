"""The matter's Contacts tab: a row's Group and Role cells are controls,
each pick saved at once and the table told to reload."""

import pytest
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.matters.models import Group, Matter, Relationship, Role

pytestmark = pytest.mark.django_db


def set_group(client, relationship, group):
    return client.post(
        reverse(
            "matters:contacts-assign-set-group",
            kwargs={"id": relationship.id, "group_id": group.id},
        )
    )


def set_role(client, relationship, role):
    return client.post(
        reverse(
            "matters:contacts-assign-set-role",
            kwargs={"id": relationship.id, "role_id": role.id},
        )
    )


def test_a_pick_of_group_saves_it_and_reloads_the_table(client, relationship):
    witnesses = Group.objects.create(name="Witnesses", order=2)

    response = set_group(client, relationship, witnesses)

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "contactsReload"
    relationship.refresh_from_db()
    assert relationship.group == witnesses


def test_a_pick_of_role_saves_it_and_reloads_the_table(client, relationship):
    guardian = Role.objects.create(name="Guardian")

    response = set_role(client, relationship, guardian)

    assert response.status_code == 204
    assert response.headers["HX-Trigger"] == "contactsReload"
    relationship.refresh_from_db()
    assert relationship.role == guardian


def test_a_group_of_another_matter_is_refused(client, relationship, practice_area):
    elsewhere = Matter.objects.create(
        name="Elsewhere", status="Open", practice_area=practice_area
    )
    theirs = Group.objects.create(name="Their group", order=3, matter=elsewhere)

    response = set_group(client, relationship, theirs)

    assert response.status_code == 404
    relationship.refresh_from_db()
    assert relationship.group != theirs


def test_the_system_client_role_is_not_offered(client, relationship):
    system = Role.objects.create(name="Matter client", is_system=True)

    response = set_role(client, relationship, system)

    assert response.status_code == 404
    relationship.refresh_from_db()
    assert relationship.role != system


def test_the_table_offers_the_controls(client, matter, relationship):
    body = client.get(
        reverse("matters:contacts-list", kwargs={"id": matter.id})
    ).content.decode()

    assert (
        reverse(
            "matters:contacts-assign-set-group",
            kwargs={"id": relationship.id, "group_id": relationship.group_id},
        )
        in body
    )


def test_a_user_off_the_matter_is_refused(relationship, role, group, contact):
    elsewhere = Matter.objects.create(name="Not theirs", status="Open")
    theirs = Relationship.objects.create(
        matter=elsewhere, contact=contact, role=role, group=group
    )
    user = CustomUser.objects.create(
        username="Rae", email="rae@example.com", perm_all_matters=False
    )
    rae = Client()
    rae.force_login(user)
    rae.get("/dash/")
    guardian = Role.objects.create(name="Guardian")

    assert set_role(rae, theirs, guardian).status_code == 403
    theirs.refresh_from_db()
    assert theirs.role == role
