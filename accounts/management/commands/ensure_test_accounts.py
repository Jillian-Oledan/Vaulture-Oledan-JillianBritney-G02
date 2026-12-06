from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

TEST_PASSWORD = "Vaulture2026!"
ACCOUNTS = [
    ("reviewer1@example.com", "REVIEWER", "Rina", "Reviewer"),
    ("reviewer2@example.com", "REVIEWER", "Ramon", "Reviewer"),
    ("citizen1@example.com", "CITIZEN", "Carla", "Citizen"),
]


class Command(BaseCommand):
    help = "Create/reset reviewer1, reviewer2 and citizen1 with the documented test password."

    def handle(self, *args, **options):
        User = get_user_model()
        for email, role, first, last in ACCOUNTS:
            username = email.split("@")[0]
            user, created = User.objects.get_or_create(
                email=email, defaults={"username": username, "role": role, "first_name": first, "last_name": last})
            user.role = role
            user.set_password(TEST_PASSWORD)
            user.save()
            self.stdout.write(("created " if created else "reset   ") + f"{email} ({role})")