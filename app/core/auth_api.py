import secrets, unicodedata
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils import timezone
from .models import GB, Consent, Node, User
from .policies import POLICIES
from .util import (ApiError, allocated, api, audit, body, clear_throttle, disk, get_setting, max_file_bytes, set_setting,
                   throttle, usage)
from .middleware import client_ip

QUESTIONS = ["What was the name of your first school?", "What was your childhood nickname?",
             "In what town did your parents meet?", "What was the model of your first phone?",
             "What is the name of your favourite teacher?", "What was the first place you travelled to?"]
DEFAULT_FOLDERS = ["Photos", "Images", "Documents", "Music", "Voice", "Videos", "My Files"]


def normalize_answer(a):
    return " ".join(unicodedata.normalize("NFKC", str(a or "")).casefold().split())


def check_new_password(password, confirm, user=None):
    if password != confirm:
        raise ApiError("Passwords do not match.")
    try:
        validate_password(password or "", user)
    except ValidationError as e:
        raise ApiError(" ".join(e.messages))


def make_recovery_codes(user):
    codes = ["-".join(secrets.token_hex(2) for _ in range(3)) for _ in range(6)]
    user.recovery_codes = [make_password(c) for c in codes]
    return codes


def revoke_sessions(user, keep=None):
    n = 0
    for s in Session.objects.all():
        if str(s.get_decoded().get("_auth_user_id")) == str(user.pk) and s.session_key != keep:
            s.delete()
            n += 1
    return n


def pending_policies(user):
    return [k for k, p in POLICIES.items()
            if not Consent.objects.filter(user=user, policy=k, version=p["version"]).exists()]


def me_data(u):
    return {"id": u.pk, "username": u.username, "full_name": u.full_name, "email": u.email, "admin": u.is_staff,
            "quota": u.quota_bytes, "used": usage(u), "max_file": max_file_bytes(), "must_change_password": u.must_change_password,
            "pending_policies": pending_policies(u), "recovery_left": len(u.recovery_codes),
            "has_questions": bool(u.answer1_hash)}


def new_user(data, *, staff=False, quota):
    """Validates and creates a user with default folders. Call inside transaction.atomic()."""
    username = str(data.get("username", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    full_name = str(data.get("full_name", "")).strip()[:120]
    if not (3 <= len(username) <= 32) or not all(c.isalnum() or c in "._-" for c in username):
        raise ApiError("Username must be 3-32 letters, digits, dots, dashes or underscores.")
    try:
        validate_email(email)
    except ValidationError:
        raise ApiError("Enter a valid email address.")
    if not full_name:
        raise ApiError("Full name is required.")
    if User.objects.filter(username__iexact=username).exists() or User.objects.filter(email=email).exists():
        raise ApiError("That username or email is already registered.")
    if allocated() + quota > disk()["budget"]:
        raise ApiError("There is not enough unallocated storage on this server for another account.", 507)
    u = User(username=username, email=email, full_name=full_name, quota_bytes=quota, is_staff=staff)
    check_new_password(data.get("password"), data.get("confirm"), u)
    u.set_password(data["password"])
    u.save()
    Node.objects.bulk_create([Node(owner=u, name=n, is_dir=True) for n in DEFAULT_FOLDERS])
    return u


def set_questions(user, data):
    q1, q2 = data.get("question1"), data.get("question2")
    a1, a2 = normalize_answer(data.get("answer1")), normalize_answer(data.get("answer2"))
    if q1 not in QUESTIONS or q2 not in QUESTIONS or q1 == q2:
        raise ApiError("Choose two different security questions.")
    if len(a1) < 2 or len(a2) < 2:
        raise ApiError("Answers must be at least 2 characters.")
    user.question1, user.question2 = q1, q2
    user.answer1_hash, user.answer2_hash = make_password(a1), make_password(a2)


def accept(user):
    for k, p in POLICIES.items():
        Consent.objects.get_or_create(user=user, policy=k, version=p["version"])


@api("GET", auth=False)
def bootstrap(request):
    from . import maintenance
    get_token(request)
    return {"server_name": get_setting("server_name", "CLOUD DRIVE"), "setup_needed": not User.objects.filter(is_staff=True).exists(),
            "signup": get_setting("signup", True), "questions": QUESTIONS, "policies": POLICIES,
            "update": maintenance.update_state(),
            "user": me_data(request.user) if request.user.is_authenticated else None}


@api("POST", auth=False)
def setup(request):
    data = body(request)
    throttle(f"setup:{client_ip(request)}", 10)
    if User.objects.filter(is_staff=True).exists():
        raise ApiError("Setup has already been completed.", 403)
    code = settings.CD["setup_code"]
    if not code and client_ip(request) not in ("127.0.0.1", "::1"):
        raise ApiError("No setup code is configured. Run setup from this computer, or run 'clouddrive setup-code'.", 403)
    if code and not secrets.compare_digest(str(data.get("setup_code", "")).strip().upper().encode(), code.encode()):
        raise ApiError("Wrong setup code. Run 'clouddrive setup-code' on the server.", 403)
    d = disk()
    try:
        default = int(float(data.get("default_quota_gb") or 1) * GB)
    except (ValueError, OverflowError):
        raise ApiError("Default quota must be between 0 and 60 GB.")
    if not 0 < default <= 60 * GB:
        raise ApiError("Default quota must be between 0 and 60 GB.")
    with transaction.atomic():
        admin_quota = min(default, d["budget"])
        u = new_user(data, staff=True, quota=admin_quota)
        set_questions(u, data)
        codes = make_recovery_codes(u)
        u.save()
        accept(u)
        set_setting("server_name", str(data.get("server_name") or "CLOUD DRIVE")[:60])
        set_setting("default_quota", default)
        set_setting("signup", bool(data.get("signup", True)))
    login(request, u)
    audit(request, "setup.complete", security=True)
    return {"user": me_data(u), "recovery_codes": codes}


@api("POST", auth=False)
def signup(request):
    data = body(request)
    throttle(f"signup:{client_ip(request)}", 10, 3600)
    if not get_setting("signup", True):
        raise ApiError("Sign-up is disabled. Ask your administrator for an account.", 403)
    if not User.objects.filter(is_staff=True).exists():
        raise ApiError("The server has not been set up yet.", 403)
    if not (data.get("accept_terms") and data.get("accept_privacy")):
        raise ApiError("You must accept the Terms and the Privacy Policy.")
    with transaction.atomic():
        u = new_user(data, quota=get_setting("default_quota", GB))
        set_questions(u, data)
        codes = make_recovery_codes(u)
        u.save()
        accept(u)
    login(request, u)
    audit(request, "user.signup")
    return {"user": me_data(u), "recovery_codes": codes}


@api("POST", auth=False)
def signin(request):
    data = body(request)
    name = str(data.get("username", "")).strip()
    key = f"login:{name.lower()}:{client_ip(request)}"
    throttle(key, 8)
    throttle(f"login-ip:{client_ip(request)}", 40)
    real = User.objects.filter(username__iexact=name).first()
    u = authenticate(request, username=real.username if real else name, password=data.get("password", ""))
    if not u:
        audit(request, "login.failed", name, security=True)
        raise ApiError("Wrong username or password, or the account is blocked.", 401)
    clear_throttle(key)
    login(request, u)
    audit(request, "login")
    return {"user": me_data(u)}


@api("POST", auth=False)
def signout(request):
    logout(request)
    return {"ok": True}


@api("POST", auth=False)
def recover_questions(request):
    name = str(body(request).get("username", "")).strip()
    throttle(f"recover-q:{client_ip(request)}", 15)
    u = User.objects.filter(username__iexact=name, is_active=True).first()
    if u and u.question1:
        return {"questions": [u.question1, u.question2]}
    # Stable decoy so this endpoint does not reveal which usernames exist.
    i = sum(name.lower().encode()) % len(QUESTIONS)
    return {"questions": [QUESTIONS[i], QUESTIONS[(i + 2) % len(QUESTIONS)]]}


@api("POST", auth=False)
def recover_reset(request):
    """Requires both security answers AND a one-time recovery code."""
    data = body(request)
    name = str(data.get("username", "")).strip().lower()
    throttle(f"recover:{name}", 5, 3600)
    throttle(f"recover-ip:{client_ip(request)}", 15, 3600)
    u = User.objects.filter(username__iexact=name, is_active=True).first()
    code = str(data.get("recovery_code", "")).strip().lower()
    match = next((h for h in u.recovery_codes if check_password(code, h)), None) if u else None
    ok = bool(u and u.answer1_hash and match
              and check_password(normalize_answer(data.get("answer1")), u.answer1_hash)
              and check_password(normalize_answer(data.get("answer2")), u.answer2_hash))
    if not ok:
        audit(request, "recovery.failed", name, security=True)
        raise ApiError("Those details do not match. If you lost your recovery codes, ask your administrator.", 403)
    check_new_password(data.get("password"), data.get("confirm"), u)
    u.set_password(data["password"])
    u.recovery_codes.remove(match)
    u.must_change_password = False
    u.save()
    revoke_sessions(u)
    audit(request, "recovery.reset", actor=u.username, security=True)
    return {"ok": True}


@api("GET", "POST")
def profile(request):
    u = request.user
    if request.method == "POST":
        data = body(request)
        email = str(data.get("email", u.email)).strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise ApiError("Enter a valid email address.")
        if User.objects.filter(email=email).exclude(pk=u.pk).exists():
            raise ApiError("That email is already in use.")
        u.email = email
        u.full_name = str(data.get("full_name", u.full_name)).strip()[:120] or u.full_name
        u.save()
    return {"user": me_data(u)}


@api("POST")
def password(request):
    u, data = request.user, body(request)
    throttle(f"pw:{u.pk}", 8)
    if not u.check_password(data.get("current", "")):
        raise ApiError("Current password is wrong.", 403)
    check_new_password(data.get("password"), data.get("confirm"), u)
    u.set_password(data["password"])
    u.must_change_password = False
    u.save()
    update_session_auth_hash(request, u)
    revoke_sessions(u, keep=request.session.session_key)
    audit(request, "password.changed", security=True)
    return {"user": me_data(u)}


@api("POST")
def security(request):
    """Set security questions and issue fresh recovery codes (password required)."""
    u, data = request.user, body(request)
    throttle(f"sec:{u.pk}", 8)
    if not u.check_password(data.get("current", "")):
        raise ApiError("Current password is wrong.", 403)
    set_questions(u, data)
    codes = make_recovery_codes(u)
    u.save()
    audit(request, "security.updated", security=True)
    return {"recovery_codes": codes}


@api("POST")
def consent(request):
    accept(request.user)
    return {"user": me_data(request.user)}


@api("GET", "DELETE")
def sessions(request):
    if request.method == "DELETE":
        return {"revoked": revoke_sessions(request.user, keep=request.session.session_key)}
    n = sum(1 for s in Session.objects.filter(expire_date__gt=timezone.now())
            if str(s.get_decoded().get("_auth_user_id")) == str(request.user.pk))
    return {"count": n}
