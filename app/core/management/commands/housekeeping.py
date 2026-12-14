from django.core.management.base import BaseCommand
from core import maintenance


class Command(BaseCommand):
    help = "Expire old uploads and trash, remove orphaned content, run scheduled backups."

    def handle(self, *args, **options):
        maintenance.run()
