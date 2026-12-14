import hashlib, math, secrets
from datetime import timedelta
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from .files_api import ALL_PERMS, ancestors, effective_mime, get_node, is_in_smart_folder, previewable, serve_file, smart_children, zip_folder_response
from .models import Link, Node, Share, User
from .util import ApiError, api, audit, body, throttle


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def expires_in_text(dt):
    if not dt:
        return None
    secs = (dt - timezone.now()).total_seconds()
    if secs <= 0:
        return "expired"
    if secs >= 86400:
        days = math.ceil(secs / 86400)
        return f"expires in {days} day" + ("" if days == 1 else "s")
    if secs >= 3600:
        hours = math.ceil(secs / 3600)
        return f"expires in {hours} hour" + ("" if hours == 1 else "s")
    mins = max(1, math.ceil(secs / 60))
    return f"expires in {mins} minute" + ("" if mins == 1 else "s")


def link_data(link):
    remaining = max(0, link.max_downloads - link.hits) if link.max_downloads is not None else None
    return {
        "id": link.pk, "item": link.node.name, "owner": link.node.owner.username, "protected": bool(link.password_hash),
        "download": link.allow_download, "expires": link.expires.isoformat() if link.expires else None,
        "expires_in": expires_in_text(link.expires),
        "max_downloads": link.max_downloads, "remaining_downloads": remaining,
        "revoked": link.revoked, "hits": link.hits,
    }


@api("GET", "POST", "DELETE")
def shares(request, node_id):
    node = get_node(request.user, node_id, "owner")
    if request.method == "POST":
        data = body(request)
        other = User.objects.filter(username__iexact=str(data.get("username", "")).strip(), is_active=True).first()
        if not other or other == request.user:
            raise ApiError("No such user to share with.", 404)
        days = float(data.get("days") or 0)
        if not 0 <= days <= 3650:
            raise ApiError("Invalid share duration.")
        expires = timezone.now() + timedelta(days=days) if days else None
        perms = sorted({p for p in data.get("perms", []) if p in ALL_PERMS} | {"view"})
        Share.objects.update_or_create(node=node, user=other, defaults={"perms": perms, "expires": expires})
        audit(request, "share.set", f"{node.name} -> {other.username}: {','.join(perms)}")
    elif request.method == "DELETE":
        Share.objects.filter(node=node, pk=int(request.GET.get("share", 0))).delete()
        audit(request, "share.removed", node.name)
    now = timezone.now()
    return {
        "users": [
            {
                "id": s.pk, "username": s.user.username, "perms": s.perms,
                "expires": s.expires.isoformat() if s.expires else None,
                "expires_in": expires_in_text(s.expires),
                "expired": bool(s.expires and s.expires <= now),
            }
            for s in node.shares.select_related("user")
        ],
        "links": [link_data(x) for x in node.links.filter(revoked=False).select_related("node__owner")],
    }


@api("POST")
def create_link(request, node_id):
    node = get_node(request.user, node_id, "owner")
    data = body(request)
    days = float(data.get("days") or 0)
    if not 0 <= days <= 3650:
        raise ApiError("Invalid expiry.")
    raw_max = data.get("max_downloads")
    if raw_max in (None, "", 0, "0"):
        max_downloads = None
    else:
        try:
            max_downloads = int(raw_max)
        except (ValueError, TypeError):
            raise ApiError("Max downloads must be a whole number (0 for unlimited).")
        if not 1 <= max_downloads <= 10000:
            raise ApiError("Max downloads must be between 1 and 10,000 (or 0 for unlimited).")
    pw = str(data.get("password") or "")
    token = secrets.token_urlsafe(24)
    Link.objects.create(
        node=node, token_hash=token_hash(token), password_hash=make_password(pw) if pw else "",
        allow_download=bool(data.get("download", True)),
        expires=timezone.now() + timedelta(days=days) if days else None,
        max_downloads=max_downloads,
    )
    audit(request, "link.created", node.name, security=True)
    return {"url": request.build_absolute_uri(f"/s/{token}")}  # shown once; only its hash is stored


@api("DELETE")
def revoke_link(request, link_id):
    link = Link.objects.filter(pk=link_id).select_related("node").first()
    if not link or not (request.user.is_staff or link.node.owner_id == request.user.pk):
        raise ApiError("Link not found.", 404)
    link.revoked = True
    link.save()
    audit(request, "link.revoked", link.node.name, security=True)
    return {"ok": True}


def _consume_link_hit(link):
    """Atomically enforce max_downloads and increment hit counter."""
    with transaction.atomic():
        cur = Link.objects.select_for_update().get(pk=link.pk)
        if cur.revoked or (cur.expires and cur.expires < timezone.now()):
            return False
        if cur.max_downloads is not None and cur.hits >= cur.max_downloads:
            return False
        Link.objects.filter(pk=cur.pk).update(hits=F("hits") + 1)
    return True


@csrf_protect
def public_link(request, token, node_id=None):
    link = Link.objects.filter(token_hash=token_hash(token), revoked=False).select_related("node__owner").first()
    if not link or (link.expires and link.expires < timezone.now()) \
            or (link.max_downloads is not None and link.hits >= link.max_downloads) \
            or not link.node.owner.is_active or any(n.trashed_at for n in ancestors(link.node)):
        raise Http404
    session_key = f"link:{link.pk}"
    error = ""
    if link.password_hash and not request.session.get(session_key):
        if request.method == "POST":
            try:
                throttle(f"link:{link.pk}:{request.META.get('REMOTE_ADDR')}", 8)
                if check_password(request.POST.get("password", ""), link.password_hash):
                    request.session[session_key] = True
                else:
                    error = "Wrong password."
            except ApiError as e:
                error = str(e)
        if not request.session.get(session_key):
            return render(request, "link.html", {"locked": True, "error": error})
    node = link.node
    if node_id:
        node = Node.objects.filter(pk=node_id, trashed_at=None).first()
        if not node or (link.node not in ancestors(node) and not is_in_smart_folder(link.node, node)):
            raise Http404
    if node.is_dir and "get" in request.GET:
        if not link.allow_download or not _consume_link_hit(link):
            raise Http404
        return zip_folder_response(node, include_smart=True)
    if not node.is_dir and (node_id or "get" in request.GET or "view" in request.GET):
        inline = "view" in request.GET
        thumb = request.GET.get("thumb") == "1"
        # A link without downloads may only show files the browser can preview;
        # ?view on any other type would otherwise be served as a download.
        if not link.allow_download and not (inline and previewable(node)):
            raise Http404
        if not (inline and thumb):
            if not _consume_link_hit(link):
                raise Http404
        return serve_file(request, node, inline, thumb=thumb)
    raw_items = smart_children(node)[0] if node.is_dir else [node]
    items = []
    for it in raw_items:
        mime = "folder" if it.is_dir else effective_mime(it)
        items.append({
            "pk": it.pk, "name": it.name, "is_dir": it.is_dir, "size": it.size,
            "mime": mime,
            "is_image": not it.is_dir and mime.startswith("image/"),
            "is_video": not it.is_dir and mime.startswith("video/"),
            "is_audio": not it.is_dir and mime.startswith("audio/"),
            "is_pdf": mime == "application/pdf",
            "previewable": not it.is_dir and previewable(it),
        })
    remaining = max(0, link.max_downloads - link.hits) if link.max_downloads is not None else None
    return render(request, "link.html", {
        "node": node, "items": items, "token": token, "download": link.allow_download,
        "expires_in": expires_in_text(link.expires),
        "remaining_downloads": remaining,
    })
