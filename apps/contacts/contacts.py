"""The Contacts page: the client lists and folders in a rail, the names
on the one picked (or on a search of every contact), and a panel for the
contact that is open.

The folder and client list are kept in the session, so the names come
back as they were left; a first visit opens on the current clients. The
page and the search are kept too, so a change of page stays on the
search, but a full load clears the search. The open contact is in the
address, /contacts/<id>, not the session.
"""

import re

from django.core.paginator import Paginator
from django.db.models import Count, Q

import apps.contacts.google as google
from apps.contacts.access import (
    CLIENT_LISTS,
    can_see_trust,
    is_client_mirror,
    matters_for_user,
    relationships_for_user,
)
from apps.contacts.models import Contact, status_from_flags
from apps.contacts.relationships.views import get_relationship_rows
from apps.folders.models import Folder
from apps.management.pagination import CustomPaginator
from apps.matters.models import Relationship
from apps.trust.models import Transaction
from apps.trust.trust import get_confirmed_client_balance, get_pending_client_balance

ALL = "all"
UNSORTED = "unsorted"

FOLDER_KEY = "contacts_folder"
CLIENTS_KEY = "contacts_client_status"

# What a first visit opens on: the clients the firm is working for
FIRST_CLIENTS = "Current"


def get_filters(request):
    """The folder ("all", "unsorted" or a contacts Folder) and the client
    list (one of CLIENT_LISTS, or None for everyone) the names are on. A
    first visit is on the current clients. A folder that is gone, or a
    client list the page does not offer, falls back to everything."""
    session = request.session
    if FOLDER_KEY not in session:
        return ALL, FIRST_CLIENTS
    folder = session.get(FOLDER_KEY, ALL)
    if folder not in (ALL, UNSORTED):
        folder = Folder.objects.filter(app="contacts", pk=folder).first()
        if folder is None:
            session[FOLDER_KEY] = ALL
            folder = ALL
    clients = session.get(CLIENTS_KEY)
    if clients not in CLIENT_LISTS:
        clients = None
    return folder, clients


def set_filters(request, folder=ALL, clients=None):
    """Put the table on a folder (ALL, UNSORTED or a folder's id) and a
    client list (or None), from its first page."""
    request.session[FOLDER_KEY] = folder
    request.session[CLIENTS_KEY] = clients if clients in CLIENT_LISTS else None
    request.session[PAGE_KEY] = 1


def search(contacts, query):
    """Contacts matching every word of the query in their name, company or
    email. A query of digits (with any punctuation: "(770) 528-1300") also
    matches a phone, which is stored as bare digits."""
    query = query.strip()
    if not query:
        return contacts
    text = Q()
    for word in query.split():
        text &= (
            Q(name__icontains=word)
            | Q(company__icontains=word)
            | Q(email__icontains=word)
            | Q(email2__icontains=word)
        )
    digits = re.sub(r"\D", "", query)
    if len(digits) >= 3 and not re.search(r"[^\d\s().+-]", query):
        text |= (
            Q(phone1__contains=digits)
            | Q(phone2__contains=digits)
            | Q(phone3__contains=digits)
        )
    return contacts.filter(text)


# The table is paged as the Matters list is (apps/management/pagination.py,
# templates/pagination.html): the page is kept in the session, and a
# change of page re-renders the results (contactsPageChanged). The search
# is kept beside it, so a page of a search stays a page of that search.
PER_PAGE = 40
PAGE_KEY = "contacts_pagination"
PAGE_TRIGGER = "contactsPageChanged"
QUERY_KEY = "contacts_query"


def filtered_contacts(folder, clients, query=""):
    """The contacts the names are on, in their order (by name; the id keeps
    two of the same name in one order from page to page). A search looks
    through every contact, whatever the rail has picked: it is how one is
    found without knowing where it was filed."""
    if query.strip():
        return search(Contact.objects.with_status_flags(), query).order_by("name", "id")
    if clients:
        contacts = Contact.objects.by_client_status(clients)
    else:
        contacts = Contact.objects.with_status_flags()
    if folder == UNSORTED:
        contacts = contacts.filter(folder__isnull=True)
    elif isinstance(folder, Folder):
        contacts = contacts.filter(folder=folder)
    return search(contacts, query).order_by("name", "id")


def with_statuses(rows):
    """Each row's client status, worked out from the annotations
    (Contact.client_status would cost a query a row)."""
    rows = list(rows)
    for row in rows:
        row.list_status = status_from_flags(
            row._has_active,
            row._has_pending,
            row._has_matter,
            has_intake=row.intake_id is not None,
        )
    return rows


def rows_before(contacts, contact):
    """How many rows of the table come before the contact's."""
    return contacts.filter(
        Q(name__lt=contact.name) | Q(name=contact.name, id__lt=contact.id)
    ).count()


def folder_choices():
    """The contacts folders, by name, each with its number of contacts."""
    return (
        Folder.objects.filter(app="contacts")
        .annotate(count=Count("contact"))
        .order_by("name")
    )


def set_query(request, query):
    """A new search: kept for its pages, and back to its first."""
    request.session[QUERY_KEY] = query.strip()
    request.session[PAGE_KEY] = 1


def list_context(request, open_contact=None):
    """The toolbar and a page of the table, on the folder, client list and
    search in the session. With a contact open at its address, the page is
    the one its row is on."""
    folder, clients = get_filters(request)
    query = request.session.get(QUERY_KEY, "")
    contacts = filtered_contacts(folder, clients, query)
    if open_contact is not None:
        pages = Paginator(contacts, PER_PAGE, orphans=1).num_pages
        page = rows_before(contacts, open_contact) // PER_PAGE + 1
        request.session[PAGE_KEY] = min(page, pages)
    pagination = CustomPaginator(
        contacts.select_related("folder"),
        per_page=PER_PAGE,
        request=request,
        session_key=PAGE_KEY,
    )
    return {
        "app": "contacts",
        "contacts": with_statuses(pagination.get_object_list()),
        "pagination": pagination,
        "session_key": PAGE_KEY,
        "trigger_key": PAGE_TRIGGER,
        "folders": folder_choices(),
        "client_counts": [
            {
                "status": status,
                "count": Contact.objects.by_client_status(status).count(),
            }
            for status in CLIENT_LISTS
        ],
        "unsorted_count": Contact.objects.filter(folder__isnull=True).count(),
        "all_count": Contact.objects.count(),
        "folder": folder,
        "clients": clients,
        "client_lists": CLIENT_LISTS,
        "query": query,
        "open_contact": open_contact,
    }


def show_contact_in_list(request, contact):
    """Opening a contact the table does not show moves the table to the
    contact's folder (or to everything), so its row is there to see."""
    folder, clients = get_filters(request)
    if filtered_contacts(folder, clients).filter(pk=contact.pk).exists():
        return
    set_filters(request, contact.folder_id or ALL)


def _matter_rows(request, contact):
    """The contact's part in each matter the user can see: one row per role,
    open matters first, then pending, then closed, by name within each.

    The canonical client carries a Client-role row on each of its matters
    (Matter._ensure_client_relationship). A matter saved while that row
    could not be made has none, and stands in with an unsaved one so the
    matter still shows; it has no role and cannot be removed here."""
    rows = list(
        relationships_for_user(
            Relationship.objects.filter(contact=contact), request.user
        ).select_related("matter", "role", "group")
    )
    seen = {row.matter_id for row in rows}
    for matter in (
        matters_for_user(request.user).filter(client=contact).exclude(id__in=seen)
    ):
        rows.append(Relationship(contact=contact, matter=matter))
    # One row per part: the same role twice on a matter (the client's own
    # row and a party row in a role of the same name) would read as a
    # duplicate. The client's own row is the one kept.
    parts = {}
    for row in rows:
        row.removable = bool(row.pk) and not is_client_mirror(row)
        key = (row.matter_id, row.role.name if row.role_id else "Client")
        if key not in parts or not row.removable:
            parts[key] = row
    rows = list(parts.values())
    order = {"Open": 0, "Pending": 1}
    rows.sort(
        key=lambda row: (
            order.get(row.matter.status, 2),
            row.matter.name.lower(),
            row.role.name if row.role_id else "",
        )
    )
    return rows


# The panel's matters are paged as the table is (templates/pagination.html):
# a client with dozens of closed matters would otherwise run the panel
# long. Open matters sort first, so the first page is the live ones. The
# page is kept for the contact it was turned on; another contact starts at
# its first. A change of page reloads the panel (contactMattersChanged).
MATTERS_PER_PAGE = 5
MATTERS_PAGE_KEY = "contact_matters_pagination"
MATTERS_CONTACT_KEY = "contact_matters_contact"
MATTERS_TRIGGER = "contactMattersChanged"


def _matter_pages(request, rows, contact):
    session = request.session
    if session.get(MATTERS_CONTACT_KEY) != contact.id:
        session[MATTERS_CONTACT_KEY] = contact.id
        session[MATTERS_PAGE_KEY] = 1
    return CustomPaginator(
        rows, per_page=MATTERS_PER_PAGE, request=request, session_key=MATTERS_PAGE_KEY
    )


def contact_context(request, contact):
    """What the panel shows for one contact."""
    # The cloud action: shown to a user who has connected their own Google
    # Contacts, lit when they have copied this contact
    google_logged_in = google.is_connected(request.user)
    google_copy = google.copy_for(request.user, contact) if google_logged_in else None

    # Balances are worked out only for a user who may see them, and only
    # for a contact with trust activity.
    trust = can_see_trust(request.user) and (
        Transaction.objects.filter(contact=contact).exists()
    )

    phones = [
        (number, label or "Phone")
        for number, label in (
            (contact.phone1, contact.phone1_label),
            (contact.phone2, contact.phone2_label),
            (contact.phone3, contact.phone3_label),
        )
        if number
    ]
    emails = [email for email in (contact.email, contact.email2) if email]
    website = contact.website or ""
    # Stored as typed ("www.example.com"): without a scheme the link would
    # be relative to Kosmos
    website_url = (
        website if re.match(r"(?i)https?://", website) else f"https://{website}"
    )

    matter_pages = _matter_pages(request, _matter_rows(request, contact), contact)

    return {
        "contact": contact,
        "phones": phones,
        "emails": emails,
        "website_url": website_url if website else "",
        "client_status": contact.client_status,
        "matter_rows": matter_pages.get_object_list(),
        "matter_count": matter_pages.count,
        # Named apart from the table's own pagination, which the full page
        # carries in the same context
        "matter_pages": matter_pages,
        "matters_page_key": MATTERS_PAGE_KEY,
        "matters_trigger": MATTERS_TRIGGER,
        "relationship_rows": get_relationship_rows(contact),
        "google_logged_in": google_logged_in,
        "google_copied": google_copy is not None,
        "google_copy_automatic": bool(google_copy and google_copy.automatic),
        "trust": trust,
        "confirmed_balance": (get_confirmed_client_balance(contact.id) if trust else 0),
        "pending_balance": get_pending_client_balance(contact.id) if trust else 0,
    }
