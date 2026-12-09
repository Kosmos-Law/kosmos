from django.urls import path

from apps.contacts import bulk

# Import subfolder views
from apps.contacts.details import views as details
from apps.contacts.intake import views as intake
from apps.contacts.matters import views as matters
from apps.contacts.referrals import views as referrals
from apps.contacts.relationships import views as relationships
from apps.contacts.trust import views as trust
from apps.contacts.views import (  # go_to_contact,
    add,
    add_intake,
    assign,
    assign_store,
    delete,
    edit,
    index,
    remove,
    remove_store,
    select,
    toggle_google_sync,
)

app_name = "contacts"

urlpatterns = [
    path("contacts/", index, name="index"),
    path("contacts/<int:contact_id>", select, name="select"),
    path("contacts/add", add, name="add"),
    # Bulk actions: ticking names, then what is done to them all
    path("contacts/bulk/toggle/<int:contact_id>", bulk.toggle, name="bulk-toggle"),
    path("contacts/bulk/range", bulk.select_range, name="bulk-range"),
    path("contacts/bulk/all", bulk.select_all, name="bulk-all"),
    path("contacts/bulk/clear", bulk.clear, name="bulk-clear"),
    path("contacts/bulk/move", bulk.move, name="bulk-move"),
    path("contacts/bulk/intake-status", bulk.intake_status, name="bulk-intake-status"),
    path("contacts/bulk/delete", bulk.delete, name="bulk-delete"),
    path("contacts/<int:id>/edit", edit, name="edit"),
    path("contacts/<int:id>/delete", delete, name="delete"),
    path("contacts/<int:id>/assign", assign, name="assign"),
    path("contacts/<int:id>/assign/store", assign_store, name="assign-store"),
    path("contacts/<int:id>/remove", remove, name="remove"),
    path("contacts/remove/store", remove_store, name="remove-store"),
    path("contacts/<int:id>/add_intake", add_intake, name="add-intake"),
    path(
        "contacts/<int:id>/toggle_google_sync",
        toggle_google_sync,
        name="toggle-google-sync",
    ),
    path("contacts/<int:contact_id>/details", details.index, name="detail-details"),
    path("contacts/<int:contact_id>/matters", matters.index, name="detail-matters"),
    path("contacts/<int:contact_id>/trust", trust.index, name="detail-trust"),
    path("contacts/<int:contact_id>/intake", intake.index, name="detail-intake"),
    path(
        "contacts/<int:contact_id>/referrals",
        referrals.index,
        name="detail-referrals",
    ),
    path(
        "contacts/<int:contact_id>/related",
        relationships.index,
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
