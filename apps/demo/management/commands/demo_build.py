from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.demo import sandbox
from apps.demo.seed import seed


class Command(BaseCommand):
    help = (
        "Demo mode: bring the home database's schema up to date, rebuild the "
        "seeded template from it, and drop the sandboxes cloned from the old "
        "one when the schema changed. Run at deploy and nightly, so the "
        "seed's dates stay around today."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--drop-sandboxes",
            action="store_true",
            help="Drop every live sandbox even if no migration ran.",
        )

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("DEMO_MODE is off.")
        from django.db.migrations.executor import MigrationExecutor

        executor = MigrationExecutor(connection)
        pending = bool(executor.migration_plan(executor.loader.graph.leaf_nodes()))
        call_command("migrate", interactive=False, verbosity=0)
        call_command("createcachetable", verbosity=0)
        call_command("installwatson", verbosity=0)

        home = settings.DATABASES["default"]["NAME"]
        template = settings.DEMO_TEMPLATE_DB
        building = f"{template}_building"
        # Built beside the template and swapped in, so a visitor arriving
        # mid-build is still cloned the old one.
        connection.close()
        with sandbox.maintenance() as cursor:
            sandbox.drop_database(cursor, building)
            sandbox.clone(cursor, building, home)
        with sandbox.using_database(building):
            seed()
            call_command("buildwatson", verbosity=0)
        with sandbox.maintenance() as cursor:
            sandbox.drop_database(cursor, template)
            cursor.execute(f'ALTER DATABASE "{building}" RENAME TO "{template}"')

        dropped = 0
        if pending or options["drop_sandboxes"]:
            dropped = sandbox.reap(everything=True)
        self.stdout.write(
            self.style.SUCCESS(
                f"Built {template}"
                + (f"; dropped {dropped} sandbox(es)." if dropped else ".")
            )
        )
