import os, platform, secrets, shutil, socket, time
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.utils import timezone
from . import ai, backup, maintenance, qr
from .auth_api import new_user, revoke_sessions
from .models import GB, MAX_QUOTA, Article, Audit, Link, Node, Upload, User
from .share_api import link_data
from .util import DEFAULT_MAX_FILE_MB, ApiError, allocated, api, audit, body, disk, get_setting, set_setting, usage

STARTED = time.time()


def meminfo():
    try:
        with open("/proc/meminfo") as f:
            m = {k: int(v.split()[0]) * 1024 for k, v in (line.split(":", 1) for line in f)}
        return {"total": m["MemTotal"], "available": m["MemAvailable"]}
    except (OSError, KeyError, ValueError):
        return None  # shown as "unavailable"; never estimated


def lan_url(request=None):
    port = int(settings.CD.get("port", 8080))
    scheme = "https" if settings.CD.get("https") else "http"
    ip = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        pass
    if ip and not ip.startswith("127."):
        return f"{scheme}://{ip}:{port}"
    if request is not None:
        return request.build_absolute_uri("/")
    return f"{scheme}://{settings.CD.get('hostname', 'localhost')}:{port}"


@api("GET", admin=True)
def stats(request):
    d = disk()
    total_alloc = allocated()
    used = Node.objects.filter(is_dir=False).aggregate(s=Sum("size"))["s"] or 0
    trashed = Node.objects.filter(is_dir=False, trashed_at__isnull=False).aggregate(s=Sum("size"))["s"] or 0
    now = timezone.now()
    day = Audit.objects.filter(at__gt=now - timedelta(days=1))
    return {"disk": d, "allocated": total_alloc, "user_files": used, "unused_allocation": max(0, total_alloc - used),
            "unallocated": max(0, d["budget"] - total_alloc), "trash": trashed,
            "backups": sum(b["size"] for b in backup.list_backups()), "users": User.objects.count(),
            "active_users": User.objects.filter(last_seen__gt=now - timedelta(minutes=5)).count(),
            "uploads_24h": day.filter(action="file.upload").count(), "uploads_running": Upload.objects.count(),
            "cpu_count": os.cpu_count(), "load": os.getloadavg()[0] if hasattr(os, "getloadavg") else None,
            "memory": meminfo(), "platform": f"{platform.system()} {platform.machine()}",
            "uptime": int(time.time() - STARTED), "version": maintenance.version(), "database": "SQLite (ok)",
            "lan_url": lan_url(request),
            "ai": ai.status(), "backup_status": get_setting("backup_status"), "update": maintenance.update_state()}


@api("GET", admin=True)
def qr_code(request):
    target = lan_url(request)
    try:
        data = qr.svg(target, box=5)
    except ValueError as e:
        raise ApiError(str(e), 400)
    r = HttpResponse(data, content_type="image/svg+xml; charset=utf-8")
    r["Cache-Control"] = "private, max-age=300"
    return r


def user_data(u):
    return {"id": u.pk, "username": u.username, "full_name": u.full_name, "email": u.email, "admin": u.is_staff,
            "active": u.is_active, "quota": u.quota_bytes, "used": usage(u),
            "last_seen": u.last_seen.isoformat() if u.last_seen else None}


def check_quota(value, exclude=None):
    try:
        quota = int(float(value) * GB)
    except (ValueError, TypeError, OverflowError):
        raise ApiError("Quota must be between 0 and 60 GB.")
    if not 0 <= quota <= MAX_QUOTA:
        raise ApiError("Quota must be between 0 and 60 GB.")
    if allocated(exclude) + quota > disk()["budget"]:
        raise ApiError("That exceeds the storage budget of this server.", 507)
    return quota


@api("GET", "POST", admin=True)
def users(request):
    if request.method == "POST":
        data = body(request)
        temp = secrets.token_urlsafe(12)
        data["password"] = data["confirm"] = temp
        with transaction.atomic():
            u = new_user(data, quota=check_quota(data.get("quota_gb", 1)), staff=bool(data.get("admin")))
            u.must_change_password = True
            u.save()
        audit(request, "admin.user.created", u.username, security=True)
        return {"user": user_data(u), "temporary_password": temp}
    q = request.GET.get("q", "")
    qs = User.objects.all().order_by("username")
    if q:
        qs = qs.filter(username__icontains=q) | qs.filter(full_name__icontains=q) | qs.filter(email__icontains=q)
    return {"items": [user_data(u) for u in qs[:500]]}


@api("POST", admin=True)
def user(request, user_id):
    data = body(request)
    act = data.get("action")
    with transaction.atomic():
        u = User.objects.filter(pk=user_id).first()
        if not u:
            raise ApiError("User not found.", 404)
        if u == request.user and act in ("block", "reset"):
            raise ApiError("You cannot do that to your own account.")
        result = {}
        if act in ("block", "unblock"):
            u.is_active = act == "unblock"
            if not u.is_active:
                revoke_sessions(u)
        elif act == "quota":
            u.quota_bytes = check_quota(data.get("quota_gb"), exclude=u.pk)
        elif act == "reset":
            temp = secrets.token_urlsafe(12)
            u.set_password(temp)
            u.must_change_password = True
            revoke_sessions(u)
            result["temporary_password"] = temp
        elif act == "revoke":
            result["revoked"] = revoke_sessions(u)
        else:
            raise ApiError("Unknown action.")
        u.save()
    audit(request, f"admin.user.{act}", u.username, security=True)
    return {"user": user_data(u), **result}


@api("GET", admin=True)
def links(request):
    return {"items": [link_data(x) for x in Link.objects.filter(revoked=False).select_related("node__owner")[:500]]}


@api("GET", admin=True)
def logs(request):
    qs = Audit.objects.order_by("-at")
    if request.GET.get("security"):
        qs = qs.filter(security=True)
    return {"items": [{"at": a.at.isoformat(), "actor": a.actor, "action": a.action, "detail": a.detail, "ip": a.ip}
                      for a in qs[:300]]}


@api("GET", "POST", admin=True)
def backups(request):
    if request.method == "POST":
        try:
            result = backup.create()
        except RuntimeError as e:
            raise ApiError(str(e), 507)
        set_setting("backup_status", {"ok": True, "at": time.time(), "message": "Manual backup verified."})
        audit(request, "admin.backup", result["name"], security=True)
    return {"items": backup.list_backups(), "status": get_setting("backup_status")}


@api("POST", admin=True)
def update_check(request):
    return maintenance.check_update()


@api("GET", "POST", admin=True)
def settings_view(request):
    if request.method == "POST":
        data = body(request)
        if "server_name" in data:
            set_setting("server_name", str(data["server_name"]).strip()[:60] or "CLOUD DRIVE")
        if "default_quota_gb" in data:
            q = float(data["default_quota_gb"])
            if not 0 < q <= 60:
                raise ApiError("Default quota must be between 0 and 60 GB.")
            set_setting("default_quota", int(q * GB))
        if "max_file_mb" in data:
            try:
                mb = float(data["max_file_mb"])
            except (ValueError, TypeError):
                raise ApiError("Largest file must be a number of megabytes (0 for no limit).")
            if not 0 <= mb <= 10_000_000:
                raise ApiError("Largest file must be between 0 and 10,000,000 MB (0 for no limit).")
            if 0 < mb < 1:
                raise ApiError("Largest file must be at least 1 MB, or 0 for no limit.")
            set_setting("max_file_mb", int(mb))
        for key in ("signup", "ai_enabled", "ai_any_question"):
            if key in data:
                set_setting(key, bool(data[key]))
        if "ai_provider" in data:
            prov = str(data["ai_provider"]).strip().lower()
            if prov not in ai.PROVIDERS:
                raise ApiError("Unknown AI provider.")
            set_setting("ai_provider", prov)
        if "ai_url" in data:
            raw_url = str(data["ai_url"] or "").strip()
            if raw_url and not ai.valid_url(raw_url):
                raise ApiError("AI URL must start with http:// or https://")
            set_setting("ai_url", raw_url)
        if "ai_model" in data:
            set_setting("ai_model", str(data["ai_model"] or "").strip()[:200])
        audit(request, "admin.settings", ", ".join(data)[:200], security=True)
    cfg = ai.config()
    return {"server_name": get_setting("server_name", "CLOUD DRIVE"), "default_quota_gb": get_setting("default_quota", GB) / GB,
            "max_file_mb": get_setting("max_file_mb", DEFAULT_MAX_FILE_MB),
            "signup": get_setting("signup", True), "ai_enabled": cfg["enabled"],
            "ai_provider": cfg["provider"], "ai_url": get_setting("ai_url", ""), "ai_model": cfg["model"],
            "ai_any_question": cfg["any_question"],
            "ai": ai.status(include_gguf=True),
            "articles": [{"id": a.pk, "title": a.title, "body": a.body, "approved": a.approved}
                         for a in Article.objects.order_by("approved", "-created")[:100]]}


@api("POST", admin=True)
def ai_test(request):
    """Test live connection to Ollama / LM Studio / llama.cpp / custom OpenAI-compatible backend."""
    data = body(request)
    cfg = ai.config()
    if data.get("ai_provider") in ai.PROVIDERS:
        cfg["provider"] = data["ai_provider"]
    if "ai_url" in data:
        u = str(data["ai_url"] or "").strip()
        cfg["url"] = ai.valid_url(u) if u else ai.PROVIDERS[cfg["provider"]][1]
    if "ai_model" in data:
        cfg["model"] = str(data["ai_model"] or "").strip()
    prov, url, online, models = ai.resolve_backend(cfg, timeout=3.0)
    gguf = ai.discover_gguf_models()
    if not online:
        return {"online": False, "provider": prov, "url": url, "models": [], "gguf_models": gguf,
                "error": "Could not reach a running local AI server (Ollama :11434, LM Studio :1234, llama.cpp :8081)."}
    reply_text = ""
    err = None
    try:
        reply_text = ai.chat([{"role": "user", "content": "Reply in one short sentence: CLOUD DRIVE AI is connected."}],
                             cfg={**cfg, "provider": prov, "url": url}, timeout=30)
    except (OSError, KeyError, ValueError, RuntimeError) as e:
        err = str(e)[:200]
    return {"online": True, "provider": prov, "url": url, "models": models, "gguf_models": gguf,
            "reply": reply_text, "error": err}


@api("POST", "DELETE", admin=True)
def article(request, article_id):
    if request.method == "DELETE":
        Article.objects.filter(pk=article_id).delete()
    else:
        Article.objects.filter(pk=article_id).update(approved=True)
    return {"ok": True}
