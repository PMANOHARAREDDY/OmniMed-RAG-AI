"""Create or promote an OmniMed-RAG admin user (no hardcoded passwords)."""
from __future__ import annotations

import getpass

from django.core.management.base import BaseCommand, CommandError

from api.models import User
from api.security import hash_password


class Command(BaseCommand):
    help = "Creates or promotes an OmniMed-RAG admin account in api.models.User."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--email", required=True, help="Admin email address")
        parser.add_argument("--name", default="OmniMed Admin", help="Display name")
        parser.add_argument(
            "--password",
            default=None,
            help="Password (omit to enter interactively; minimum 8 characters)",
        )

    def handle(self, *args, **options) -> None:
        email = options["email"].strip().lower()
        name = options["name"].strip()
        password = options["password"]

        if password is None:
            password = getpass.getpass("Admin password (min 8 chars): ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                raise CommandError("Passwords do not match.")

        if len(password) < 8:
            raise CommandError("Password must be at least 8 characters.")

        user, created = User.objects.update_or_create(
            email=email,
            defaults={
                "name": name,
                "password_hash": hash_password(password),
                "role": "admin",
            },
        )
        action = "Created" if created else "Promoted/updated"
        self.stdout.write(self.style.SUCCESS(f"{action} admin user: {user.email} ({user.id})"))
