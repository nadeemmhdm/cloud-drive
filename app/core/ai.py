"""Support assistant supporting Ollama, LM Studio, llama.cpp, custom OpenAI-compatible APIs, and local GGUF discovery."""
import json, re, urllib.request
from pathlib import Path
from django.conf import settings
from .models import Article
from .util import get_setting

HELP = Path(__file__).parent / "help"
STOP = set("the a an and or to of is are it my i in on for with not can cannot do does how why when this that be".split())

PROVIDERS = {
    "auto": ("Auto-detect", ""),
    "ollama": ("Ollama", "http://127.0.0.1:11434"),
    "lmstudio": ("LM Studio", "http://127.0.0.1:1234"),
    "llamacpp": ("llama.cpp", "http://127.0.0.1:8081"),
    "custom": ("Custom (OpenAI-compatible)", ""),
}


def words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP}


def search(query, limit=3):
    docs = [(p.stem.replace("-", " ").title(), p.read_text()) for p in sorted(HELP.glob("*.md"))]
    docs += [(a.title, a.body) for a in Article.objects.filter(approved=True)]
    q = words(query)
    scored = sorted(((len(q & words(t)) * 3 + len(q & words(b)), t, b) for t, b in docs), reverse=True)
    return [(t, b) for score, t, b in scored if score >= 2][:limit]


def valid_url(url):
    u = str(url or "").strip().rstrip("/")
    return u if u.startswith(("http://", "https://")) else ""


def config():
    provider = str(get_setting("ai_provider", "auto") or "auto").lower()
    if provider not in PROVIDERS:
        provider = "auto"
    saved_url = valid_url(get_setting("ai_url", ""))
    default_url = valid_url(settings.CD.get("ai_url", ""))
    url = saved_url or PROVIDERS[provider][1] or default_url
    return {
        "enabled": bool(get_setting("ai_enabled", False)),
        "provider": provider,
        "url": url,
        "model": str(get_setting("ai_model", "") or "").strip(),
        "any_question": bool(get_setting("ai_any_question", True)),
    }


def _get_json(url, timeout=2.0):
    req = urllib.request.Request(url, headers={"User-Agent": "clouddrive"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.load(r)


def _probe_backend(provider, url, timeout=2.0):
    """Probe a single AI backend URL and return (online, models_list)."""
    url = valid_url(url)
    if not url:
        return False, []
    # Ollama exposes /api/tags
    if provider == "ollama":
        try:
            code, data = _get_json(url + "/api/tags", timeout=timeout)
            if code == 200:
                return True, [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        except (OSError, ValueError, KeyError):
            pass
    # OpenAI-compatible (/v1/models): LM Studio, llama.cpp, Ollama v1, vLLM, LocalAI, Jan
    try:
        code, data = _get_json(url + "/v1/models", timeout=timeout)
        if code == 200:
            models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
            return True, models
    except (OSError, ValueError, KeyError):
        pass
    # llama.cpp /health fallback
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "/health", headers={"User-Agent": "clouddrive"}), timeout=timeout) as r:
            if r.status == 200:
                return True, []
    except OSError:
        pass
    return False, []


def discover_gguf_models(limit=40):
    """Scan common local directories for installed .gguf model files (no external deps)."""
    home = Path.home()
    roots = [
        settings.DATA_DIR / "models",
        home / "models",
        home / ".lmstudio" / "models",
        home / ".cache" / "lm-studio" / "models",
        home / ".cache" / "huggingface",
        home / "Downloads",
    ]
    found = []
    seen = set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for p in root.rglob("*.gguf"):
                if not p.is_file():
                    continue
                key = str(p.resolve())
                if key in seen:
                    continue
                seen.add(key)
                found.append({"name": p.name, "path": str(p), "size": p.stat().st_size})
                if len(found) >= limit:
                    return found
        except OSError:
            continue
    return found


def resolve_backend(cfg=None, timeout=2.0):
    """Resolve the active online backend (provider, url, online, models)."""
    cfg = cfg or config()
    candidates = []
    if cfg["provider"] == "auto":
        if cfg["url"]:
            candidates.append(("custom", cfg["url"]))
        candidates += [
            ("ollama", PROVIDERS["ollama"][1]),
            ("lmstudio", PROVIDERS["lmstudio"][1]),
            ("llamacpp", PROVIDERS["llamacpp"][1]),
        ]
    else:
        candidates.append((cfg["provider"], cfg["url"] or PROVIDERS[cfg["provider"]][1]))
    seen = set()
    for prov, url in candidates:
        url = valid_url(url)
        if not url or (prov, url) in seen:
            continue
        seen.add((prov, url))
        online, models = _probe_backend(prov, url, timeout=timeout)
        if online:
            return prov, url, True, models
    return cfg["provider"], cfg["url"], False, []


def status(include_gguf=False):
    cfg = config()
    online = False
    active_provider = cfg["provider"]
    active_url = cfg["url"]
    models = []
    if cfg["enabled"]:
        active_provider, active_url, online, models = resolve_backend(cfg)
    out = {
        "enabled": cfg["enabled"],
        "online": online,
        "provider": cfg["provider"],
        "active_provider": active_provider,
        "url": active_url,
        "model": cfg["model"],
        "any_question": cfg["any_question"],
        "models": models,
        "providers": [{"id": k, "label": v[0], "default_url": v[1]} for k, v in PROVIDERS.items()],
    }
    if include_gguf:
        out["gguf_models"] = discover_gguf_models()
    return out


def chat(messages, cfg=None, timeout=90):
    """Send a chat request to the resolved local AI backend (Ollama / LM Studio / llama.cpp / OpenAI-compatible)."""
    cfg = cfg or config()
    prov, url, online, models = resolve_backend(cfg, timeout=3.0)
    if not online:
        raise RuntimeError("No local AI backend is reachable.")
    model = cfg["model"] or (models[0] if models else "local-model")
    if prov == "ollama":
        endpoint = url + "/api/chat"
        payload = {"model": model, "messages": messages, "stream": False, "options": {"temperature": 0.25}}
    else:
        endpoint = url + "/v1/chat/completions"
        payload = {"model": model, "messages": messages, "max_tokens": 400, "temperature": 0.25}
    req = urllib.request.Request(
        endpoint,
        json.dumps(payload).encode("utf-8"),
        {"Content-Type": "application/json", "User-Agent": "clouddrive"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    if prov == "ollama":
        return str(data["message"]["content"]).strip()
    return str(data["choices"][0]["message"]["content"]).strip()


def reply(ticket):
    """Return (text, confident). Uses any connected local AI backend (Ollama/LM Studio/llama.cpp) and falls back to docs."""
    cfg = config()
    history = [m for m in ticket.messages.order_by("created") if m.author in ("user", "ai")][-6:]
    query = ticket.subject + " " + " ".join(m.body for m in history if m.author == "user")
    found = search(query)
    docs = "\n\n".join(f"## {t}\n{b[:1500]}" for t, b in found)

    if cfg["enabled"]:
        prov, _, online, _ = resolve_backend(cfg)
        if online and (cfg["any_question"] or found):
            sys_prompt = (
                "You are the helpful CLOUD DRIVE support assistant running locally. "
                "Give clear, practical, safe answers. Never ask for passwords, recovery codes, or security answers. "
                "If the user asks a general question, answer it clearly."
            )
            if docs:
                sys_prompt += "\n\nRelevant CLOUD DRIVE help documentation:\n" + docs
            messages = [{"role": "system", "content": sys_prompt}]
            messages += [{"role": "user" if m.author == "user" else "assistant", "content": m.body[:1000]} for m in history]
            try:
                text = chat(messages, cfg=cfg, timeout=90)
                if text and "ESCALATE" not in text:
                    return (text, True)
                if text and "ESCALATE" in text:
                    return ("I am not sure about this one, so I have passed the ticket to an administrator.", False)
            except (OSError, KeyError, ValueError, RuntimeError):
                pass

    if not found:
        return ("I could not find this in the help documentation, so I have passed the ticket to an administrator.", False)
    title, text = found[0]
    return (f"This help article may solve it - {title}:\n\n{text.strip()}\n\nDid that fix the problem?", True)
