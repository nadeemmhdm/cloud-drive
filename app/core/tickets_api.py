import os, uuid
from django.conf import settings
from django.db import transaction
from django.http import FileResponse
from . import ai
from .models import Article, Message, Ticket
from .util import ApiError, api, audit, throttle

CATEGORIES = ["Login", "Account", "Storage", "Upload", "Download", "Sharing", "File management", "Performance", "Bugs", "Other"]
STATUSES = {"open": "Open", "ai": "AI processing", "waiting": "Waiting for user", "escalated": "Escalated to admin",
            "progress": "In progress", "resolved": "Resolved", "closed": "Closed"}
ALLOWED = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".txt", ".log"}


def data(t, full=False):
    out = {"id": t.pk, "ref": f"CD-{t.pk:05d}", "category": t.category, "subject": t.subject, "status": t.status,
           "status_label": STATUSES[t.status], "user": t.user.username, "created": t.created.isoformat()}
    if full:
        out["messages"] = [{"id": m.pk, "author": m.author, "body": m.body, "attachment": m.attachment_name,
                            "created": m.created.isoformat()} for m in t.messages.order_by("created", "pk")]
    return out


def add_message(request, ticket, author):
    text = request.POST.get("body", "").strip()[:4000]
    f = request.FILES.get("attachment")
    if not text and not f:
        raise ApiError("Write a message first.")
    m = Message(ticket=ticket, author=author, body=text)
    if f:
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED or f.size > 5 * 1024 * 1024:
            raise ApiError("Attachments must be an image, PDF or text file up to 5 MB.")
        m.attachment = uuid.uuid4().hex
        m.attachment_name = os.path.basename(f.name)[:255]
        with open(settings.DATA_DIR / "attachments" / m.attachment, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
    m.save()


def run_ai(ticket):
    ticket.status = "ai"
    ticket.save()
    text, confident = ai.reply(ticket)
    Message.objects.create(ticket=ticket, author="ai", body=text)
    ticket.status = "waiting" if confident else "escalated"
    ticket.save()


@api("GET", "POST")
def tickets(request):
    if request.method == "POST":
        category, subject = request.POST.get("category"), request.POST.get("subject", "").strip()[:200]
        if category not in CATEGORIES or not subject:
            raise ApiError("Choose a category and enter a subject.")
        throttle(f"ticket:{request.user.pk}", 10, 3600)
        with transaction.atomic():
            t = Ticket.objects.create(user=request.user, category=category, subject=subject)
            add_message(request, t, "user")
        run_ai(t)
        audit(request, "ticket.created", f"CD-{t.pk:05d}")
        return data(t, full=True)
    qs = Ticket.objects.all() if request.user.is_staff and request.GET.get("all") else Ticket.objects.filter(user=request.user)
    return {"items": [data(t) for t in qs.select_related("user").order_by("-updated")[:200]],
            "categories": CATEGORIES, "statuses": STATUSES}


def get_ticket(request, ticket_id):
    t = Ticket.objects.filter(pk=ticket_id).select_related("user").first()
    if not t or not (request.user.is_staff or t.user_id == request.user.pk):
        raise ApiError("Ticket not found.", 404)
    return t


@api("GET", "POST")
def ticket(request, ticket_id):
    t = get_ticket(request, ticket_id)
    if request.method == "POST":
        staff = request.user.is_staff and t.user_id != request.user.pk
        act = request.POST.get("action", "reply")
        if act == "reply":
            throttle(f"reply:{request.user.pk}", 60, 3600)
            add_message(request, t, "admin" if staff else "user")
            if staff:
                t.status = "waiting"
            elif t.status in ("waiting", "open"):
                run_ai(t)
        elif act == "escalate":
            t.status = "escalated"
        elif act == "solved":
            t.status = "resolved"
        elif act == "status" and request.user.is_staff and request.POST.get("status") in STATUSES:
            t.status = request.POST["status"]
        elif act == "article" and request.user.is_staff:
            Article.objects.create(title=t.subject, body=request.POST.get("body", "")[:4000])
        else:
            raise ApiError("Unknown action.")
        t.save()
    return data(t, full=True)


@api("GET")
def attachment(request, message_id):
    m = Message.objects.filter(pk=message_id).exclude(attachment="").first()
    if not m:
        raise ApiError("Attachment not found.", 404)
    get_ticket(request, m.ticket_id)
    path = settings.DATA_DIR / "attachments" / m.attachment
    if not path.is_file():
        raise ApiError("Attachment file is missing.", 404)
    return FileResponse(open(path, "rb"), as_attachment=True,
                        filename=m.attachment_name, content_type="application/octet-stream")
