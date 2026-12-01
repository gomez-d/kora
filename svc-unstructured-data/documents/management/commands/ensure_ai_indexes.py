
from django.core.management.base import BaseCommand, CommandError
from pymongo.errors import PyMongoError

from documents.database import ensure_ai_processing_indexes


class Command(BaseCommand):
    """
    Ensure MongoDB indexes exist for AI processing requests.
    """

    help = "Create unique indexes for AI processing requests."

    def handle(self, *args, **options):
        try:
            ensure_ai_processing_indexes()

        except PyMongoError as exc:
            raise CommandError(
                "Failed to initialize AI processing indexes."
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                "AI processing indexes initialized successfully."
            )
        )
