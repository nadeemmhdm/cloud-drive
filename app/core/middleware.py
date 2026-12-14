import ipaddress
import json
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import JsonResponse, HttpResponse
from django.utils import timezone


def client_ip(request):
    return request.META.get("REMOTE_ADDR", "")


def is_private(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a
    return a.is_private or a.is_loopback or a.is_link_local


def host_allowed(host):
    host = host.lower()
    if host.startswith("["):
        host = host[1:host.index("]")] if "]" in host else host
    else:
        host = host.split(":")[0]
    try:
        ipaddress.ip_address(host)
        return is_private(host)
    except ValueError:
        pass
    names = {"localhost", "testserver", settings.CD["hostname"].lower(), *map(str.lower, settings.CD["extra_hosts"])}
    return host in names or host.removesuffix(".local") in names


class LanGuard:
    """LAN-only by default, DNS-rebinding protection, and security headers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Behind a reverse proxy on this machine, the real client address arrives in X-Real-IP.
        if settings.CD["trust_proxy"] and client_ip(request) in ("127.0.0.1", "::1") and request.META.get("HTTP_X_REAL_IP"):
            request.META["REMOTE_ADDR"] = request.META["HTTP_X_REAL_IP"]
        if not settings.CD["allow_remote"]:
            if not is_private(client_ip(request)) or not host_allowed(request.META.get("HTTP_HOST", "localhost")):
                return HttpResponse("CLOUD DRIVE is only available on the local network.", status=403)
        response = self.get_response(request)
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


class ApiGuard:
    """Turns ApiError into JSON, enforces the 24-hour update grace period, and tracks activity."""

    UPDATE_EXEMPT = frozenset({
        "/health",
        "/api/bootstrap",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/admin/update-check",
        "/api/admin/stats",
    })

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.path.startswith("/api/") or request.path.startswith("/s/")) and request.path not in self.UPDATE_EXEMPT:
            from . import maintenance
            st = maintenance.update_state()
            if st["expired"]:
                return JsonResponse(
                    {
                        "error": f"Update required: CLOUD DRIVE {st['latest']} has been available for more than "
                                 f"{st['grace_hours']} hours. Please update from {st['current']} to continue.",
                        "code": "update_required",
                        "update": st,
                    },
                    status=426,
                )
        u = request.user
        if u.is_authenticated:
            now = timezone.now()
            if not u.last_seen or now - u.last_seen > timedelta(minutes=1):
                get_user_model().objects.filter(pk=u.pk).update(last_seen=now)
        return self.get_response(request)

    def process_exception(self, request, exc):
        from .util import ApiError
        if isinstance(exc, ApiError):
            return JsonResponse({"error": str(exc)}, status=exc.status)
        if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError, ValueError, KeyError, TypeError, OverflowError)):
            import logging
            logging.getLogger("clouddrive").warning("bad request on %s", request.path, exc_info=True)
            return JsonResponse({"error": "Invalid request."}, status=400)
        return None
