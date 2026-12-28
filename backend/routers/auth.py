"""Local accounts and OIDC login with opaque, revocable server-side sessions."""
import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from pwdlib import PasswordHash

from backend.database import SessionLocal
from backend.models import AuthUser, AuthSession, Engagement, EngagementMember, AuditEvent, LoginThrottle

router = APIRouter(prefix="/auth", tags=["authentication"])
passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(24))
COOKIE = "rl_session"


def audit(actor, action, outcome="success"):
    with SessionLocal() as db:
        db.add(AuditEvent(actor_id=actor, action=action, outcome=outcome))
        db.commit()


def bootstrap():
    with SessionLocal() as db:
        if db.query(AuthUser).filter(AuthUser.is_admin.is_(True)).first():
            return
        password = os.environ.get("REDLEDGER_ADMIN_PASSWORD")
        if not password:
            return
        if len(password) < 12:
            raise RuntimeError("REDLEDGER_ADMIN_PASSWORD must contain at least 12 characters")
        username = os.environ.get("REDLEDGER_ADMIN_USERNAME", "admin")
        if db.query(AuthUser).filter(AuthUser.username == username).first():
            raise RuntimeError("Bootstrap administrator username is already assigned")
        db.add(AuthUser(username=username, password_hash=passwords.hash(password), is_admin=True))
        db.commit()


def secure_cookie():
    return os.environ.get("REDLEDGER_PUBLIC_URL", "http://localhost:8000").startswith("https://")


def identity(user):
    return {"id": user.id, "username": user.username, "is_admin": user.is_admin}


def issue_session(user, response, db):
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id,
                       csrf_token=csrf, expires_at=datetime.utcnow() + timedelta(hours=12)))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, secure=secure_cookie(), samesite="lax", max_age=43200, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"user": identity(user), "csrf_token": csrf}


def current_session(request, db):
    token = request.cookies.get(COOKIE, "")
    session = db.get(AuthSession, hashlib.sha256(token.encode()).hexdigest()) if token else None
    if not session or session.expires_at <= datetime.utcnow():
        raise HTTPException(401, "Sign in required")
    user = db.get(AuthUser, session.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Sign in required")
    return user, session


def check_origin(request):
    origin = request.headers.get("origin")
    allowed = {str(request.base_url).rstrip("/")}
    allowed.update(o.strip() for o in os.environ.get("REDLEDGER_CORS_ORIGINS", "").split(",") if o.strip() and o.strip() != "*")
    if origin and origin not in allowed:
        raise HTTPException(403, "Untrusted request origin")


def require_admin(request):
    if not getattr(request.state, "is_admin", False):
        raise HTTPException(403, "Administrator access required")


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


@router.get("/methods")
def methods():
    with SessionLocal() as db:
        return {"local": True, "oidc": bool(os.environ.get("REDLEDGER_OIDC_ISSUER")),
                "setup_required": not bool(db.query(AuthUser).filter(AuthUser.is_admin.is_(True)).first())}


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    check_origin(request)
    key = hashlib.sha256((request.client.host if request.client else "unknown").encode()).hexdigest()
    with SessionLocal() as db:
        throttle = db.get(LoginThrottle, key)
        now = datetime.utcnow()
        if not throttle:
            throttle = LoginThrottle(key=key, attempts=0, window_start=now)
            db.add(throttle)
        if now - throttle.window_start > timedelta(minutes=15):
            throttle.attempts, throttle.window_start = 0, now
        if throttle.attempts >= 10:
            raise HTTPException(429, "Too many sign-in attempts; retry later")
        user = db.query(AuthUser).filter(AuthUser.username == body.username).first()
        valid, upgraded = passwords.verify_and_update(body.password, user.password_hash if user and user.password_hash else DUMMY_HASH)
        if not user or not user.active or not user.password_hash or not valid:
            throttle.attempts += 1
            db.commit()
            audit(None, "login", "denied")
            raise HTTPException(401, "Invalid username or password")
        throttle.attempts = 0
        if upgraded:
            user.password_hash = upgraded
        result = issue_session(user, response, db)
        audit(user.id, "login")
        return result


@router.get("/session")
def session_info(request: Request, response: Response):
    with SessionLocal() as db:
        user, session = current_session(request, db)
        response.headers["Cache-Control"] = "no-store"
        return {"user": identity(user), "csrf_token": session.csrf_token}


@router.post("/logout")
def logout(request: Request, response: Response):
    with SessionLocal() as db:
        user, session = current_session(request, db)
        db.delete(session)
        db.commit()
        response.delete_cookie(COOKIE, path="/")
        audit(user.id, "logout")
        return {"message": "Signed out"}


class UserCreate(Login):
    is_admin: bool = False


@router.post("/users", status_code=201)
def create_user(body: UserCreate, request: Request):
    require_admin(request)
    if len(body.password) < 12:
        raise HTTPException(422, "Password must contain at least 12 characters")
    with SessionLocal() as db:
        if db.query(AuthUser).filter(AuthUser.username == body.username).first():
            raise HTTPException(409, "Username already exists")
        user = AuthUser(username=body.username, password_hash=passwords.hash(body.password), is_admin=body.is_admin)
        db.add(user)
        db.commit()
        return identity(user)


@router.get("/users")
def list_users(request: Request):
    require_admin(request)
    with SessionLocal() as db:
        return [{**identity(user), "active": user.active, "oidc": bool(user.oidc_identity), "oidc_subject": json.loads(user.oidc_identity)[1] if user.oidc_identity else None} for user in db.query(AuthUser).all()]


class UserStatus(BaseModel):
    active: bool


@router.patch("/users/{user_id}")
def set_user_status(user_id: int, body: UserStatus, request: Request):
    require_admin(request)
    if user_id == request.state.user_id:
        raise HTTPException(409, "Cannot disable your own account")
    with SessionLocal() as db:
        user = db.get(AuthUser, user_id)
        if not user:
            raise HTTPException(404, "Account not found")
        user.active = body.active
        db.query(AuthSession).filter(AuthSession.user_id == user_id).delete()
        db.commit()
        return identity(user)


class Membership(BaseModel):
    user_id: int
    role: str = Field(pattern="^(viewer|editor)$")


@router.get("/engagements/{engagement_id}/members")
def members(engagement_id: int, request: Request):
    require_admin(request)
    with SessionLocal() as db:
        return [{"user_id": m.user_id, "role": m.role} for m in db.query(EngagementMember).filter_by(engagement_id=engagement_id)]


@router.put("/engagements/{engagement_id}/members")
def set_member(engagement_id: int, body: Membership, request: Request):
    require_admin(request)
    with SessionLocal() as db:
        if not db.get(Engagement, engagement_id) or not db.get(AuthUser, body.user_id):
            raise HTTPException(404, "Engagement or account not found")
        row = db.get(EngagementMember, (engagement_id, body.user_id))
        if row:
            row.role = body.role
        else:
            db.add(EngagementMember(engagement_id=engagement_id, **body.model_dump()))
        db.commit()
        return body.model_dump()


@router.delete("/engagements/{engagement_id}/members/{user_id}", status_code=204)
def remove_member(engagement_id: int, user_id: int, request: Request):
    require_admin(request)
    with SessionLocal() as db:
        db.query(EngagementMember).filter_by(engagement_id=engagement_id, user_id=user_id).delete()
        db.commit()


@router.get("/audit")
def audit_events(request: Request):
    require_admin(request)
    with SessionLocal() as db:
        return [{"id": e.id, "actor_id": e.actor_id, "action": e.action, "outcome": e.outcome, "created_at": e.created_at}
                for e in db.query(AuditEvent).order_by(AuditEvent.id.desc()).limit(200)]


def oidc_client():
    issuer = os.environ.get("REDLEDGER_OIDC_ISSUER", "").rstrip("/")
    url = urlsplit(issuer)
    if not issuer or url.scheme != "https" or not url.hostname or url.username or url.query or url.fragment:
        raise HTTPException(503, "Configure an HTTPS OIDC issuer")
    client_id = os.environ.get("REDLEDGER_OIDC_CLIENT_ID")
    if not client_id:
        raise HTTPException(503, "OIDC client is not configured")
    registry = OAuth()
    return registry.register("provider", client_id=client_id,
        client_secret=os.environ.get("REDLEDGER_OIDC_CLIENT_SECRET"),
        server_metadata_url=issuer + "/.well-known/openid-configuration",
        client_kwargs={"scope": "openid profile email", "code_challenge_method": "S256"}), issuer


@router.get("/oidc/login")
async def oidc_login(request: Request):
    client, _ = oidc_client()
    public = os.environ.get("REDLEDGER_PUBLIC_URL", "http://localhost:8000").rstrip("/")
    return await client.authorize_redirect(request, public + "/api/auth/oidc/callback")


@router.get("/oidc/callback")
async def oidc_callback(request: Request):
    client, issuer = oidc_client()
    try:
        token = await client.authorize_access_token(request)
        info = token.get("userinfo")
        if not info or info.get("iss") != issuer or not info.get("sub"):
            raise ValueError("Invalid OIDC identity")
    except Exception:
        audit(None, "oidc_login", "denied")
        raise HTTPException(401, "OIDC sign-in failed")
    key = json.dumps([issuer, info["sub"]], separators=(",", ":"))
    with SessionLocal() as db:
        user = db.query(AuthUser).filter_by(oidc_identity=key).first()
        if not user:
            user = AuthUser(username="sso_" + secrets.token_hex(8), oidc_identity=key)
            db.add(user)
            db.flush()
        if not user.active:
            raise HTTPException(403, "Account disabled")
        response = RedirectResponse("/", status_code=303)
        issue_session(user, response, db)
        audit(user.id, "oidc_login")
        request.session.clear()
        return response


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


@router.post("/password")
def change_password(body: PasswordChange, request: Request, response: Response):
    with SessionLocal() as db:
        user, _ = current_session(request, db)
        if not user.password_hash or not passwords.verify(body.current_password, user.password_hash):
            raise HTTPException(403, "Current password is incorrect")
        user.password_hash = passwords.hash(body.new_password)
        db.query(AuthSession).filter_by(user_id=user.id).delete()
        return issue_session(user, response, db)
