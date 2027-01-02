from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Refuse production startup with the default admin password."

    def handle(self, *args, **options):
        if settings.PRODUCTION:
            user = get_user_model().objects.filter(username="admin", is_active=True).first()
            if user and user.check_password("admin"):
                raise CommandError("Change the default admin password and revoke existing tokens.")
