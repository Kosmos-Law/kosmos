"""Deleting the folder the Contacts table is on puts the table back on
every folder.

The delete address took its id as text, so comparing it with the stored
folder id never matched: the page kept pointing at the folder that had
just gone.
"""

import pytest

from apps.contacts.models import Contact
from apps.folders.models import Folder

pytestmark = pytest.mark.django_db


@pytest.fixture
def folder():
    return Folder.objects.create(app="contacts", name="Experts")


def _set(client, **values):
    session = client.session
    for key, value in values.items():
        session[key] = value
    session.save()


def test_deleting_the_folder_the_table_is_on_goes_back_to_every_folder(client, folder):
    _set(client, contacts_folder=folder.id)

    response = client.delete(f"/folders/delete/{folder.id}")

    assert response.status_code == 200
    assert client.session["contacts_folder"] == "all"


def test_deleting_a_folder_keeps_its_contacts_unsorted(client, user, folder):
    contact = Contact.objects.create(user=user, folder=folder, name="Ada Vance")

    client.delete(f"/folders/delete/{folder.id}?keep_contacts=true")

    contact.refresh_from_db()
    assert contact.folder is None


def test_deleting_another_folder_leaves_the_table_alone(client, folder):
    other = Folder.objects.create(app="contacts", name="Vendors")
    _set(client, contacts_folder=folder.id)

    client.delete(f"/folders/delete/{other.id}")

    assert client.session["contacts_folder"] == folder.id


def test_a_folder_address_that_is_not_a_number_is_not_found(client):
    response = client.delete("/folders/delete/abc")

    assert response.status_code == 404
