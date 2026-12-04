from django.apps import AppConfig


class IntakesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.intakes"

    def ready(self):
        # An intake's referral follows it to the matter it becomes
        from apps.intakes import referrals  # noqa: F401
