import json, logging, time, urllib.request
from datetime import timedelta
from pathlib import Path
from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone
from . import backup
from .models import Audit, Node, Throttle, Upload
from .util import set_setting

log = logging.getLogger("clouddrive")


def version():
    return (Path(__file__).resolve().parents[2] / "VERSION").read_text().strip()


def check_update():
    url = f"https://api.github.com/repos/{settings.CD['update_repo']}/releases/latest"
    result = {"current": version(), "latest": None, "checked": time.time(), "error": None}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "clouddrive"}), timeout=10) as r:
            result["latest"] = json.load(r)["tag_name"].lstrip("v")
    except (OSError, KeyError, ValueError) as e:
        result["error"] = f"Could not check for updates: {e}"[:200]
    set_setting("update_status", result)
    return result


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
