"""The HTTP layer over a real (migrated) database, with fake upstream feeds.

Sign-in is Sane's (``/api/v1/auth/*``, the ``sane_session`` cookie); Bugout
answers who may use it (``/api/v1/membership``) and everything else.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sane_core.auth.models import User
from sane_core.auth.service import create_session, create_user
from sane_core.demo import seed_demo
from sane_core.plugins import loader as plugin_loader
from sane_core.plugins.builtin.oauth_connect import magic_link as sane_magic_link
from sqlalchemy import func, select

from app import sane_env
from app.adapters.sql.members import SqlMemberRepository
from app.api import create_app
from app.config import Settings

from .conftest import ORIGIN, load_demo_seeders
from .fakes import FakeAlerts, FakeGeocoder, FakeHazards, FakeRouter

pytestmark = pytest.mark.anyio


def make_settings(url: str, **kw) -> Settings:
    return Settings(_env_file=None, database_url=url, feed_cache_seconds=0, **kw)


def build(url: str, **kw):
    return create_app(
        make_settings(url, **kw),
        hazards=FakeHazards(),
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        router=FakeRouter(),
    )


@pytest.fixture
async def demo_app(configure, database_url):
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    app = build(database_url, demo=True)
    c = app.state.container
    async for s in c.db.session():
        assert (await seed_demo(s)).created
    async for s in c.db.session():
        assert not (await seed_demo(s)).created  # idempotent
    yield app
    await c.close()


@pytest.fixture
async def live_app(configure, database_url):
    """Not a demo: Google off, emailed links on (printed to the log)."""
    await configure(
        DEMO="false",
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="console",
        SIGNUP_MODE="allowlist",
        SIGNUP_ALLOWED_EMAILS="owner@example.com,friend@example.com",
    )
    app = build(database_url, owner_email="Owner@Example.com")
    yield app
    await app.state.container.close()


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN, follow_redirects=False
    )


async def demo_login(c: httpx.AsyncClient) -> None:
    r = await c.post("/api/v1/auth/demo")
    assert r.status_code == 200 and r.json()["email"] == "demo@example.com"
    assert "sane_session" in c.cookies


async def sign_in_as(app, c: httpx.AsyncClient, email: str, *, create: bool = False) -> str:
    """Open a Sane session for ``email`` directly (as a finished sign-in would)."""
    async for s in app.state.container.db.session():
        user = await s.scalar(select(User).where(func.lower(User.email) == email))
        if user is None and create:
            user = await create_user(s, email=email, email_verified=True)
        assert user is not None
        _, token = await create_session(s, user=user)
        user_id = user.id
    c.cookies.set("sane_session", token)
    return user_id


async def test_health_and_envelope(demo_app):
    async with client(demo_app) as c:
        assert (await c.get("/api/v1/health")).json()["status"] == "ok"
        r = await c.get("/api/v1/landmarks")
        assert r.status_code == 401
        body = r.json()
        assert body["error"] == "not_authenticated" and body["message"] and body["trace_id"]
        assert (await c.get("/api/v1/membership")).status_code == 401
        providers = (await c.get("/api/v1/auth/providers")).json()
        assert providers["demo"] is not None
        assert providers["password"] is False and providers["magic_link"] is False
        assert providers["oauth"] == []


async def test_demo_login_and_landmarks(demo_app):
    async with client(demo_app) as admin, client(demo_app) as member:
        await demo_login(admin)
        maya = await sign_in_as(demo_app, member, "demo2@example.com")
        me = (await member.get("/api/v1/auth/me")).json()
        assert me["id"] == maya and me["display_name"] == "Maya Chen"
        ms = (await member.get("/api/v1/membership")).json()
        assert ms["userId"] == maya and ms["role"] == "member" and ms["groupId"]
        assert (await admin.get("/api/v1/membership")).json()["role"] == "admin"

        mine = (await member.get("/api/v1/landmarks")).json()
        assert {lm["name"] for lm in mine if not lm["shared"]} == {
            "Home",
            "Rally: the marina lot",
            "Mom's place",
        }
        assert sum(lm["shared"] for lm in mine) == 5
        assert {"userId", "createdAt", "updatedAt"} <= set(mine[0])
        # Times always carry an offset, so browsers don't read them as local time.
        assert mine[0]["createdAt"].endswith("+00:00")

        r = await member.post(
            "/api/v1/landmarks",
            json={"name": "Office", "kind": "place", "lat": 47.66, "lng": -117.40, "shared": True},
        )
        assert r.status_code == 201
        new = r.json()
        assert new["shared"] is False and new["userId"] == maya

        bad = await member.post("/api/v1/landmarks", json={"name": "", "kind": "home"})
        assert bad.status_code == 422 and bad.json()["error"] == "validation_error"
        assert (await member.post("/api/v1/landmarks", content=b"not json")).status_code == 422

        # The admin can't see a member's private landmark at all.
        r = await admin.patch(f"/api/v1/landmarks/{new['id']}", json={"name": "x"})
        assert r.status_code == 404

        shared = next(lm for lm in mine if lm["shared"])
        r = await member.delete(f"/api/v1/landmarks/{shared['id']}")
        assert r.status_code == 403 and r.json()["error"] == "not_allowed"

        r = await member.patch(f"/api/v1/landmarks/{new['id']}", json={"notes": "3rd floor"})
        assert r.json()["notes"] == "3rd floor"
        assert (await member.delete(f"/api/v1/landmarks/{new['id']}")).status_code == 204
        assert (await member.delete(f"/api/v1/landmarks/{new['id']}")).status_code == 404


async def test_status_map_alerts_geocode_route(demo_app):
    async with client(demo_app) as c:
        await demo_login(c)
        lms = (await c.get("/api/v1/landmarks")).json()
        status = (await c.get("/api/v1/landmarks/status")).json()
        assert set(status["statuses"]) == {lm["id"] for lm in lms}
        assert status["home"]["has"] is True

        md = (await c.get("/api/v1/map-data")).json()
        assert md["errors"] == [] and md["evacZones"]["features"][0]["properties"]["__level"] == 3

        al = (await c.get("/api/v1/alerts", params={"lat": 47.6, "lng": -117.4})).json()
        assert al["alerts"][0]["severity"] == "Severe" and "error" not in al
        assert (await c.get("/api/v1/alerts")).status_code == 422

        geo = (await c.get("/api/v1/geocode", params={"q": "Main"})).json()
        assert geo[0]["label"].startswith("Main")
        assert (await c.get("/api/v1/geocode", params={"q": "ab"})).json() == []

        a, b = lms[0]["id"], lms[1]["id"]
        rd = (await c.post("/api/v1/route-danger", json={"fromId": a, "toId": b})).json()
        assert rd["mode"] == "straight-line" and rd["worst"] in ("none", "l2", "l3")
        assert len(rd["coords"]) == 2
        r = await c.post("/api/v1/route-danger", json={"fromId": a, "toId": "nope"})
        assert r.status_code == 404
        assert (await c.post("/api/v1/route-danger", json={})).status_code == 422


# The map's public reads: anyone may make them, signed in or not.
PUBLIC_READS = [
    ("GET", "/api/v1/zones", None),
    ("GET", "/api/v1/map-layers", None),
    ("GET", "/api/v1/map-data", None),
    ("GET", "/api/v1/alerts?lat=47.6&lng=-117.4", None),
]
# Everything personal, plus the lookups that call paid or limited services.
MEMBERS_ONLY = [
    ("GET", "/api/v1/landmarks", None),
    ("POST", "/api/v1/landmarks", {"name": "X", "kind": "place", "lat": 47.6, "lng": -117.4}),
    ("GET", "/api/v1/landmarks/status", None),
    ("PATCH", "/api/v1/landmarks/some-id", {"name": "Y"}),
    ("DELETE", "/api/v1/landmarks/some-id", None),
    ("GET", "/api/v1/geocode?q=Main", None),
    ("POST", "/api/v1/route-danger", {"fromId": "a", "toId": "b"}),
    ("GET", "/api/v1/membership", None),
    ("GET", "/api/v1/admin", None),
    ("GET", "/api/v1/admin/connections", None),
]


async def _call(c: httpx.AsyncClient, method: str, path: str, body) -> httpx.Response:
    # Sane's CSRF check wants the site's own Origin on a write.
    return await c.request(method, path, json=body, headers={"Origin": ORIGIN})


async def test_signed_out_visitors_browse_the_public_map(demo_app):
    async with client(demo_app) as c:
        for method, path, body in PUBLIC_READS:
            r = await _call(c, method, path, body)
            assert r.status_code == 200, (path, r.text)
        for method, path, body in MEMBERS_ONLY:
            r = await _call(c, method, path, body)
            assert r.status_code == 401, (method, path, r.status_code)
            assert r.json()["error"] == "not_authenticated"
        assert "sane_session" not in c.cookies

        # Public data only: the layers and alerts, nothing about a group or a person.
        md = (await c.get("/api/v1/map-data")).json()
        layers = {"evacZones", "firePerimeters", "fireLocations"}
        assert set(md) == layers | {"fetchedAt", "errors", "notice"}
        assert md["evacZones"]["features"][0]["properties"]["__level"] == 3
        al = (await c.get("/api/v1/alerts", params={"lat": 47.6, "lng": -117.4})).json()
        assert set(al) == {"geojson", "alerts"}
        assert (await c.get("/api/v1/alerts")).status_code == 422
        bad = await c.get("/api/v1/alerts", params={"lat": "nan", "lng": -117.4})
        assert bad.status_code == 422
        assert (await c.get("/api/v1/alerts", params={"lat": 95, "lng": 0})).status_code == 422


async def test_signed_out_reads_touch_no_group(live_app):
    # Not a demo: the public reads never make or read Bugout's group.
    async with client(live_app) as c:
        for method, path, body in PUBLIC_READS:
            assert (await _call(c, method, path, body)).status_code == 200, path
    assert live_app.state.container._group_id is None


async def test_public_reads_are_limited_per_visitor(configure, database_url):
    # A demo not seeded yet: the public reads need no group, so they answer anyway.
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    app = build(
        database_url, demo=True, rate_limit_alerts="2/minute", rate_limit_map_data="3/minute"
    )
    try:
        async with client(app) as c:
            for _ in range(2):
                assert (await c.get(PUBLIC_READS[3][1])).status_code == 200
            r = await c.get(PUBLIC_READS[3][1])
            assert r.status_code == 429 and r.json()["error"] == "rate_limited"
            assert int(r.headers["Retry-After"]) >= 1
            for _ in range(3):
                assert (await c.get("/api/v1/map-data")).status_code == 200
            assert (await c.get("/api/v1/map-data")).status_code == 429
            # The fixed reads have no limit of their own.
            for _ in range(5):
                assert (await c.get("/api/v1/zones")).status_code == 200
    finally:
        await app.state.container.close()


def test_a_bad_rate_limit_setting_fails_at_startup():
    with pytest.raises(ValueError):
        Settings(_env_file=None, rate_limit_alerts="lots")


async def test_zones_and_map_layers_come_from_the_api(demo_app):
    async with client(demo_app) as c:
        zones = (await c.get("/api/v1/zones")).json()
        assert zones[0]["id"] == "spokane" and zones[0]["hazards"] == ["wildfire"]
        assert len({z["id"] for z in zones}) == len(zones) > 1
        assert set(zones[0]) == {"id", "label", "region", "lat", "lng", "zoom", "hazards"}

        layers = (await c.get("/api/v1/map-layers")).json()
        assert layers["tiles"]["url"] and layers["tiles"]["attribution"]
        ids = [layer["id"] for layer in layers["layers"]]
        assert ids == ["evac-zones", "fire-perimeters", "fire-locations"]
        evac = layers["layers"][0]
        assert evac["style"]["colorProperty"] == "__level"
        assert set(evac["style"]["colorMap"]) == {"1", "2", "3"}


async def test_demo_fire_runs_through_the_maps_plugin(configure, database_url):
    # No hazard override: the container's own maps adapter serves the made-up fire.
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    load_demo_seeders()
    app = create_app(
        make_settings(database_url, demo=True),
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        router=FakeRouter(),
    )
    async for s in app.state.container.db.session():
        assert (await seed_demo(s)).created
    try:
        async with client(app) as c:
            await demo_login(c)
            md = (await c.get("/api/v1/map-data")).json()
            assert md["errors"] == [] and "Not real" in md["notice"]
            assert md["evacZones"]["features"][0]["properties"]["__level"] in (1, 2, 3)
            status = (await c.get("/api/v1/landmarks/status")).json()
            assert status["home"]["status"] == "l2"

            spokane = [
                lm for lm in (await c.get("/api/v1/landmarks")).json() if 47 < lm["lat"] < 48
            ]
            lms = {lm["name"]: lm["id"] for lm in spokane}
            body = {"fromId": lms["Home"], "toId": lms["Family rally point"]}
            rd = (await c.post("/api/v1/route-danger", json=body)).json()
            # Leaving home means leaving its Level 2 zone; the route check says so.
            assert rd["missingLayers"] == [] and rd["worst"] in ("l2", "l3")
            assert rd["activeEvacZones"]

            layers = (await c.get("/api/v1/map-layers")).json()["layers"]
            assert all(layer["fetchedAt"] for layer in layers)
    finally:
        await app.state.container.close()


async def test_the_maps_plugin_is_turned_on(demo_app):
    # Pinned in [tool.sane.plugins], so the plugin host loads it and mounts its routes.
    status = plugin_loader.get_status("maps")
    assert status is not None and status.state.value == "loaded", status
    async with client(demo_app) as c:
        # Its own routes need a Sane sign-in (B3); Bugout serves the layers itself.
        r = await c.get("/api/v1/plugins/maps/layers")
    assert r.status_code == 401 and r.json()["error"] == "not_authenticated"


async def test_admin_invites(demo_app):
    async with client(demo_app) as admin, client(demo_app) as member:
        await demo_login(admin)
        await sign_in_as(demo_app, member, "demo2@example.com")
        assert (await member.get("/api/v1/admin")).status_code == 403
        ov = (await admin.get("/api/v1/admin")).json()
        assert len(ov["members"]) == 6 and len(ov["pendingInvites"]) == 2
        assert {m["name"] for m in ov["members"]} >= {"Dana Ops (Demo Admin)", "Maya Chen"}

        r = await admin.post("/api/v1/admin/invites", json={"email": "New@Example.com"})
        assert r.status_code == 201 and r.json()["email"] == "new@example.com"
        r = await admin.post("/api/v1/admin/invites", json={"email": "new@example.com"})
        assert r.status_code == 200 and r.json() == {"added": False}
        r = await admin.post("/api/v1/admin/invites", json={"email": "demo3@example.com"})
        assert r.json() == {"added": False}  # already a member
        r = await admin.post("/api/v1/admin/invites", json={"email": "nope"})
        assert r.status_code == 422

        invite_id = next(
            i["id"]
            for i in (await admin.get("/api/v1/admin")).json()["pendingInvites"]
            if i["email"] == "new@example.com"
        )
        assert (await admin.delete(f"/api/v1/admin/invites/{invite_id}")).status_code == 204
        assert len((await admin.get("/api/v1/admin")).json()["pendingInvites"]) == 2
        assert (await admin.delete("/api/v1/admin/invites/not-one")).status_code == 204


async def test_keep_on_demo_reset_needs_a_sane_admin(demo_app):
    async with client(demo_app) as visitor, client(demo_app) as operator:
        await demo_login(visitor)  # every visitor is the demo group's admin
        op_id = await sign_in_as(demo_app, operator, "operator@example.org", create=True)
        c = demo_app.state.container
        group = await c.group_id()
        async for s in c.db.session():
            await SqlMemberRepository(s, group).add(op_id, "admin")
        url = f"/api/v1/admin/members/{op_id}/keep-on-demo-reset"

        ov = (await visitor.get("/api/v1/admin")).json()
        assert ov["demoKeep"] == {"canSet": False, "kept": []}
        r = await visitor.put(url, json={"keep": True})
        assert r.status_code == 403

        async for s in c.db.session():
            user = await s.get(User, op_id)
            assert user is not None
            user.is_sane_admin = True  # python -m app.cli admin grant EMAIL
        assert (await operator.put(url, json={"keep": True})).json()["keepOnDemoReset"]
        ov = (await operator.get("/api/v1/admin")).json()
        assert ov["demoKeep"] == {"canSet": True, "kept": [op_id]}
        assert (await visitor.get("/api/v1/admin")).json()["demoKeep"]["kept"] == [op_id]

        # The demo's own accounts always reset; strangers aren't members.
        demo2 = next(m["id"] for m in ov["members"] if m["email"] == "demo2@example.com")
        r = await operator.put(
            f"/api/v1/admin/members/{demo2}/keep-on-demo-reset", json={"keep": True}
        )
        assert r.status_code == 422
        r = await operator.put(
            "/api/v1/admin/members/nobody/keep-on-demo-reset", json={"keep": True}
        )
        assert r.status_code == 404

        assert not (await operator.put(url, json={"keep": False})).json()["keepOnDemoReset"]
        assert (await operator.get("/api/v1/admin")).json()["demoKeep"]["kept"] == []


class FakeOrs:
    """openrouteservice's directions endpoint, accepting one made-up key."""

    KEY = "test-ors-key"

    def __init__(self) -> None:
        self.seen: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request.headers.get("Authorization"))
        if request.headers.get("Authorization") != self.KEY:
            return httpx.Response(403, json={})
        a, b = json.loads(request.content)["coordinates"]
        feature = {
            "geometry": {"coordinates": [a, b]},
            "properties": {"summary": {"distance": 1609.344, "duration": 60}},
        }
        return httpx.Response(200, json={"features": [feature]})


async def test_admin_connections_and_routes_through_them(configure, database_url):
    """The admin sets the openrouteservice key at /admin; the route check uses it."""
    await configure(DEMO="true", AUTH_MAGIC_LINK_ENABLED="false")
    ors = FakeOrs()
    app = create_app(
        make_settings(database_url, demo=True),
        hazards=FakeHazards(),
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        http=httpx.AsyncClient(transport=httpx.MockTransport(ors)),
    )
    async for s in app.state.container.db.session():
        await seed_demo(s)
    try:
        async with client(app) as admin, client(app) as member:
            await demo_login(admin)
            await sign_in_as(app, member, "demo2@example.com")
            lms = (await admin.get("/api/v1/landmarks")).json()
            hop = {"fromId": lms[0]["id"], "toId": lms[1]["id"]}

            # No key yet: a straight line, and no call to the service.
            assert (await admin.post("/api/v1/route-danger", json=hop)).json()["mode"] == (
                "straight-line"
            )
            assert ors.seen == []
            listed = (await admin.get("/api/v1/admin/connections")).json()["connections"]
            assert [(c["name"], c["configured"]) for c in listed] == [("openrouteservice", False)]

            # Members can't see or set keys.
            assert (await member.get("/api/v1/admin/connections")).status_code == 403
            r = await member.put(
                "/api/v1/admin/connections/openrouteservice", json={"apiKey": FakeOrs.KEY}
            )
            assert r.status_code == 403

            r = await admin.put(
                "/api/v1/admin/connections/openrouteservice", json={"apiKey": " " + FakeOrs.KEY}
            )
            assert r.status_code == 200 and r.json()["configured"] is True
            assert FakeOrs.KEY not in r.text
            assert (
                await admin.put("/api/v1/admin/connections/nope", json={"apiKey": "x"})
            ).status_code == 404
            assert (
                await admin.put("/api/v1/admin/connections/openrouteservice", json={"apiKey": " "})
            ).status_code == 422

            rd = (await admin.post("/api/v1/route-danger", json=hop)).json()
            assert rd["mode"] == "driving" and ors.seen == [FakeOrs.KEY]

            r = await admin.get("/api/v1/admin/connections")
            (ors_row,) = r.json()["connections"]
            assert ors_row["configured"] and ors_row["health"] == "ok"
            assert ors_row["type"] == "custom-api-key" and ors_row["lastUsedAt"]
            assert FakeOrs.KEY not in r.text
    finally:
        await app.state.container.close()


async def test_logout_revokes_session(demo_app):
    async with client(demo_app) as c:
        await demo_login(c)
        token = c.cookies["sane_session"]
        assert (await c.post("/api/v1/auth/logout")).status_code == 204
        c.cookies.set("sane_session", token)  # replaying the old cookie must fail
        assert (await c.get("/api/v1/auth/me")).status_code == 401
        assert (await c.get("/api/v1/landmarks")).status_code == 401


async def test_health(demo_app):
    async with client(demo_app) as c:
        r = await c.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok" and r.json()["version"]
        assert (await c.get("/healthz")).status_code == 404


class Outbox:
    """Sane's magic-link sender, swapped for one that keeps the links."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def send(self, to: str, link: str) -> None:
        self.sent.append((to, link))


@pytest.fixture
def outbox(monkeypatch) -> Outbox:
    box = Outbox()
    monkeypatch.setattr(sane_magic_link, "get_magic_link_provider", lambda _settings: box)
    return box


def _emailed_token(outbox: Outbox, email: str) -> str:
    sent = [link for to, link in outbox.sent if to == email.strip().lower()]
    assert sent, f"no link sent to {email}"
    link = sent[-1]
    assert link.startswith(f"{ORIGIN}/auth/verify?token=")
    return parse_qs(urlsplit(link).query)["token"][0]


async def _magic_sign_in(c: httpx.AsyncClient, outbox: Outbox, email: str) -> httpx.Response:
    r = await c.post("/api/v1/auth/magic-link/request", json={"email": email})
    assert r.status_code == 202
    token = _emailed_token(outbox, email)
    return await c.post("/api/v1/auth/magic-link/verify", json={"token": token})


async def test_magic_link_owner_allowlist_and_invites(live_app, outbox):
    async with client(live_app) as owner, client(live_app) as friend, client(live_app) as new:
        # Demo sign-in doesn't exist outside demo mode.
        assert (await owner.post("/api/v1/auth/demo")).status_code == 404

        r = await _magic_sign_in(owner, outbox, "Owner@Example.com")
        assert r.status_code == 200 and r.json()["email"] == "owner@example.com"
        assert (await owner.get("/api/v1/membership")).json()["role"] == "admin"

        r = await _magic_sign_in(friend, outbox, "friend@example.com")
        assert r.status_code == 200
        assert (await friend.get("/api/v1/membership")).json()["role"] == "member"
        assert (await friend.get("/api/v1/landmarks")).json() == []

        # Not on the allowlist and not invited: Sane won't make the account.
        r = await _magic_sign_in(new, outbox, "new@example.com")
        assert r.status_code == 403 and r.json()["error"] == "signup_not_allowed"

        # An invite to Bugout's group lets them sign up, and in.
        r = await owner.post("/api/v1/admin/invites", json={"email": "new@example.com"})
        assert r.status_code == 201
        r = await _magic_sign_in(new, outbox, "new@example.com")
        assert r.status_code == 200
        assert (await new.get("/api/v1/membership")).json()["role"] == "member"
        ov = (await owner.get("/api/v1/admin")).json()
        assert ov["signupOpen"] is False
        assert ov["pendingInvites"] == []
        assert {m["email"] for m in ov["members"]} == {
            "owner@example.com",
            "friend@example.com",
            "new@example.com",
        }
        assert (
            next(m for m in ov["members"] if m["email"] == "owner@example.com")["role"] == "admin"
        )


@pytest.fixture
async def open_app(configure, database_url):
    """Open sign-up (Bugout's default): emailed links on, printed to the log."""
    await configure(
        DEMO="false",
        AUTH_MAGIC_LINK_ENABLED="true",
        MAGIC_LINK_PROVIDER="console",
        SIGNUP_MODE="open",
    )
    app = build(database_url, owner_email="Owner@Example.com")
    yield app
    await app.state.container.close()


async def test_open_signup_with_a_proved_email(open_app, outbox):
    async with client(open_app) as owner, client(open_app) as new, client(open_app) as unproved:
        r = await _magic_sign_in(owner, outbox, "owner@example.com")
        assert r.status_code == 200
        assert (await owner.get("/api/v1/membership")).json()["role"] == "admin"

        # Anyone whose inbox the emailed link proves makes an account and joins.
        r = await _magic_sign_in(new, outbox, "stranger@example.com")
        assert r.status_code == 200
        ms = (await new.get("/api/v1/membership")).json()
        assert ms["role"] == "member"
        assert (await new.get("/api/v1/landmarks")).json() == []
        assert (await new.get("/api/v1/admin")).status_code == 403

        # Passwords are off: no unproved account can be made at all.
        r = await unproved.post(
            "/api/v1/auth/register", json={"email": "x@example.com", "password": "pw" * 8}
        )
        assert r.status_code in (403, 404)
        # And an unproved account made some other way never joins.
        async for s in open_app.state.container.db.session():
            user = await create_user(s, email="unproved@example.com", email_verified=False)
            _, token = await create_session(s, user=user)
        unproved.cookies.set("sane_session", token)
        r = await unproved.get("/api/v1/membership")
        assert r.status_code == 403 and r.json()["error"] == "not_a_member"

        ov = (await owner.get("/api/v1/admin")).json()
        assert ov["signupOpen"] is True
        assert {m["email"] for m in ov["members"]} == {"owner@example.com", "stranger@example.com"}


async def test_magic_link_is_single_use(live_app, outbox):
    async with client(live_app) as c:
        r = await c.post("/api/v1/auth/magic-link/request", json={"email": "owner@example.com"})
        token = _emailed_token(outbox, "owner@example.com")
        assert (await c.get("/api/v1/auth/me")).status_code == 401  # the link alone signs no one in
        r = await c.post("/api/v1/auth/magic-link/verify", json={"token": token})
        assert r.status_code == 200
        r = await c.post("/api/v1/auth/magic-link/verify", json={"token": token})
        assert r.status_code == 401


async def test_signed_in_but_not_a_member(live_app):
    async with client(live_app) as c:
        await sign_in_as(live_app, c, "outsider@example.com", create=True)
        assert (await c.get("/api/v1/auth/me")).status_code == 200
        r = await c.get("/api/v1/membership")
        assert r.status_code == 403 and r.json()["error"] == "not_a_member"
        assert (await c.get("/api/v1/landmarks")).status_code == 403
        assert (await c.get("/api/v1/admin")).status_code == 403
        # They can still browse the public map, like anyone signed out.
        for method, path, body in PUBLIC_READS:
            assert (await _call(c, method, path, body)).status_code == 200, path


async def test_google_keeps_its_registered_callback_path(configure, database_url):
    await configure(
        DEMO="false", AUTH_GOOGLE_ENABLED="true", AUTH_GOOGLE_CLIENT_ID="test-client-id",
        AUTH_GOOGLE_CLIENT_SECRET="test-client-secret",
    )  # fmt: skip
    app = build(database_url)
    try:
        async with client(app) as c:
            providers = (await c.get("/api/v1/auth/providers")).json()
            assert [p["id"] if isinstance(p, dict) else p for p in providers["oauth"]] == ["google"]
            r = await c.get("/api/v1/auth/oauth/google/authorize", params={"next": "/map"})
            assert r.status_code in (302, 303, 307)
            query = parse_qs(urlsplit(r.headers["location"]).query)
            assert query["redirect_uri"] == [f"{ORIGIN}/api/auth/callback/google"]
            # The old path answers with Sane's callback (no state: back to sign-in).
            r = await c.get("/api/auth/callback/google")
            assert r.status_code in (302, 303, 307)
            assert r.headers["location"].startswith("/login?notice=")
    finally:
        await app.state.container.close()


def test_sane_settings_from_bugout_names():
    env = {
        "AUTH_URL": "https://bugout.example/some/path",
        "AUTH_GOOGLE_ID": "id",
        "AUTH_GOOGLE_SECRET": "secret",
        "RESEND_API_KEY": "key",
        "OWNER_EMAIL": "Owner@Example.com",
        "ALLOWED_EMAILS": "a@example.com, owner@example.com",
        "SIGNUP": "invite",
    }
    out = sane_env.sane_settings(env)
    assert out["AUTH_GOOGLE_ENABLED"] == "true" and out["AUTH_GOOGLE_CLIENT_ID"] == "id"
    assert out["AUTH_MAGIC_LINK_ENABLED"] == "true" and out["AUTH_PASSWORD_ENABLED"] == "false"
    assert out["APP_BASE_URL"] == out["ALLOWED_ORIGINS"] == "https://bugout.example"
    assert out["SIGNUP_MODE"] == "allowlist"
    assert out["SIGNUP_ALLOWED_EMAILS"] == "owner@example.com,a@example.com"
    assert out["APP_ID"] == "bugout"  # owner of the app's Connections (app:bugout)

    demo = sane_env.sane_settings({**env, "DEMO": "1"})
    assert demo["AUTH_GOOGLE_ENABLED"] == demo["AUTH_MAGIC_LINK_ENABLED"] == "false"
    # Google on a demo site only when asked for, and then sign-up is by invite only.
    demo_google = sane_env.sane_settings({**env, "DEMO": "1", "DEMO_GOOGLE_SIGN_IN": "1"})
    assert demo_google["AUTH_GOOGLE_ENABLED"] == "true"
    assert demo_google["AUTH_MAGIC_LINK_ENABLED"] == "false"
    assert demo_google["SIGNUP_MODE"] == "invite_only"
    assert "SIGNUP_ALLOWED_EMAILS" not in demo_google
    assert sane_env.sane_settings({"DEMO_GOOGLE_SIGN_IN": "1", **env})["SIGNUP_MODE"] == "allowlist"
    bare = sane_env.sane_settings({})
    assert bare["SIGNUP_MODE"] == "open" and "SIGNUP_ALLOWED_EMAILS" not in bare
    # Open sign-up is the default; the allowlist only applies with SIGNUP=invite.
    opened = sane_env.sane_settings({k: v for k, v in env.items() if k != "SIGNUP"})
    assert opened["SIGNUP_MODE"] == "open" and "SIGNUP_ALLOWED_EMAILS" not in opened
    assert opened["AUTH_PASSWORD_ENABLED"] == "false"  # every way in proves the email
    assert sane_env.sane_settings({"SIGNUP": " Invite "})["SIGNUP_MODE"] == "invite_only"
    with pytest.raises(ValueError, match="SIGNUP"):
        sane_env.sane_settings({"SIGNUP": "everyone"})
    # No Resend key: the link goes to the log in development, nowhere in production.
    assert bare["AUTH_MAGIC_LINK_ENABLED"] == "true" and bare["MAGIC_LINK_PROVIDER"] == "console"
    prod = sane_env.sane_settings({"ENV": "production"})
    assert prod["AUTH_MAGIC_LINK_ENABLED"] == "false" and prod["MAGIC_LINK_PROVIDER"] == "resend"

    # A Sane name set on its own wins over Bugout's.
    target = {**env, "SIGNUP_MODE": "open"}
    sane_env.apply(target)
    assert target["SIGNUP_MODE"] == "open" and target["AUTH_GOOGLE_CLIENT_ID"] == "id"
