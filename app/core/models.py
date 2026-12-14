import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models

GB = 1024 ** 3
MAX_QUOTA = 60 * GB


class User(AbstractUser):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120)
    quota_bytes = models.BigIntegerField(default=GB)
    question1 = models.CharField(max_length=200, blank=True)
    question2 = models.CharField(max_length=200, blank=True)
    answer1_hash = models.CharField(max_length=200, blank=True)
    answer2_hash = models.CharField(max_length=200, blank=True)
    recovery_codes = models.JSONField(default=list)
    must_change_password = models.BooleanField(default=False)
    last_seen = models.DateTimeField(null=True)


class Consent(models.Model):
    user = models.ForeignKey(User, models.CASCADE)
    policy = models.CharField(max_length=20)
    version = models.CharField(max_length=20)
    accepted_at = models.DateTimeField(auto_now_add=True)


class Node(models.Model):
    """A file or folder. File content lives in an immutable blob on disk."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    owner = models.ForeignKey(User, models.CASCADE, related_name="nodes")
    parent = models.ForeignKey("self", models.CASCADE, null=True, related_name="children")
    name = models.CharField(max_length=255)
    is_dir = models.BooleanField(default=False)
    blob = models.CharField(max_length=40, blank=True)
    size = models.BigIntegerField(default=0)
    mime = models.CharField(max_length=120, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    starred = models.BooleanField(default=False)
    trashed_at = models.DateTimeField(null=True)
    trash_root = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)


class Upload(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    owner = models.ForeignKey(User, models.CASCADE, related_name="+")  # quota charged here
    uploader = models.ForeignKey(User, models.CASCADE, related_name="+")
    parent = models.ForeignKey(Node, models.CASCADE, null=True)
    name = models.CharField(max_length=255)
    size = models.BigIntegerField()
    stamp = models.CharField(max_length=30, blank=True)  # client modification time, for safe resume
    received = models.BigIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)


class Share(models.Model):
    node = models.ForeignKey(Node, models.CASCADE, related_name="shares")
    user = models.ForeignKey(User, models.CASCADE, related_name="shared_with_me")
    perms = models.JSONField(default=list)
    expires = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["node", "user"], name="one_share_per_user")]


class Link(models.Model):
    node = models.ForeignKey(Node, models.CASCADE, related_name="links")
    token_hash = models.CharField(max_length=64, unique=True)
    password_hash = models.CharField(max_length=200, blank=True)
    allow_download = models.BooleanField(default=True)
    expires = models.DateTimeField(null=True)
    max_downloads = models.IntegerField(null=True, blank=True)
    revoked = models.BooleanField(default=False)
    hits = models.IntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)


class Ticket(models.Model):
    user = models.ForeignKey(User, models.CASCADE)
    category = models.CharField(max_length=30)
    subject = models.CharField(max_length=200)
    status = models.CharField(max_length=20, default="open")
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)


class Message(models.Model):
    ticket = models.ForeignKey(Ticket, models.CASCADE, related_name="messages")
    author = models.CharField(max_length=10)  # user | admin | ai
    body = models.TextField()
    attachment = models.CharField(max_length=40, blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    created = models.DateTimeField(auto_now_add=True)


class Article(models.Model):
    """Knowledge article proposed from a resolved ticket; used by AI only once approved."""
    title = models.CharField(max_length=200)
    body = models.TextField()
    approved = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)


class Audit(models.Model):
    actor = models.CharField(max_length=150)
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=300, blank=True)
    ip = models.CharField(max_length=45, blank=True)
    security = models.BooleanField(default=False)
    at = models.DateTimeField(auto_now_add=True)


class Throttle(models.Model):
    key = models.CharField(max_length=200, unique=True)
    count = models.IntegerField(default=0)
    reset_at = models.DateTimeField()


class Setting(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.JSONField()
