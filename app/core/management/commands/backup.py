from django.core.management.base import BaseCommand
from core import backup


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--db-only", action="store_true")
        parser.add_argument("--list", action="store_true")

    def handle(self, *args, db_only, **options):
        if options["list"]:
            for b in backup.list_backups():
                self.stdout.write(f"{b['name']}\t{b['size']} bytes")
            return
        result = backup.create(include_files=not db_only)
        self.stdout.write(f"{backup.backup_dir() / result['name']}")
        if result["missing"]:
            self.stderr.write(f"warning: {result['missing']} file(s) were missing on disk")
