"""Support assistant. Sees only the ticket conversation and approved help text; never files or account data."""
import json, re, urllib.request
from pathlib import Path
from django.conf import settings
from .models import Article
from .util import get_setting

HELP = Path(__file__).parent / "help"
STOP = set("the a an and or to of is are it my i in on for with not can cannot do does how why when this that be".split())


def words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP}


def search(query, limit=2):
    docs = [(p.stem.replace("-", " ").title(), p.read_text()) for p in sorted(HELP.glob("*.md"))]
    docs += [(a.title, a.body) for a in Article.objects.filter(approved=True)]
    q = words(query)
    scored = sorted(((len(q & words(t)) * 3 + len(q & words(b)), t, b) for t, b in docs), reverse=True)
    return [(t, b) for score, t, b in scored if score >= 3][:limit]


def base_url():
    url = str(settings.CD["ai_url"]).rstrip("/")
    return url if url.startswith(("http://", "https://")) else ""


def status():
    enabled = get_setting("ai_enabled", False)
    online = False
    if enabled and base_url():
        try:
            with urllib.request.urlopen(base_url() + "/health", timeout=2) as r:
                online = r.status == 200
        except OSError:
            pass
    return {"enabled": enabled, "online": online}


def reply(ticket):
    """Returns (text, confident). Falls back to documentation search when no model is running."""
    history = [m for m in ticket.messages.order_by("created") if m.author in ("user", "ai")][-6:]
    found = search(ticket.subject + " " + " ".join(m.body for m in history if m.author == "user"))
    if not found:
        return ("I could not find this in the help documentation, so I have passed the ticket to an administrator.", False)
    docs = "\n\n".join(f"## {t}\n{b[:1500]}" for t, b in found)
    if status()["online"]:
        messages = [{"role": "system", "content": "You are the CLOUD DRIVE support assistant. Answer only from the help "
                     "text. Suggest safe steps and ask one follow-up question. If the help text does not cover it, reply "
                     "exactly ESCALATE. Never ask for passwords or security answers.\n\n" + docs}]
        messages += [{"role": "user" if m.author == "user" else "assistant", "content": m.body[:1000]} for m in history]
        try:
            req = urllib.request.Request(base_url() + "/v1/chat/completions",
                                         json.dumps({"messages": messages, "max_tokens": 300, "temperature": 0.2}).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                text = json.load(r)["choices"][0]["message"]["content"].strip()
            if "ESCALATE" in text or not text:
                return ("I am not sure about this one, so I have passed the ticket to an administrator.", False)
            return (text, True)
        except (OSError, KeyError, ValueError):
            pass
    title, text = found[0]
    return (f"This help article may solve it - {title}:\n\n{text.strip()}\n\nDid that fix the problem?", True)
