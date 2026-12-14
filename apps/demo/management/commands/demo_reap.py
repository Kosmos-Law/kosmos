from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.demo import sandbox


class Command(BaseCommand):
    help = (
        "Demo mode: drop the sandboxes that have sat idle or lived too long. "
        "Run every few minutes (a new visitor also reaps on arrival)."
    )

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("DEMO_MODE is off.")
        dropped = sandbox.reap()
        self.stdout.write(f"Dropped {dropped}; {sandbox.count()} live.")
