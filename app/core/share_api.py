import hashlib, secrets
from datetime import timedelta
from django.contrib.auth.hashers import check_password, make_password
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from .files_api import ALL_PERMS, ancestors, get_node, previewable, serve_file
from .models import Link, Node, Share, User
from .util import ApiError, api, audit, body, throttle


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def link_data(link):
    return {"id": link.pk, "item": link.node.name, "owner": link.node.owner.username, "protected": bool(link.password_hash),
            "download": link.allow_download, "expires": link.expires.isoformat() if link.expires else None,
            "revoked": link.revoked, "hits": link.hits}


@api("GET", "POST", "DELETE")
def shares(request, node_id):
    node = get_node(request.user, node_id, "owner")
    if request.method == "POST":
        data = body(request)
        other = User.objects.filter(username__iexact=str(data.get("username", "")).strip(), is_active=True).first()
        if not other or other == request.user:
            raise ApiError("No such user to share with.", 404)
        perms = sorted({p for p in data.get("perms", []) if p in ALL_PERMS} | {"view"})
        Share.objects.update_or_create(node=node, user=other, defaults={"perms": perms})
        audit(request, "share.set", f"{node.name} -> {other.username}: {','.join(perms)}")
    elif request.method == "DELETE":
        Share.objects.filter(node=node, pk=int(request.GET.get("share", 0))).delete()
        audit(request, "share.removed", node.name)
    return {"users": [{"id": s.pk, "username": s.user.username, "perms": s.perms} for s in node.shares.select_related("user")],
            "links": [link_data(x) for x in node.links.filter(revoked=False).select_related("node__owner")]}


@api("POST")
def create_link(request, node_id):
    node = get_node(request.user, node_id, "owner")
    data = body(request)
    days = float(data.get("days") or 0)
    if not 0 <= days <= 3650:
        raise ApiError("Invalid expiry.")
    pw = str(data.get("password") or "")
    token = secrets.token_urlsafe(24)
    Link.objects.create(node=node, token_hash=token_hash(token), password_hash=make_password(pw) if pw else "",
                        allow_download=bool(data.get("download", True)),
                        expires=timezone.now() + timedelta(days=days) if days else None)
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


@csrf_protect
def public_link(request, token, node_id=None):
    link = Link.objects.filter(token_hash=token_hash(token), revoked=False).select_related("node__owner").first()
    if not link or (link.expires and link.expires < timezone.now()) or not link.node.owner.is_active \
            or any(n.trashed_at for n in ancestors(link.node)):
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
        if not node or link.node not in ancestors(node):
            raise Http404
    if not node.is_dir and (node_id or "get" in request.GET or "view" in request.GET):
        inline = "view" in request.GET
        # A link without downloads may only show files the browser can preview;
        # ?view on any other type would otherwise be served as a download.
        if not link.allow_download and not (inline and previewable(node)):
            raise Http404
        link.hits += 1
        link.save(update_fields=["hits"])
        return serve_file(request, node, inline)
    items = node.children.filter(trashed_at=None).order_by("-is_dir", "name") if node.is_dir else [node]
    return render(request, "link.html", {"node": node, "items": items, "token": token, "download": link.allow_download})
