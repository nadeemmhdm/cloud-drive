from pathlib import Path
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.urls import path
from core import admin_api as adm, auth_api as au, files_api as fa, share_api as sh, tickets_api as tk
from core.maintenance import version

WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = {"": ("index.html", "text/html; charset=utf-8"), "app.js": ("app.js", "text/javascript"),
          "link.js": ("link.js", "text/javascript"),
          "app.css": ("app.css", "text/css"), "logo.svg": ("logo.svg", "image/svg+xml"),
          "manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json")}


def _error_page(request, code, label, message):
    if request.path.startswith("/api/"):
        return JsonResponse({"error": message}, status=code)
    s = str(code).ljust(3, " ")
    return render(request, "error.html", {"code": code, "label": label, "message": message,
                                          "d1": s[0], "d2": s[1], "d3": s[2]}, status=code)


def err_404(request, exception=None):
    return _error_page(request, 404, "NOT FOUND", "The page or file you are looking for does not exist or has expired.")


def err_403(request, exception=None):
    return _error_page(request, 403, "FORBIDDEN", "You do not have permission to open this page.")


def err_500(request):
    return _error_page(request, 500, "SERVER ERROR", "Something went wrong on the server. Please try again.")


def asset(request, name=""):
    if name not in ASSETS:
        return err_404(request)
    file, ctype = ASSETS[name]
    response = FileResponse(open(WEB / file, "rb"), content_type=ctype)
    response["Cache-Control"] = "no-cache"
    return response


def health(request):
    from django.db import connection
    with connection.cursor() as c:
        c.execute("SELECT count(*) FROM core_setting")
    return JsonResponse({"status": "ok", "version": version()})


urlpatterns = [
    path("", asset), path("health", health),
    path("api/bootstrap", au.bootstrap), path("api/setup", au.setup),
    path("api/auth/signup", au.signup), path("api/auth/login", au.signin), path("api/auth/logout", au.signout),
    path("api/auth/recover/questions", au.recover_questions), path("api/auth/recover/reset", au.recover_reset),
    path("api/auth/profile", au.profile), path("api/auth/password", au.password), path("api/auth/security", au.security),
    path("api/auth/consent", au.consent), path("api/auth/sessions", au.sessions),
    path("api/files", fa.listing), path("api/files/folder", fa.mkdir), path("api/files/action", fa.action),
    path("api/files/<uuid:node_id>/content", fa.content), path("api/files/<uuid:node_id>/text", fa.edit_text),
    path("api/files/<uuid:node_id>/shares", sh.shares), path("api/files/<uuid:node_id>/link", sh.create_link),
    path("api/uploads", fa.upload_start), path("api/uploads/auto-check", fa.auto_upload_check),
    path("api/uploads/<uuid:upload_id>", fa.upload_chunk),
    path("api/uploads/<uuid:upload_id>/finish", fa.upload_finish),
    path("api/storage/report", fa.storage_report), path("api/storage/cleanup", fa.storage_cleanup),
    path("api/links/<int:link_id>", sh.revoke_link),
    path("s/<str:token>", sh.public_link), path("s/<str:token>/<uuid:node_id>", sh.public_link),
    path("api/tickets", tk.tickets), path("api/tickets/<int:ticket_id>", tk.ticket),
    path("api/attachments/<int:message_id>", tk.attachment),
    path("api/admin/stats", adm.stats), path("api/admin/users", adm.users), path("api/admin/users/<int:user_id>", adm.user),
    path("api/admin/links", adm.links), path("api/admin/logs", adm.logs), path("api/admin/backups", adm.backups),
    path("api/admin/update-check", adm.update_check), path("api/admin/qr", adm.qr_code),
    path("api/admin/ai/test", adm.ai_test), path("api/admin/settings", adm.settings_view),
    path("api/admin/articles/<int:article_id>", adm.article),
    path("<str:name>", asset),
]

handler404 = err_404
handler403 = err_403
handler500 = err_500
