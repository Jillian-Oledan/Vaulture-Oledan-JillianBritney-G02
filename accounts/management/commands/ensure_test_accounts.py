import json

from django.core.management.base import BaseCommand

from accounts.crypto import encrypt_entry
from accounts.models import User, VaultEntry

TEST_PASSWORD = "VaultDemo-2026!"
ACCOUNTS = [  # username, email, role, first, last
    ("admin1", "admin1@example.com", User.ADMIN, "Ana", "Admin"),
    ("customer1", "customer1@example.com", User.CUSTOMER, "Carla", "Customer"),
    ("customer2", "customer2@example.com", User.CUSTOMER, "Carlo", "Customer"),
]
DEMO = [  # title, type, username, password, url, notes
    ("Demo Email", "login", "demo@example.com", "Demo-Pass-123!", "https://mail.example.com", ""),
    ("Demo Wi-Fi note", "note", "", "", "", "Demo note: router password is on the fridge."),
]


class Command(BaseCommand):
    help = "Create/repair admin1, customer1, customer2 with the documented test password."

    def handle(self, *args, **options):
        for username, email, role, first, last in ACCOUNTS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"email": email, "role": role, "first_name": first, "last_name": last})
            user.email, user.role, user.is_staff = email, role, role == User.ADMIN
            user.set_password(TEST_PASSWORD)
            user.save()
            if role == User.CUSTOMER:
                if not user.verify_master_key(TEST_PASSWORD):
                    user.vault_entries.all().delete()
                    user.set_master_key_material(TEST_PASSWORD)
                if username == "customer1" and not user.vault_entries.exists():
                    dek = user.unlock(TEST_PASSWORD)
                    for title, etype, u, p, url, notes in DEMO:
                        VaultEntry.objects.create(user=user, title=title, entry_type=etype,
                            encrypted_data=encrypt_entry(dek, json.dumps(
                                {"username": u, "password": p, "url": url, "notes": notes})))
            self.stdout.write(("created " if created else "reset   ") + f"{username} ({role})")