from django.db.models import Count
from django.shortcuts import get_object_or_404

from apps.contacts.access import (
    CLIENT_LISTS,
    SOURCES_LIST,
    UNCLASSIFIED,
    source_kind,
)
from apps.contacts.models import SOURCE_TYPES, Contact
from apps.folders.models import Folder
from apps.intakes.access import can_see_intakes


def sidebar_context(request, client_status, selected_folder):
    """The Contacts sidebar: its three tabs (Folders, Clients, Sources)
    and the tab open on load, the one holding the list the middle column
    shows (Folders when it is a folder or Unsorted). Every entry carries
    how many contacts its list holds."""
    if client_status in CLIENT_LISTS:
        tab = "clients"
    elif source_kind(client_status) is not None:
        tab = "sources"
    else:
        tab = "folders"

    context = {
        "folders": Folder.objects.filter(app="contacts")
        .annotate(contact_count=Count("contact"))
        .order_by("name"),
        "unsorted_count": Contact.objects.filter(folder__isnull=True).count(),
        "client_status": client_status,
        "selected_folder": selected_folder,
        "can_see_intakes": can_see_intakes(request.user),
        "sidebar_tab": tab,
        "client_lists": [
            (status, Contact.objects.by_client_status(status).count())
            for status in CLIENT_LISTS
        ],
    }
    if context["can_see_intakes"]:
        counts = dict(
            Contact.objects.referral_sources()
            .values_list("source_type")
            .annotate(n=Count("id"))
        )
        context["sources_all"] = SOURCES_LIST
        context["sources_total"] = sum(counts.values())
        context["source_kinds"] = [
            (f"{SOURCES_LIST}-{value}", label, counts.get(value, 0))
            for value, label in SOURCE_TYPES
        ]
        if counts.get(""):
            context["source_kinds"].append(
                (f"{SOURCES_LIST}-{UNCLASSIFIED}", "Unclassified", counts[""])
            )
    return context


def get_list_data(request):
    client_status = request.session.get("contacts_client_status")
    selected_folder_id = request.session.get("contacts_selected_folder_id")

    if selected_folder_id:
        selected_folder = get_object_or_404(Folder, pk=selected_folder_id)
    else:
        selected_folder = None

    return {"app": "contacts"} | sidebar_context(
        request, client_status, selected_folder
    )
