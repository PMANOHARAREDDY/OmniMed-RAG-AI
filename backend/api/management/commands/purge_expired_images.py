"""Django management command to securely purge expired uploaded images."""
from __future__ import annotations

from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from api.models import ImageRecord
from api.security import secure_delete_file


class Command(BaseCommand):
    help = "Retention policy enforcement: securely deletes uploaded images past expiry."

    def handle(self, *args, **options) -> None:
        now = datetime.now(timezone.utc)
        removed = 0
        expired = ImageRecord.objects.filter(
            deleted_at__isnull=True, retention_expires_at__isnull=False
        )
        for img in expired:
            exp = img.retention_expires_at
            if exp and exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp and exp <= now:
                secure_delete_file(img.file_path)
                img.deleted_at = now
                img.review_status = "expired_deleted"
                img.save(update_fields=["deleted_at", "review_status"])
                removed += 1
        self.stdout.write(self.style.SUCCESS(f"Purged {removed} expired image(s)."))
