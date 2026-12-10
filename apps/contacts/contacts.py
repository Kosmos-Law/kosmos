from django.core.exceptions import ObjectDoesNotExist

import apps.contacts.google as google
from apps.contacts.access import (
    UNCLASSIFIED,
    can_see_trust,
    matters_for_user,
    relationships_for_user,
    show_referrals_tab,
    sidebar_offers,
    source_kind,
)
from apps.contacts.models import Contact
from apps.folders.folders import sidebar_context
from apps.folders.models import CLIENT_FOLDERS, Folder
from apps.matters.models import Relationship
from apps.trust.models import Transaction
from apps.trust.trust import get_confirmed_client_balance, get_pending_client_balance


def get_list_data(request):

    client_status = request.session.get("contacts_client_status")
    selected_folder_id = request.session.get("contacts_selected_folder_id")

    # Only the lists the sidebar offers this user. Anything else in the
    # session (an older "Nonclient", a typed address, Sources for a user
    # who does not see intakes) would show a list with no entry
    # highlighted, so it is dropped.
    if client_status and not sidebar_offers(request.user, client_status):
        client_status = None
        request.session["contacts_client_status"] = None

    if selected_folder_id:
        try:
            selected_folder = Folder.objects.get(pk=selected_folder_id)
        except Folder.DoesNotExist:
            selected_folder = None
            del request.session["contacts_selected_folder_id"]
    else:
        selected_folder = None

    # if a contact has both a client_status and a folder
    # pull the list of contacts matching the client_status
    # otherwise pull the list of contacts matching the folder
    # if neither value is set, get all contacts without a folder
    kind = source_kind(client_status)
    if kind is not None:
        contacts = Contact.objects.referral_sources()
        if kind:
            contacts = contacts.filter(source_type="" if kind == UNCLASSIFIED else kind)
    elif client_status:
        contacts = Contact.objects.by_client_status(client_status)
    elif selected_folder:
        contacts = Contact.objects.filter(folder_id=selected_folder_id)
    else:
        contacts = Contact.objects.filter(folder_id__isnull=True)

    contacts = list(contacts.select_related("intake").order_by("name"))

    selected_contact = None
    relationships = None
    open_matters = None
    selected_contact_not_found = False

    if request.session.get("selected_contact_id"):
        selected_contact_id = request.session["selected_contact_id"]

        try:
            selected_contact = Contact.objects.get(pk=selected_contact_id)
        except ObjectDoesNotExist:
            selected_contact = None
            selected_contact_not_found = True
            del request.session["selected_contact_id"]

        if selected_contact:
            # One row per matter, not per relationship. A contact is often tied
            # to the same matter more than once — the canonical client always
            # carries a Client-group/Client-role row (Matter._ensure_client_
            # relationship), and a party can hold a second role besides — but
            # these lists show only the matter, so extra rows read as duplicate
            # links with nothing to tell them apart.
            #
            # A user limited to assigned matters sees only those here.
            relationships = {}
            for relationship in relationships_for_user(
                Relationship.objects.filter(contact=selected_contact), request.user
            ).select_related("matter"):
                relationships.setdefault(relationship.matter_id, relationship)

            # Fallback for a client with no Client-role row: matters saved while
            # the Client system group/role were missing skip the mirror, and the
            # matter would otherwise not show here at all. Matter.client stays
            # canonical, so a stand-in relationship represents it.
            for matter in (
                matters_for_user(request.user)
                .filter(client=selected_contact)
                .exclude(id__in=list(relationships))
            ):
                relationships[matter.id] = Relationship(
                    contact=selected_contact, matter=matter
                )

            relationships = list(relationships.values())

            # Group and sort relationships by status
            # Order: Open, Pending, Complete/Closed
            # Within each group, sort by matter name ascending
            open_relationships = sorted(
                [r for r in relationships if r.matter.status == "Open"],
                key=lambda r: r.matter.name,
            )
            pending_relationships = sorted(
                [r for r in relationships if r.matter.status == "Pending"],
                key=lambda r: r.matter.name,
            )
            complete_relationships = sorted(
                [r for r in relationships if r.matter.status in ["Complete", "Closed"]],
                key=lambda r: r.matter.name,
            )

            # Combine in the desired order
            relationships = (
                open_relationships + pending_relationships + complete_relationships
            )

            open_matters = open_relationships

    # The cloud button: shown to a user who has connected their own Google
    # Contacts, lit when they have copied this contact
    google_logged_in = google.is_connected(request.user)
    google_copy = (
        google.copy_for(request.user, selected_contact)
        if google_logged_in and selected_contact
        else None
    )
    google_copied = google_copy is not None
    google_copy_automatic = bool(google_copy and google_copy.automatic)

    # Balances are worked out only for a user who may see them: the Trust tab
    # is theirs alone, and nothing else on the page should carry the numbers.
    show_trust = can_see_trust(request.user)
    trust = False
    confirmed_balance = 0
    pending_balance = 0
    if selected_contact and show_trust:
        if Transaction.objects.filter(contact=selected_contact).exists():
            trust = True
            confirmed_balance = get_confirmed_client_balance(selected_contact.id)
            pending_balance = get_pending_client_balance(selected_contact.id)

    context = {
        "app": "contacts",
        "edit": False,
        "contacts": contacts,
        "selected_contact": selected_contact,
        "selected_contact_not_found": selected_contact_not_found,
        "google_logged_in": google_logged_in,
        "google_copied": google_copied,
        "google_copy_automatic": google_copy_automatic,
        "relationships": relationships,
        "open_matters": open_matters,
        "show_trust": show_trust,
        "trust": trust,
        "confirmed_balance": confirmed_balance,
        "pending_balance": pending_balance,
        "client_folders": CLIENT_FOLDERS,
        "show_referrals": show_referrals_tab(request.user, selected_contact),
    }

    from apps.contacts.bulk import bulk_context

    context |= bulk_context(request, contacts)
    return context | sidebar_context(request, client_status, selected_folder)
