from pathlib import Path
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connections
from core import backup


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("file")

    def handle(self, file, **options):
        path = Path(file)
        if not path.exists():
            path = backup.backup_dir() / file
        connections.close_all()
        count = backup.restore(path)
        call_command("migrate", verbosity=0)
        self.stdout.write(f"Restored and verified {count} item(s) from {path.name}.")
