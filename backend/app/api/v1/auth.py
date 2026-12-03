"""Sign-in: Google, emailed magic link, and the insecure demo login (DEMO=1 only).

Sessions follow Sane: an opaque token in an httpOnly cookie, stored hashed.
Form posts redirect back to the screens, so the login page works without JS.
"""

from __future__ import annotations

import html
import logging
from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from ...adapters.sql.base import utcnow
from ...adapters.sql.demo_seed import demo_user_exists
from ...adapters.sql.repositories import SqlMemberRepository
from ...domain import views
from ...domain.access import AccessDenied, normalize_email
from ...domain.demo import DEMO_CREDENTIALS, DEMO_PASSWORD
from ...domain.errors import NotFound
from ..deps import Access, ContainerDep, CurrentUser, DbSession, MagicLinks, Sessions

log = logging.getLogger("bugout.auth")
router = APIRouter(prefix="/auth", tags=["auth"])


def magic_link_email(url: str, minutes: int) -> str:
    link = html.escape(url, quote=True)
    return (
        '<div style="font-family:system-ui,sans-serif;max-width:480px">'
        "<h2>Your Bugout sign-in link</h2>"
        f"<p>Tap to sign in. This link works once and is valid for {minutes} minutes.</p>"
        f'<p><a href="{link}" style="display:inline-block;background:#7b1c2b;color:#fff;'
        'padding:10px 18px;border-radius:8px;text-decoration:none">Sign in</a></p>'
        '<p style="color:#667;font-size:12px">If you didn\'t request this, ignore this email.</p>'
        "</div>"
    )


def _safe_next(value: str | None) -> str:
    # Only same-site paths, never an absolute or protocol-relative URL.
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return "/map"


def _login_error(kind: str) -> RedirectResponse:
    return RedirectResponse(f"/login?error={quote(kind)}", status_code=303)


async def start_session(
    request: Request, c: ContainerDep, sessions: Sessions, user_id: str, to: str
) -> RedirectResponse:
    token = await sessions.create(
        user_id,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    resp = RedirectResponse(to, status_code=303)
    resp.set_cookie(
        c.settings.session_cookie_name,
        token,
        max_age=c.settings.session_ttl_days * 86400,
        httponly=True,
        secure=c.settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return resp


@router.get("/me")
async def me(user: CurrentUser) -> dict[str, Any]:
    return views.me_view(user)


@router.get("/providers")
async def providers(c: ContainerDep) -> dict[str, bool]:
    s = c.settings
    return {
        "demo": s.demo,
        "google": s.google_enabled and not s.demo,
        "email": s.email_enabled and not s.demo,
    }


@router.post("/logout")
async def logout(request: Request, c: ContainerDep, sessions: Sessions) -> Response:
    await sessions.revoke(request.cookies.get(c.settings.session_cookie_name))
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(c.settings.session_cookie_name, path="/")
    return resp


# ---- Google -----------------------------------------------------------------


@router.get("/google/login")
async def google_login(request: Request, c: ContainerDep, next: str | None = None) -> Response:
    oauth = request.app.state.oauth
    if oauth is None or c.settings.demo:
        raise NotFound("Google sign-in isn't configured")
    request.session["next"] = _safe_next(next)
    redirect_uri = c.settings.public_url + c.settings.google_redirect_path
    return await oauth.google.authorize_redirect(request, redirect_uri)


async def google_callback(
    request: Request, c: ContainerDep, sessions: Sessions, access: Access, s: DbSession
) -> Response:
    oauth = request.app.state.oauth
    if oauth is None:
        return _login_error("Configuration")
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception:  # noqa: BLE001 - state mismatch, denied consent, network
        log.warning("google callback failed", exc_info=True)
        return _login_error("OAuthCallback")
    info = token.get("userinfo") or {}
    if not info.get("email") or not info.get("email_verified", False):
        return _login_error("AccessDenied")
    try:
        member = await access.sign_in(
            info["email"], name=info.get("name"), image=info.get("picture")
        )
    except AccessDenied:
        return _login_error("AccessDenied")
    await SqlMemberRepository(s).touch_profile(
        member.id, name=info.get("name"), image=info.get("picture")
    )
    return await start_session(
        request, c, sessions, member.id, _safe_next(request.session.pop("next", None))
    )


router.add_api_route("/google/callback", google_callback, methods=["GET"], include_in_schema=False)


# ---- Email magic link ---------------------------------------------------------


@router.post("/magic-link")
async def request_magic_link(
    request: Request,
    c: ContainerDep,
    access: Access,
    links: MagicLinks,
    email: Annotated[str, Form()],
) -> Response:
    e = normalize_email(email)
    if not e:
        return _login_error("InvalidEmail")
    if c.settings.demo:
        return _login_error("Configuration")
    client_ip = request.client.host if request.client else "unknown"
    if not c.signin_ip_limiter.allow(client_ip):
        log.warning("sign-in email limit reached for one client")
        return _login_error("RateLimited")
    # Only send to addresses that may sign in, and at most a few per window per
    # address, but answer the same either way so the form can't be used to probe
    # the invite list or to see the per-address limit.
    since = utcnow() - timedelta(minutes=c.settings.magic_link_window_minutes)
    if (
        await access.may_sign_in(e)
        and await links.issued_since(e, since) < c.settings.magic_link_max_per_email
    ):
        raw = await links.issue(e)
        # The link opens a confirm page; only its button uses the token, so mail
        # filters that open links ahead of people don't burn it.
        url = f"{c.settings.public_url}/login/verify?token={raw}"
        await c.mailer.send(
            to=e,
            subject="Your Bugout sign-in link",
            html=magic_link_email(url, c.settings.magic_link_minutes),
        )
    return RedirectResponse("/login?verify=1", status_code=303)


@router.get("/magic-link/consume", include_in_schema=False)
async def magic_link_landing(token: str = "") -> Response:
    """Links sent before the confirm page existed: show the page, don't sign in."""
    return RedirectResponse(f"/login/verify?token={quote(token)}", status_code=303)


@router.post("/magic-link/consume")
async def consume_magic_link(
    request: Request,
    c: ContainerDep,
    sessions: Sessions,
    links: MagicLinks,
    access: Access,
    token: Annotated[str, Form()] = "",
) -> Response:
    email = await links.consume(token)
    if email is None:
        return _login_error("Verification")
    try:
        member = await access.sign_in(email)
    except AccessDenied:
        return _login_error("AccessDenied")
    return await start_session(request, c, sessions, member.id, "/map")


# ---- Demo (DEMO=1 only) --------------------------------------------------------


@router.post("/demo")
async def demo_login(
    request: Request,
    c: ContainerDep,
    sessions: Sessions,
    s: DbSession,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()] = DEMO_PASSWORD,
) -> Response:
    if not c.settings.demo:
        raise NotFound("Not found")
    user_id = DEMO_CREDENTIALS.get(username.strip().lower())
    if user_id is None or password != DEMO_PASSWORD or not await demo_user_exists(s, user_id):
        return _login_error("CredentialsSignin")
    return await start_session(request, c, sessions, user_id, "/map")
