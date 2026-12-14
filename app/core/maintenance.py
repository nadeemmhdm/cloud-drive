import json, logging, time, urllib.error, urllib.request
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone
from . import backup
from .models import Audit, Node, Throttle, Upload
from .util import get_setting, set_setting

log = logging.getLogger("clouddrive")
UPDATE_GRACE_HOURS = 24
UPDATE_GRACE_SECONDS = UPDATE_GRACE_HOURS * 3600


def version():
    return (Path(__file__).resolve().parents[2] / "VERSION").read_text().strip()


def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v).strip().lstrip("v").split("-")[0].split("."))
    except (ValueError, AttributeError):
        return None


def is_newer(latest, current):
    lt, ct = version_tuple(latest), version_tuple(current)
    return lt is not None and ct is not None and lt > ct


def update_state(now=None):
    """Return live update status and 24-hour grace period state without network I/O."""
    now = time.time() if now is None else now
    cur = version()
    st = get_setting("update_status") or {}
    latest = st.get("latest")
    available = bool(latest and is_newer(latest, cur))
    first_seen = st.get("first_seen") if available else None
    if available and not isinstance(first_seen, (int, float)):
        first_seen = None
    deadline = (first_seen + UPDATE_GRACE_SECONDS) if first_seen is not None else None
    remaining = max(0, int(deadline - now)) if deadline is not None else None
    enforce = bool(settings.CD.get("enforce_update_grace", True))
    expired = bool(available and enforce and deadline is not None and now >= deadline)
    return {
        "current": cur,
        "latest": latest,
        "available": available,
        "first_seen": first_seen,
        "deadline": deadline,
        "remaining_seconds": remaining,
        "grace_hours": UPDATE_GRACE_HOURS,
        "expired": expired,
        "enforce_update": enforce,
        "release_url": st.get("release_url"),
        "release_name": st.get("release_name"),
        "release_notes": st.get("release_notes"),
        "published_at": st.get("published_at"),
        "checked": st.get("checked"),
        "error": st.get("error"),
    }


def check_update():
    cur = version()
    now = time.time()
    prev = get_setting("update_status") or {}
    repo = settings.CD["update_repo"]
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    result = dict(prev)
    result.update({"current": cur, "checked": now, "error": None})
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "clouddrive", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
        latest = str(data["tag_name"]).strip().lstrip("v")
        result["latest"] = latest
        result["release_url"] = data.get("html_url")
        result["release_name"] = data.get("name") or f"v{latest}"
        result["release_notes"] = (data.get("body") or "").strip()[:500]
        result["published_at"] = data.get("published_at")
        if is_newer(latest, cur):
            # Preserve the first timestamp this server observed this newer release so re-checks never reset the 24h clock.
            if prev.get("latest") != latest or not isinstance(prev.get("first_seen"), (int, float)):
                result["first_seen"] = now
        else:
            result["first_seen"] = None
    except urllib.error.HTTPError as e:
        if e.code == 404:
            result["error"] = "No releases published yet."
        else:
            result["error"] = f"Could not check for updates: HTTP {e.code}"[:200]
    except (OSError, KeyError, ValueError) as e:
        # Preserve any previously detected update and its first_seen deadline when offline.
        result["error"] = f"Could not check for updates: {e}"[:200]
    set_setting("update_status", result)
    return update_state(now=now)


def run():
    from .files_api import purge
    now = timezone.now()
    tmp = Path(settings.DATA_DIR) / "tmp"
    for up in Upload.objects.filter(created__lt=now - timedelta(days=2)):
        (tmp / up.pk.hex).unlink(missing_ok=True)
        up.delete()
    for p in tmp.iterdir():
        if p.is_file() and time.time() - p.stat().st_mtime > 3 * 86400:
            p.unlink(missing_ok=True)
    cutoff = now - timedelta(days=int(settings.CD["trash_days"]))
    for node in list(Node.objects.filter(trash_root=True, trashed_at__lt=cutoff)):
        if Node.objects.filter(pk=node.pk).exists():
            purge(node)
    if not (Path(settings.DATA_DIR) / "backup.lock").exists():
        used = set(Node.objects.exclude(blob="").values_list("blob", flat=True))
        for p in (Path(settings.DATA_DIR) / "files").glob("*/*"):
            if p.name not in used and time.time() - p.stat().st_mtime > 86400:
                p.unlink(missing_ok=True)
    SessionStore.clear_expired()
    Throttle.objects.filter(reset_at__lt=now).delete()
    Audit.objects.filter(at__lt=now - timedelta(days=180)).delete()
    hours = float(settings.CD["backup_interval_hours"])
    if hours > 0:
        latest = max((b["created"] for b in backup.list_backups() if not b["name"].endswith("-db.tar")), default=0)
        if time.time() - latest > hours * 3600:
            try:
                backup.create()
                set_setting("backup_status", {"ok": True, "at": time.time(), "message": "Scheduled backup verified."})
            except Exception as e:  # reported in the admin portal
                log.exception("scheduled backup failed")
                set_setting("backup_status", {"ok": False, "at": time.time(), "message": str(e)[:200]})
    if settings.CD["update_check"]:
        check_update()
