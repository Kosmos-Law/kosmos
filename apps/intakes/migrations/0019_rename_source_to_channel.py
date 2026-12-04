# The intake's Source (Internet, Agent, Attorney ...) is its Channel: how
# the work reached the firm. "Source" now names the contact who referred it
# (Contact.source_type). Renamed, not dropped and re-added, so every
# intake keeps its value.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("intakes", "0018_intakeemailtemplate_historicalintakeemailtemplate"),
    ]

    operations = [
        migrations.RenameField(model_name="intake", old_name="source", new_name="channel"),
        migrations.RenameField(
            model_name="historicalintake", old_name="source", new_name="channel"
        ),
    ]
