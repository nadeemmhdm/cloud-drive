import functools, hashlib, json, os, shutil, unicodedata
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.utils import timezone
from .models import GB, Audit, Node, Setting, Throttle, Upload, User


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def api(*methods, auth=True, admin=False):
    def deco(fn):
        @functools.wraps(fn)
        def view(request, *args, **kw):
            if request.method not in methods:
                raise ApiError("Method not allowed.", 405)
            if auth or admin:
                u = request.user
                if not u.is_authenticated:
                    raise ApiError("Please sign in.", 401)
                if u.must_change_password and request.path != "/api/auth/password":
                    raise ApiError("You must change your password first.", 403)
            if admin and not request.user.is_staff:
                raise ApiError("Administrator access required.", 403)
            out = fn(request, *args, **kw)
            return JsonResponse(out) if isinstance(out, dict) else out
        return view
    return deco


def body(request):
    data = json.loads(request.body or b"{}")
    if not isinstance(data, dict):
        raise ApiError("Invalid request.")
    return data


def audit(request, action, detail="", security=False, actor=None):
    Audit.objects.create(
        actor=actor or (request.user.username if request and request.user.is_authenticated else "anonymous"),
        action=action, detail=str(detail)[:300], security=security,
        ip=request.META.get("REMOTE_ADDR", "")[:45] if request else "")


def throttle(key, limit=5, window=900):
    """Counts an attempt and raises once `limit` is exceeded within `window` seconds."""
    now = timezone.now()
    with transaction.atomic():
        t, _ = Throttle.objects.get_or_create(key=key[:200], defaults={"reset_at": now + timedelta(seconds=window)})
        if t.reset_at <= now:
            t.count, t.reset_at = 0, now + timedelta(seconds=window)
        t.count += 1
        t.save()
    if t.count > limit:
        raise ApiError("Too many attempts. Please wait a few minutes and try again.", 429)


def clear_throttle(key):
    Throttle.objects.filter(key=key[:200]).delete()


def get_setting(key, default=None):
    row = Setting.objects.filter(key=key).first()
    return row.value if row else default


def set_setting(key, value):
    Setting.objects.update_or_create(key=key, defaults={"value": value})


MB = 1024 ** 2
DEFAULT_MAX_FILE_MB = 5120  # 5 GB per file unless the administrator changes it; 0 means no limit


def max_file_bytes():
    """Largest single file a person may upload. 0 means no limit other than the storage quota."""
    try:
        return max(0, int(get_setting("max_file_mb", DEFAULT_MAX_FILE_MB))) * MB
    except (TypeError, ValueError):
        return DEFAULT_MAX_FILE_MB * MB


def human_size(n):
    n, i = float(n), 0
    while n >= 1024 and i < 4:
        n, i = n / 1024, i + 1
    return f"{n:.0f} {'B KB MB GB TB'.split()[i]}" if n == int(n) else f"{n:.1f} {'B KB MB GB TB'.split()[i]}"


def clean_name(name):
    name = unicodedata.normalize("NFC", str(name or "")).strip()
    if not name or name in (".", "..") or len(name) > 255 or any(c in "/\\" or ord(c) < 32 or ord(c) == 127 for c in name):
        raise ApiError("That name is not allowed.")
    return name


def blob_path(blob) -> Path:
    if not blob or not blob.isalnum():
        raise ApiError("File content is missing.", 404)
    return Path(settings.DATA_DIR) / "files" / blob[:2] / blob


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def disk():
    d = shutil.disk_usage(settings.DATA_DIR)
    reserve = settings.CD["reserve_gb"]
    reserve = int(reserve * GB) if reserve is not None else min(max(2 * GB, d.total // 10), d.total // 4)
    return {"total": d.total, "used": d.used, "free": d.free, "reserve": reserve, "budget": max(0, d.total - reserve)}


def allocated(exclude=None):
    qs = User.objects.exclude(pk=exclude) if exclude else User.objects.all()
    return qs.aggregate(s=Sum("quota_bytes"))["s"] or 0


def usage(user):
    return Node.objects.filter(owner=user, is_dir=False).aggregate(s=Sum("size"))["s"] or 0


def require_space(owner, size):
    """Quota + physical space check. Call inside transaction.atomic()."""
    pending = Upload.objects.filter(owner=owner).aggregate(s=Sum("size"))["s"] or 0
    if usage(owner) + pending + size > owner.quota_bytes:
        raise ApiError("Not enough space in the storage quota.", 413)
    d = disk()
    if d["free"] - size < d["reserve"] // 2:
        raise ApiError("The server disk is almost full.", 507)


def remove_blobs(blobs):
    """Unlink content after the surrounding transaction commits (a rollback must not lose files).
    Deferred to housekeeping while a backup is running."""
    blobs = [b for b in blobs if b]

    def unlink():
        if (Path(settings.DATA_DIR) / "backup.lock").exists():
            return
        for b in blobs:
            if not Node.objects.filter(blob=b).exists():
                try:
                    os.unlink(blob_path(b))
                except FileNotFoundError:
                    pass

    transaction.on_commit(unlink)
