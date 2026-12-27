"""Login with Google. Only ALLOWED_EMAIL gets in."""

import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import get_settings
from app.services import mailer

COOKIE = "jobpilot_session"
STATE_COOKIE = "jobpilot_state"
SESSION_DAYS = 14
LINK_SECONDS = 300
LINK_EVERY = 60  # seconds between login emails, so nobody can flood my inbox
_last_link = float("-inf")

router = APIRouter(prefix="/api/auth")


def _signer(salt: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().session_secret, salt=salt)


def _set_cookie(response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(name, value, max_age=max_age, httponly=True, samesite="lax", path="/",
                        secure=get_settings().frontend_url.startswith("https://"))


def is_me(email: str) -> bool:
    return secrets.compare_digest(email.strip().lower().encode(), get_settings().allowed_email.strip().lower().encode())


def require_login(request: Request) -> str:
    try:
        email = _signer("session").loads(request.cookies.get(COOKIE, ""), max_age=SESSION_DAYS * 86400)
    except BadSignature:
        raise HTTPException(401, "Please log in") from None
    if not is_me(email):
        raise HTTPException(401, "Please log in")
    return email


def _log_in(email: str) -> RedirectResponse:
    response = RedirectResponse(get_settings().frontend_url + "/", 303)
    _set_cookie(response, COOKIE, _signer("session").dumps(email), SESSION_DAYS * 86400)
    return response


def _failed(code: str) -> RedirectResponse:
    return RedirectResponse(f"{get_settings().frontend_url}/login?error={code}", 303)


def _redirect_uri() -> str:
    return get_settings().frontend_url + "/api/auth/callback"


@router.get("/login")
def login():
    s = get_settings()
    if not s.google_client_id:
        return _failed("setup")
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": s.google_client_id, "redirect_uri": _redirect_uri(), "response_type": "code",
        "scope": "openid email", "state": state, "nonce": nonce, "login_hint": s.allowed_email}), 303)
    _set_cookie(response, STATE_COOKIE, _signer("state").dumps([state, nonce]), 600)
    return response


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = ""):
    s = get_settings()
    try:
        expected, nonce = _signer("state").loads(request.cookies.get(STATE_COOKIE, ""), max_age=600)
    except BadSignature:
        return _failed("expired")
    if not code or not secrets.compare_digest(state.encode(), expected.encode()):
        return _failed("expired")
    reply = httpx.post("https://oauth2.googleapis.com/token", timeout=20, data={
        "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "redirect_uri": _redirect_uri(), "grant_type": "authorization_code"})
    if reply.status_code != 200:
        return _failed("google")
    try:
        claims = id_token.verify_oauth2_token(reply.json()["id_token"], GoogleRequest(), s.google_client_id)
    except ValueError:
        return _failed("google")
    if claims.get("nonce") != nonce or not claims.get("email_verified") or not is_me(claims.get("email", "")):
        return _failed("denied")
    response = _log_in(claims["email"])
    response.delete_cookie(STATE_COOKIE, path="/")
    return response


def make_login_link() -> str:
    token = _signer("link").dumps(get_settings().allowed_email)
    return f"{get_settings().frontend_url}/api/auth/link?token={token}"


@router.post("/email-link")
def email_link():
    """Sends the login link, always and only to ALLOWED_EMAIL."""
    global _last_link
    if get_settings().google_client_id:
        return RedirectResponse(get_settings().frontend_url + "/api/auth/login", 303)
    if time.monotonic() - _last_link >= LINK_EVERY:
        _last_link = time.monotonic()
        try:
            mailer.send_note("Your JobPilot login link", f"Open this within 5 minutes:\n\n{make_login_link()}\n\n"
                             "If you did not ask for it, ignore this email.")
        except mailer.MailError:
            _last_link = float("-inf")
            return _failed("mail")
    return RedirectResponse(get_settings().frontend_url + "/login?sent=1", 303)


@router.get("/link")
def link(token: str = ""):
    """Used before Google login is set up. Switches itself off once GOOGLE_CLIENT_ID exists."""
    if get_settings().google_client_id:
        raise HTTPException(404)
    try:
        email = _signer("link").loads(token, max_age=LINK_SECONDS)
    except BadSignature:
        return _failed("expired")
    return _log_in(email) if is_me(email) else _failed("denied")


@router.post("/logout")
def logout():
    response = RedirectResponse(get_settings().frontend_url + "/login", 303)
    response.delete_cookie(COOKIE, path="/")
    return response
