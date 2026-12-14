import mimetypes, os, re, tempfile, uuid, zipfile
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.utils import timezone
from .models import Node, Share, Upload
from .util import (ApiError, api, audit, blob_path, body, clean_name, human_size, max_file_bytes, remove_blobs,
                   require_space, sha256_file, usage)

ALL_PERMS = ["view", "download", "upload", "mkdir", "edit", "delete"]
CHUNK = 8 * 1024 * 1024
TEXT_LIMIT = 1024 * 1024
INLINE = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/avif", "video/mp4", "video/webm",
          "video/ogg", "audio/mpeg", "audio/mp4", "audio/ogg", "audio/wav", "audio/x-wav", "audio/webm", "audio/flac",
          "audio/aac", "application/pdf", "text/plain"}
TEXT_EXT = {".txt", ".md", ".csv", ".json", ".log", ".xml", ".yml", ".yaml", ".ini", ".conf", ".py", ".js", ".css",
            ".html", ".sh", ".sql", ".toml"}
IMAGE_EXT_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
                  ".webp": "image/webp", ".bmp": "image/bmp", ".avif": "image/avif"}
VIDEO_EXT = {".mp4", ".webm", ".ogg", ".mov", ".m4v", ".mkv", ".avi", ".3gp"}
AUDIO_EXT = {".mp3", ".flac", ".wav", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".amr"}
VOICE_EXT = {".amr", ".opus", ".m4a", ".aac", ".wav"}
DOC_EXT = TEXT_EXT | {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".rtf"}
SMART_FOLDER_CATEGORIES = {
    "photos": {"image"},
    "images": {"image"},
    "videos": {"video"},
    "music": {"audio", "voice"},
    "voice": {"voice"},
    "documents": {"document"},
}
SMART_FOLDER_LABELS = {
    "image": "Images",
    "video": "Videos",
    "voice": "Voice",
    "audio": "Music",
    "document": "Documents",
}


def auto_category(name, mime=""):
    ext = os.path.splitext(name or "")[1].lower()
    low = (name or "").lower()
    m = (mime or "").lower()
    if ext in IMAGE_EXT_MIME or m.startswith("image/"):
        return "image"
    if ext in VIDEO_EXT or m.startswith("video/"):
        return "video"
    if ext in VOICE_EXT and any(k in low for k in ("voice", "record", "memo", "note", "call", "audio")):
        return "voice"
    if ext in AUDIO_EXT or m.startswith("audio/"):
        return "voice" if ext in (".amr", ".opus") else "audio"
    if ext in DOC_EXT or m == "application/pdf" or m.startswith("text/"):
        return "document"
    return "other"


def effective_mime(node):
    ext = os.path.splitext(node.name)[1].lower()
    if ext in TEXT_EXT:
        return "text/plain"
    if node.mime and node.mime != "application/octet-stream":
        return node.mime
    return IMAGE_EXT_MIME.get(ext, node.mime or "application/octet-stream")


def ancestors(node):
    seen = []
    while node is not None and node not in seen:
        seen.append(node)
        node = node.parent
    return seen


def perms_for(user, node):
    """Owner gets everything. Otherwise the nearest share on the node or an ancestor wins."""
    if node.owner_id == user.pk:
        return set(ALL_PERMS) | {"owner"}
    chain = ancestors(node)
    if any(n.trashed_at for n in chain) or not node.owner.is_active:
        return set()
    shares = {
        s.node_id: s.perms
        for s in Share.objects.filter(user=user, node__in=chain).filter(
            Q(expires__isnull=True) | Q(expires__gt=timezone.now())
        )
    }
    for n in chain:
        if n.pk in shares:
            return set(shares[n.pk])
    return set()


def get_node(user, node_id, need="view", trashed=False):
    try:
        node = Node.objects.select_related("owner").get(pk=uuid.UUID(str(node_id)))
    except (Node.DoesNotExist, ValueError):
        raise ApiError("Item not found.", 404)
    perms = perms_for(user, node)
    if not perms or (node.trashed_at and not trashed):
        raise ApiError("Item not found.", 404)
    if need not in perms:
        raise ApiError("You do not have permission to do that.", 403)
    return node


def siblings(owner, parent):
    return Node.objects.filter(owner=owner, parent=parent, trashed_at=None)


def unique_name(owner, parent, name):
    taken = {n.lower() for n in siblings(owner, parent).values_list("name", flat=True)}
    if name.lower() not in taken:
        return name
    stem, ext = os.path.splitext(name)
    i = 2
    while f"{stem} ({i}){ext}".lower() in taken:
        i += 1
    return f"{stem} ({i}){ext}"


def smart_children(folder):
    """Return (items, virtual_ids) for a folder.
    For a root smart category folder (Images, Photos, Videos, Music, Voice, Documents),
    also includes matching non-trashed files owned by folder.owner across all other folders
    without duplicating storage.
    """
    direct = list(folder.children.filter(trashed_at=None).select_related("owner").order_by("-is_dir", "name"))
    if folder.parent_id is not None or folder.name.lower() not in SMART_FOLDER_CATEGORIES:
        return direct, set()
    wanted = SMART_FOLDER_CATEGORIES[folder.name.lower()]
    seen_ids = {n.pk for n in direct}
    extra = []
    extra_ids = set()
    for n in Node.objects.filter(owner=folder.owner, is_dir=False, trashed_at=None).select_related("owner", "parent").order_by("-modified")[:500]:
        if n.pk in seen_ids:
            continue
        if auto_category(n.name, n.mime) in wanted:
            extra.append(n)
            extra_ids.add(n.pk)
    return direct + extra, extra_ids


def is_in_smart_folder(folder, node):
    """True when `node` belongs to `folder`'s virtual smart category view."""
    if not folder.is_dir or node.is_dir or folder.parent_id is not None:
        return False
    cats = SMART_FOLDER_CATEGORIES.get(folder.name.lower())
    return bool(cats and node.owner_id == folder.owner_id and auto_category(node.name, node.mime) in cats)


def serialize(n, user, perms=None, virtual=False, source_folder=None):
    perms = perms if perms is not None else perms_for(user, n)
    cat = "folder" if n.is_dir else auto_category(n.name, n.mime)
    smart = bool(n.is_dir and n.parent_id is None and n.name.lower() in SMART_FOLDER_CATEGORIES)
    data = {
        "id": str(n.pk), "name": n.name, "dir": n.is_dir, "size": n.size, "mime": n.mime, "starred": n.starred,
        "modified": n.modified.isoformat(), "owner": n.owner.username, "perms": sorted(perms),
        "editable": not n.is_dir and os.path.splitext(n.name)[1].lower() in TEXT_EXT and n.size <= TEXT_LIMIT,
        "parent": str(n.parent_id) if n.parent_id else None,
        "category": cat,
        "category_label": SMART_FOLDER_LABELS.get(cat, ""),
        "smart": smart,
    }
    if virtual:
        data["virtual"] = True
    if source_folder:
        data["source_folder"] = source_folder
    return data


def target_folder(user, parent_id, need):
    """Returns (owner, folder-or-None) for creating something inside a folder."""
    if not parent_id:
        return user, None
    folder = get_node(user, parent_id, need)
    if not folder.is_dir:
        raise ApiError("Destination is not a folder.")
    return folder.owner, folder


@api("GET")
def listing(request):
    u, q = request.user, request.GET
    view = q.get("view", "drive")
    crumbs, folder = [], None
    mine = Node.objects.filter(owner=u, trashed_at=None).select_related("owner", "parent")
    cat_filter = (q.get("category") or "").strip().lower()
    smart_cats = None
    out = None
    if q.get("q"):
        items = mine.filter(name__icontains=q["q"][:100])[:200]
    elif cat_filter in ("image", "video", "audio", "voice", "document"):
        wanted = {"audio", "voice"} if cat_filter == "audio" else {cat_filter}
        items = [n for n in mine.filter(is_dir=False).order_by("-modified")[:500]
                 if auto_category(n.name, n.mime) in wanted]
        out = [serialize(n, u, virtual=bool(n.parent_id), source_folder=_folder_path(n) if n.parent_id else None) for n in items]
    elif view == "drive":
        if q.get("parent"):
            folder = get_node(u, q["parent"])
            if not folder.is_dir:
                raise ApiError("Not a folder.")
            for n in reversed(ancestors(folder)):
                if "view" in perms_for(u, n):
                    crumbs.append({"id": str(n.pk), "name": n.name})
            direct = [n for n in Node.objects.filter(parent=folder, trashed_at=None).select_related("owner")
                      if "view" in perms_for(u, n)]
            if folder.parent_id is None and folder.name.lower() in SMART_FOLDER_CATEGORIES:
                # Virtual single-storage auto-sort: show files directly inside this folder PLUS matching files from all other folders.
                smart_cats = SMART_FOLDER_CATEGORIES[folder.name.lower()]
                folder_perms = perms_for(u, folder)
                combined, virtual_ids = smart_children(folder)
                out = []
                for n in combined:
                    if n.pk in virtual_ids:
                        if "view" in folder_perms:
                            out.append(serialize(n, u, perms=folder_perms, virtual=True, source_folder=_folder_path(n)))
                    elif "view" in perms_for(u, n):
                        out.append(serialize(n, u))
                items = []
            else:
                items = direct
        else:
            items = mine.filter(parent=None)
    elif view == "recent":
        items = mine.filter(is_dir=False).order_by("-modified")[:50]
    elif view == "starred":
        items = mine.filter(starred=True)
    elif view == "trash":
        items = Node.objects.filter(owner=u, trash_root=True).select_related("owner")
    elif view == "shared":
        items = [s.node for s in Share.objects.filter(user=u).select_related("node__owner")
                 if "view" in perms_for(u, s.node) and not s.node.trashed_at]
    elif view == "by-me":
        items = mine.filter(Q(shares__isnull=False) | Q(links__revoked=False)).distinct()
    elif view == "gallery":
        media = [n for n in mine.filter(is_dir=False).order_by("-modified")[:500]
                 if effective_mime(n).startswith(("image/", "video/"))]
        items = media
    elif view == "music":
        audio = [n for n in mine.filter(is_dir=False).order_by("name")[:500]
                 if effective_mime(n).startswith("audio/")]
        items = audio
    else:
        raise ApiError("Unknown view.")
    if out is None:
        out = [serialize(n, u) for n in items]
    return {"items": out, "crumbs": crumbs, "folder": serialize(folder, u) if folder else None,
            "smart_view": bool(smart_cats),
            "used": usage(u), "quota": u.quota_bytes}


@api("POST")
def mkdir(request):
    data = body(request)
    name = clean_name(data.get("name"))
    with transaction.atomic():
        owner, parent = target_folder(request.user, data.get("parent"), "mkdir")
        if len(ancestors(parent)) >= 32:
            raise ApiError("Folders are nested too deeply.")
        if siblings(owner, parent).filter(name__iexact=name).exists():
            raise ApiError("An item with that name already exists.")
        node = Node.objects.create(owner=owner, parent=parent, name=name, is_dir=True)
    return serialize(node, request.user)


@api("POST")
def upload_start(request):
    data = body(request)
    name = clean_name(data.get("name"))
    size = int(data.get("size", -1))
    if size < 0:
        raise ApiError("Invalid file size.")
    limit = max_file_bytes()
    if limit and size > limit:
        raise ApiError(f"{name} is {human_size(size)}. The largest single file allowed here is {human_size(limit)}.", 413)
    stamp = str(data.get("stamp", ""))[:30]
    with transaction.atomic():
        owner, parent = target_folder(request.user, data.get("parent"), "upload")
        old = Upload.objects.filter(uploader=request.user, owner=owner, parent=parent, name=name, size=size, stamp=stamp).first()
        if old and (settings.DATA_DIR / "tmp" / old.pk.hex).exists():  # resume
            return {"id": str(old.pk), "received": old.received, "chunk": CHUNK}
        require_space(owner, size)
        up = Upload.objects.create(owner=owner, uploader=request.user, parent=parent, name=name, size=size, stamp=stamp)
        (settings.DATA_DIR / "tmp" / up.pk.hex).touch()
    return {"id": str(up.pk), "received": 0, "chunk": CHUNK}


@api("PUT", "DELETE")
def upload_chunk(request, upload_id):
    up = Upload.objects.filter(pk=upload_id, uploader=request.user).first()
    if not up:
        raise ApiError("Upload not found.", 404)
    path = settings.DATA_DIR / "tmp" / up.pk.hex
    if request.method == "DELETE":
        path.unlink(missing_ok=True)
        up.delete()
        return {"ok": True}
    if int(request.headers.get("X-Offset", -1)) != up.received:
        return HttpResponse('{"received": %d}' % up.received, status=409, content_type="application/json")
    length = int(request.headers.get("Content-Length") or 0)
    if length > CHUNK or up.received + length > up.size:
        raise ApiError("Chunk is too large.", 413)
    written = 0
    with open(path, "r+b") as f:
        f.seek(up.received)
        f.truncate()
        while written < length:
            buf = request.read(min(1 << 20, length - written))
            if not buf:
                break
            f.write(buf)
            written += len(buf)
    up.received += written
    up.save(update_fields=["received"])
    if up.received < up.size:
        return {"received": up.received}
    return {"received": up.received, "item": finish_upload(request, up, path)}


@api("POST")
def upload_finish(request, upload_id):
    """Only needed for empty files, which have no chunk to send."""
    up = Upload.objects.filter(pk=upload_id, uploader=request.user).first()
    if not up or up.received != up.size:
        raise ApiError("Upload is incomplete.")
    return finish_upload(request, up, settings.DATA_DIR / "tmp" / up.pk.hex)


def finish_upload(request, up, path):
    if path.stat().st_size != up.size:
        raise ApiError("Upload failed the integrity check. Please retry.")
    digest = sha256_file(path)
    blob = uuid.uuid4().hex
    with transaction.atomic():
        # Permission may have been revoked while the upload was running.
        target_folder(request.user, up.parent_id, "upload")
        dest = blob_path(blob)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(path, dest)
        os.utime(dest)  # new mtime: housekeeping only removes unreferenced files older than a day
        node = Node.objects.create(owner=up.owner, parent=up.parent, name=unique_name(up.owner, up.parent, up.name),
                                   blob=blob, size=up.size, sha256=digest,
                                   mime=mimetypes.guess_type(up.name)[0] or "application/octet-stream")
        up.delete()
    audit(request, "file.upload", node.name)
    return serialize(node, request.user)


def previewable(node):
    """True when the browser may show this file inline instead of downloading it."""
    return effective_mime(node) in INLINE


def _safe_zip_part(name):
    cleaned = name.replace("\\", "/").strip("/")
    parts = [p for p in cleaned.split("/") if p and p not in (".", "..")]
    return "_".join(parts) or "item"


def zip_folder_response(node, user=None, include_smart=False):
    """Build a ZIP archive of a folder on disk (temp file) and stream it with Content-Length."""
    from django.utils.http import content_disposition_header
    tmp = tempfile.TemporaryFile()
    root_name = _safe_zip_part(node.name)
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        added_ids = set()

        def walk(folder, prefix):
            kids = folder.children.filter(trashed_at=None).select_related("owner").order_by("-is_dir", "name")
            if user is not None:
                kids = [k for k in kids if "download" in perms_for(user, k)]
            else:
                kids = list(kids)
            if not kids and not (include_smart and folder.pk == node.pk):
                zf.writestr(prefix + "/", b"")
                return
            for child in kids:
                part = _safe_zip_part(child.name)
                arc = f"{prefix}/{part}"
                if child.is_dir:
                    walk(child, arc)
                else:
                    p = blob_path(child.blob)
                    if p.exists():
                        zf.write(p, arcname=arc)
                        added_ids.add(child.pk)
        walk(node, root_name)
        if include_smart and node.parent_id is None and node.name.lower() in SMART_FOLDER_CATEGORIES:
            _, extra_ids = smart_children(node)
            for child in Node.objects.filter(pk__in=extra_ids - added_ids):
                p = blob_path(child.blob)
                if p.exists():
                    zf.write(p, arcname=f"{root_name}/{_safe_zip_part(child.name)}")
    size = tmp.tell()
    tmp.seek(0)
    r = FileResponse(tmp, content_type="application/zip")
    r["Content-Length"] = size
    r["Content-Disposition"] = content_disposition_header(True, f"{root_name}.zip") or f'attachment; filename="{root_name}.zip"'
    r["Cache-Control"] = "private, no-cache"
    return r


def serve_thumbnail(node):
    """Return a cached resized JPEG thumbnail when Pillow is installed, otherwise None."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return None
    if not node.sha256:
        return None
    cache = settings.DATA_DIR / "tmp" / f"thumb-{node.sha256}.jpg"
    if not cache.exists():
        src = blob_path(node.blob)
        if not src.exists():
            return None
        try:
            with Image.open(src) as img:
                img = ImageOps.exif_transpose(img)
                img.thumbnail((360, 360))
                if img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                cache.parent.mkdir(parents=True, exist_ok=True)
                img.save(cache, format="JPEG", quality=82, optimize=True)
        except Exception:
            return None
    r = FileResponse(open(cache, "rb"), content_type="image/jpeg")
    r["Content-Length"] = cache.stat().st_size
    r["Cache-Control"] = "private, max-age=3600"
    r["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self'"
    return r


def serve_file(request, node, inline, thumb=False):
    path = blob_path(node.blob)
    if not path.exists():
        raise ApiError("File content is missing.", 404)
    mime = effective_mime(node)
    if thumb and mime.startswith("image/") and mime in INLINE:
        tr = serve_thumbnail(node)
        if tr is not None:
            return tr
    inline = inline and mime in INLINE
    ctype = (mime + "; charset=utf-8" if mime == "text/plain" else mime) if inline else "application/octet-stream"
    size = path.stat().st_size
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if m and (m[1] or m[2]) and size:
        start = int(m[1]) if m[1] else max(0, size - int(m[2]))
        end = min(int(m[2]), size - 1) if m[1] and m[2] else size - 1
        if start > end or start >= size:
            r = HttpResponse(status=416)
            r["Content-Range"] = f"bytes */{size}"
            return r

        def read():
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left:
                    buf = f.read(min(1 << 20, left))
                    if not buf:
                        return
                    left -= len(buf)
                    yield buf
        r = StreamingHttpResponse(read(), status=206, content_type=ctype)
        r["Content-Range"] = f"bytes {start}-{end}/{size}"
        r["Content-Length"] = end - start + 1
    else:
        r = FileResponse(open(path, "rb"), content_type=ctype)
        r["Content-Length"] = size
    from django.utils.http import content_disposition_header
    r["Content-Disposition"] = content_disposition_header(not inline, node.name) or ("inline" if inline else "attachment")
    r["Accept-Ranges"] = "bytes"
    r["Cache-Control"] = "private, max-age=3600" if thumb and inline else "private, no-cache"
    if mime != "application/pdf":
        r["Content-Security-Policy"] = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; media-src 'self'"
    return r


@api("GET")
def content(request, node_id):
    inline = request.GET.get("inline") == "1"
    thumb = request.GET.get("thumb") == "1"
    node = get_node(request.user, node_id, "view" if inline else "download")
    if node.is_dir:
        if inline:
            raise ApiError("Folders cannot be previewed.")
        audit(request, "folder.download", node.name)
        return zip_folder_response(node, request.user, include_smart=True)
    if inline and "download" not in perms_for(request.user, node):
        if effective_mime(node) not in INLINE:
            raise ApiError("This file cannot be previewed.", 403)
    return serve_file(request, node, inline, thumb=thumb)


@api("PUT")
def edit_text(request, node_id):
    node = get_node(request.user, node_id, "edit")
    if not serialize(node, request.user)["editable"]:
        raise ApiError("This file type cannot be edited.")
    text = body(request).get("text")
    if not isinstance(text, str):
        raise ApiError("Invalid request.")
    data = text.encode()
    if len(data) > TEXT_LIMIT:
        raise ApiError("Text is larger than 1 MB.", 413)
    blob = uuid.uuid4().hex
    old = node.blob
    with transaction.atomic():
        require_space(node.owner, max(0, len(data) - node.size))
        dest = blob_path(blob)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        node.blob, node.size, node.sha256 = blob, len(data), sha256_file(dest)
        node.save()
    remove_blobs([old])
    audit(request, "file.edit", node.name)
    return serialize(node, request.user)


def subtree(node):
    out, queue = [node], [node]
    while queue:
        kids = list(Node.objects.filter(parent__in=queue))
        out += kids
        queue = kids
    return out


def trash(node):
    node.trashed_at = timezone.now()
    node.trash_root = True
    node.save()
    Node.objects.filter(pk__in=[n.pk for n in subtree(node)[1:]], trashed_at=None).update(trashed_at=node.trashed_at)


def restore(node):
    stamp = node.trashed_at
    Node.objects.filter(pk__in=[n.pk for n in subtree(node)[1:]], trashed_at=stamp, trash_root=False).update(trashed_at=None)
    if node.parent and node.parent.trashed_at:
        node.parent = None
    node.name = unique_name(node.owner, node.parent, node.name)
    node.trashed_at, node.trash_root = None, False
    node.save()


def purge(node):
    blobs = [n.blob for n in subtree(node) if n.blob]
    node.delete()
    remove_blobs(blobs)


def copy_tree(node, owner, parent, name):
    new = Node.objects.create(owner=owner, parent=parent, name=name, is_dir=node.is_dir, blob=node.blob,
                              size=node.size, mime=node.mime, sha256=node.sha256)  # blobs are immutable
    for child in Node.objects.filter(parent=node, trashed_at=None):
        copy_tree(child, owner, new, child.name)
    return new


@api("POST")
def action(request):
    """Single and bulk actions: rename, move, copy, star, trash, restore, purge."""
    u, data = request.user, body(request)
    act, ids = data.get("action"), data.get("ids") or []
    if not isinstance(ids, list) or not 0 < len(ids) <= 500:
        raise ApiError("Select between 1 and 500 items.")
    need = {"rename": "edit", "move": "owner", "copy": "download", "star": "owner", "unstar": "owner",
            "trash": "delete", "restore": "owner", "purge": "owner", "empty": "owner"}.get(act)
    if not need:
        raise ApiError("Unknown action.")
    with transaction.atomic():
        nodes = []
        for i in ids:
            node = get_node(u, i, "view", trashed=act in ("restore", "purge"))
            if need not in perms_for(u, node):
                raise ApiError("You do not have permission to do that.", 403)
            if act in ("restore", "purge") and not node.trash_root:
                raise ApiError("Item is not in the trash.")
            nodes.append(node)
        for node in nodes:
            if act == "rename":
                name = clean_name(data.get("name"))
                if siblings(node.owner, node.parent).filter(name__iexact=name).exclude(pk=node.pk).exists():
                    raise ApiError("An item with that name already exists.")
                node.name = name
                if not node.is_dir:
                    node.mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
                node.save()
            elif act in ("move", "copy"):
                owner, dest = target_folder(u, data.get("parent"), "upload")
                if act == "move" and owner != node.owner:
                    raise ApiError("Items can only be moved within your own drive. Use Copy instead.")
                if node in ancestors(dest):
                    raise ApiError("A folder cannot be placed inside itself.")
                if act == "move":
                    node.name = unique_name(owner, dest, node.name) if node.parent_id != (dest.pk if dest else None) else node.name
                    node.parent = dest
                    node.save()
                else:
                    require_space(owner, sum(n.size for n in subtree(node) if not n.trashed_at))
                    copy_tree(node, owner, dest, unique_name(owner, dest, node.name))
            elif act in ("star", "unstar"):
                node.starred = act == "star"
                node.save()
            elif act == "trash":
                trash(node)
            elif act == "restore":
                restore(node)
            elif act == "purge" and Node.objects.filter(pk=node.pk).exists():
                purge(node)
    audit(request, f"file.{act}", ", ".join(n.name for n in nodes[:5]))
    return {"ok": True}


def _folder_path(node):
    parts = [n.name for n in reversed(ancestors(node.parent))] if node.parent_id else []
    return "/".join(parts) or "My Drive"


@api("GET")
def storage_report(request):
    u = request.user
    files = list(Node.objects.filter(owner=u, is_dir=False, trashed_at=None).select_related("parent"))
    by_hash = {}
    for n in files:
        if n.sha256 and n.size > 0:
            by_hash.setdefault(n.sha256, []).append(n)
    duplicates = []
    reclaimable = 0
    for digest, group in by_hash.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda x: (x.created, str(x.pk)))
        wasted = group[0].size * (len(group) - 1)
        reclaimable += wasted
        duplicates.append({
            "sha256": digest,
            "size": group[0].size,
            "wasted": wasted,
            "count": len(group),
            "keep": {"id": str(group[0].pk), "name": group[0].name, "path": _folder_path(group[0]), "modified": group[0].modified.isoformat()},
            "extras": [{"id": str(x.pk), "name": x.name, "path": _folder_path(x), "modified": x.modified.isoformat()} for x in group[1:]],
        })
    duplicates.sort(key=lambda g: g["wasted"], reverse=True)
    biggest = sorted(files, key=lambda x: x.size, reverse=True)[:20]
    trash_nodes = Node.objects.filter(owner=u, is_dir=False, trashed_at__isnull=False)
    trash_bytes = sum(n.size for n in trash_nodes)
    trash_roots = Node.objects.filter(owner=u, trash_root=True).count()
    return {
        "used": usage(u),
        "quota": u.quota_bytes,
        "reclaimable": reclaimable,
        "duplicate_groups": duplicates[:50],
        "biggest": [{
            "id": str(n.pk), "name": n.name, "size": n.size, "mime": n.mime,
            "modified": n.modified.isoformat(), "path": _folder_path(n),
        } for n in biggest],
        "trash_bytes": trash_bytes,
        "trash_count": trash_roots,
    }


@api("POST")
def storage_cleanup(request):
    u = request.user
    act = body(request).get("action")
    removed = 0
    freed = 0
    with transaction.atomic():
        if act == "dedupe":
            files = list(Node.objects.filter(owner=u, is_dir=False, trashed_at=None).order_by("created", "pk"))
            seen = set()
            for n in files:
                if not n.sha256 or n.size <= 0:
                    continue
                if n.sha256 in seen:
                    trash(n)
                    removed += 1
                    freed += n.size
                else:
                    seen.add(n.sha256)
        elif act == "empty_trash":
            roots = list(Node.objects.filter(owner=u, trash_root=True))
            for root in roots:
                if Node.objects.filter(pk=root.pk).exists():
                    freed += sum(x.size for x in subtree(root) if not x.is_dir)
                    purge(root)
                    removed += 1
        else:
            raise ApiError("Unknown cleanup action.")
    audit(request, f"storage.{act}", f"{removed} items, {freed} bytes")
    return {"ok": True, "removed": removed, "freed_bytes": freed, "used": usage(u)}


def _ensure_camera_folder(user):
    photos = Node.objects.filter(owner=user, parent=None, is_dir=True, trashed_at=None, name__iexact="Photos").first()
    if not photos:
        photos = Node.objects.create(owner=user, parent=None, name="Photos", is_dir=True)
    cam = Node.objects.filter(owner=user, parent=photos, is_dir=True, trashed_at=None, name__iexact="Camera Roll").first()
    if not cam:
        cam = Node.objects.create(owner=user, parent=photos, name="Camera Roll", is_dir=True)
    return cam


@api("POST")
def auto_upload_check(request):
    """Ensure Photos/Camera Roll exists and tell the client which files are not yet backed up."""
    u = request.user
    data = body(request)
    items = data.get("items") or []
    if not isinstance(items, list) or len(items) > 1000:
        raise ApiError("Invalid file list.")
    with transaction.atomic():
        cam = _ensure_camera_folder(u)
    existing = set(
        (n.lower(), s) for n, s in Node.objects.filter(owner=u, parent=cam, is_dir=False, trashed_at=None).values_list("name", "size")
    )
    missing = []
    skipped = 0
    for idx, entry in enumerate(items):
        name = str(entry.get("name", "")).strip().lower()
        size = int(entry.get("size", -1))
        if (name, size) in existing:
            skipped += 1
        else:
            missing.append(idx)
    return {"folder_id": str(cam.pk), "folder_name": "Photos / Camera Roll", "missing": missing, "skipped": skipped}
