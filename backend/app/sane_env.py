"""Bugout's settings names, filled into sane-core's.

sane-core reads its own settings from the environment under its own names
(``AUTH_GOOGLE_CLIENT_ID``, ``SIGNUP_MODE``, ``ALLOWED_ORIGINS``, ...).
Bugout's ``.env`` and 1Password items keep Bugout's names (``AUTH_GOOGLE_ID``,
``OWNER_EMAIL``, ``ALLOWED_EMAILS``, ``AUTH_URL``, ...), so an existing setup
keeps working. :func:`apply` fills each Sane setting from Bugout's, and only
where the Sane name is unset or empty, so a Sane setting given on its own
always wins.

It runs when the ``app`` package is first imported (``app/__init__.py``),
before anything builds Sane's settings: the API (``uvicorn app.main``), the
tests, and Sane's CLI through ``python -m app.cli``.

What it decides:

* Sign-in is Google and the emailed link only: no passwords, no Microsoft.
  Google is on when its client is set. The emailed link is sent through
  Resend when its key is set; without one it is printed to the API's log
  outside production (as Bugout's own sign-in did) and off in production.
  Neither is on for a demo site, which signs in with Sane's one-click demo
  user. ``DEMO_GOOGLE_SIGN_IN=1`` adds Google to a demo site, for the
  operator's own account (which an admin can keep through every reset): sign-up
  there is then by invite only, so a Google account gets in only with an
  invite from the demo's admin screen.
* Who may get an account (Sane's sign-up gate), picked by ``SIGNUP``:

  * ``open`` (the default): anyone may sign up (``SIGNUP_MODE=open``) and
    joins Bugout's group as a member. Every way in proves the email first
    (Google only passes a verified email; the emailed link proves the inbox),
    so an unproved address never gets in.
  * ``invite``: ``OWNER_EMAIL`` and ``ALLOWED_EMAILS`` are Sane's allowlist,
    and anyone holding an invite to Bugout's group may sign up too. With
    neither set, only invitees may.

  Either way ``OWNER_EMAIL`` is the admin.
* Sessions last 30 days, as Bugout's own did.
* The app's id is ``bugout`` (``APP_ID``): its own Connections, the
  openrouteservice key among them, are owned by ``app:bugout``.

The emailed sign-in link is sent by Sane's sign-in mail
(``sane_core.auth.email``), which in sane-core 1.1.0a2 reads
``RESEND_API_KEY`` and ``EMAIL_FROM`` from settings, not from a Connection;
Sane's ``send_email`` (over an ``smtp``/``resend`` Connection) is for an
app's own mail, and Bugout sends none. See docs/SANE.md.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, MutableMapping
from urllib.parse import urlsplit

DEFAULT_EMAIL_FROM = "Bugout <noreply@bugout.report>"
# The owner id of the app's own Connections (``app:bugout``): its service keys,
# and the email connection sane_core.email.send_email would send through.
APP_ID = "bugout"
# The module whose import registers Bugout's demo seeder (Sane's CLI imports it).
DEMO_SEED_MODULE = "app.adapters.sql.demo_seed"
SESSION_HOURS = 30 * 24
# ``SIGNUP``: who may make an account (see the module docstring).
SIGNUP_CHOICES = ("open", "invite")


def _flag(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes")


def _emails(value: str | None) -> list[str]:
    return [e.strip().lower() for e in (value or "").split(",") if e.strip()]


def _origin(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else ""


def sane_settings(env: Mapping[str, str]) -> dict[str, str]:
    """The Sane settings Bugout's own settings in ``env`` call for."""
    demo = _flag(env.get("DEMO"))
    google_id = env.get("AUTH_GOOGLE_CLIENT_ID") or env.get("AUTH_GOOGLE_ID") or ""
    google_secret = env.get("AUTH_GOOGLE_CLIENT_SECRET") or env.get("AUTH_GOOGLE_SECRET") or ""
    # A demo site has Google only when DEMO_GOOGLE_SIGN_IN asks for it.
    demo_google = demo and _flag(env.get("DEMO_GOOGLE_SIGN_IN"))
    google_on = demo_google or not demo
    resend = bool(env.get("RESEND_API_KEY"))
    prod = (env.get("ENV") or "").strip().lower() == "production"

    out = {
        "AUTH_PASSWORD_ENABLED": "false",
        "AUTH_MICROSOFT_ENABLED": "false",
        "AUTH_GOOGLE_ENABLED": str(bool(google_id and google_secret and google_on)).lower(),
        "AUTH_MAGIC_LINK_ENABLED": str((resend or not prod) and not demo).lower(),
        "MAGIC_LINK_PROVIDER": "resend" if resend or prod else "console",
        "AUTH_GOOGLE_CLIENT_ID": google_id,
        "AUTH_GOOGLE_CLIENT_SECRET": google_secret,
        "EMAIL_FROM": DEFAULT_EMAIL_FROM,
        "APP_ID": APP_ID,
        "SESSION_EXPIRE_HOURS": str(SESSION_HOURS),
        "JOBS_MODULES": DEMO_SEED_MODULE,
    }
    origin = _origin(env.get("AUTH_URL") or "")
    if origin:
        out["APP_BASE_URL"] = origin
        out["ALLOWED_ORIGINS"] = origin

    signup = (env.get("SIGNUP") or "open").strip().lower()
    if signup not in SIGNUP_CHOICES:
        msg = f"SIGNUP must be one of {', '.join(SIGNUP_CHOICES)}, not {signup!r}"
        raise ValueError(msg)
    if demo_google:
        # Google on a demo site: an account only with an invite, never open.
        out["SIGNUP_MODE"] = "invite_only"
    elif signup == "open":
        out["SIGNUP_MODE"] = "open"
    else:
        allowed = _emails(env.get("OWNER_EMAIL")) + _emails(env.get("ALLOWED_EMAILS"))
        out["SIGNUP_MODE"] = "allowlist" if allowed else "invite_only"
        if allowed:
            out["SIGNUP_ALLOWED_EMAILS"] = ",".join(dict.fromkeys(allowed))
    return {k: v for k, v in out.items() if v}


def async_database_url(url: str) -> str:
    """``DATABASE_URL`` with the asyncpg driver Sane opens it with.

    Docker, compose files and hosting panels write ``postgresql://`` (or
    ``postgres://``) with no driver. Bugout's own settings add ``+asyncpg``,
    but Sane reads ``DATABASE_URL`` as given, and SQLAlchemy then picks
    psycopg, which refuses the ``server_settings`` that Sane's migrations
    pass (``invalid connection option "server_settings"``): ``db upgrade``
    fails. A URL that already names a driver is left as it is.
    """
    stripped = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if stripped.startswith(prefix):
            return "postgresql+asyncpg://" + stripped[len(prefix) :]
    return url


def apply(environ: MutableMapping[str, str] | None = None) -> None:
    """Set each Sane setting from Bugout's where it is unset or empty.

    ``DATABASE_URL`` is the one setting changed in place: a URL with no driver
    gets asyncpg's (:func:`async_database_url`).
    """
    env = os.environ if environ is None else environ
    if env.get("DATABASE_URL"):
        env["DATABASE_URL"] = async_database_url(env["DATABASE_URL"])
    for key, value in sane_settings(env).items():
        if not env.get(key):
            env[key] = value
