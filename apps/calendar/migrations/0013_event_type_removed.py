# The event's Type (Zoom, Virtual, Phone, In-person) was removed on
# 2026-12-18: Location and Meeting link say where and how an event is
# held: see docs/decisions/2026-12-18-event-type-removed.md. An event
# whose type was all it said of the where (no location, no meeting link)
# keeps the word as its Location; the column is then dropped.

from django.db import migrations
from django.db.models import Q


def keep_type_as_location(apps, schema_editor):
    Event = apps.get_model("calendar", "Event")
    lone = (
        Event.objects.exclude(event_type__isnull=True)
        .exclude(event_type="")
        .filter(Q(location__isnull=True) | Q(location=""))
        .filter(meeting_url="")
    )
    for event in lone:
        event.location = event.event_type
        event.save(update_fields=["location"])


class Migration(migrations.Migration):
    dependencies = [
        ("calendar", "0012_google_sync_removed"),
    ]

    operations = [
        migrations.RunPython(keep_type_as_location, migrations.RunPython.noop),
        migrations.RemoveField(model_name="event", name="event_type"),
        migrations.RemoveField(model_name="historicalevent", name="event_type"),
    ]
