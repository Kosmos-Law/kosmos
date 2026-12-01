from django.urls import path

from apps.contacts.relationships import views as relationships
from apps.contacts.views import (
    add,
    add_intake,
    assign,
    assign_store,
    delete,
    detail_tab,
    edit,
    filter_list,
    index,
    list_region,
    panel,
    remove_store,
    results,
    select,
    toggle_google_sync,
    vcard,
)

app_name = "contacts"

urlpatterns = [
    path("contacts/", index, name="index"),
    path("contacts/<int:contact_id>", select, name="select"),
    path("contacts/<int:contact_id>/panel", panel, name="panel"),
    path("contacts/list", list_region, name="list"),
    path("contacts/results", results, name="results"),
    path("contacts/<int:contact_id>/vcard", vcard, name="vcard"),
    path("contacts/filter", filter_list, name="filter"),
    path("contacts/add", add, name="add"),
    path("contacts/<int:id>/edit", edit, name="edit"),
    path("contacts/<int:id>/delete", delete, name="delete"),
    path("contacts/<int:id>/assign", assign, name="assign"),
    path("contacts/<int:id>/assign/store", assign_store, name="assign-store"),
    path("contacts/remove/store", remove_store, name="remove-store"),
    path("contacts/<int:id>/add_intake", add_intake, name="add-intake"),
    path(
        "contacts/<int:id>/toggle_google_sync",
        toggle_google_sync,
        name="toggle-google-sync",
    ),
    path("contacts/<int:contact_id>/details", detail_tab, name="detail-details"),
    path("contacts/<int:contact_id>/matters", detail_tab, name="detail-matters"),
    path("contacts/<int:contact_id>/trust", detail_tab, name="detail-trust"),
    path("contacts/<int:contact_id>/intake", detail_tab, name="detail-intake"),
    path(
        "contacts/<int:contact_id>/related",
        detail_tab,
        name="detail-related",
    ),
    path(
        "contacts/<int:contact_id>/relationships/table",
        relationships.table,
        name="relationship-table",
    ),
    path(
        "contacts/<int:contact_id>/relationships/add",
        relationships.add,
        name="add-relationship",
    ),
    path(
        "contacts/<int:contact_id>/relationships/<int:id>/edit",
        relationships.edit,
        name="edit-relationship",
    ),
    path(
        "contacts/<int:contact_id>/relationships/<int:id>/delete",
        relationships.delete,
        name="delete-relationship",
    ),
]
