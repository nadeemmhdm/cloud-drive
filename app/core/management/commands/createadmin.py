import getpass
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand
from core.models import User


class Command(BaseCommand):
    help = "Create an administrator, or reset an existing administrator's password."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--email", default="")

    def handle(self, username, email, **options):
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Confirm password: "):
            raise SystemExit("Passwords do not match.")
        user = User.objects.filter(username__iexact=username).first() or User(username=username, full_name=username)
        user.email = email or user.email or f"{username}@clouddrive.local"
        validate_password(password, user)
        user.set_password(password)
        user.is_staff = user.is_active = True
        user.save()
        self.stdout.write("Administrator saved.")
