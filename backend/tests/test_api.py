"""The HTTP layer over a real (migrated) database, with fake upstream feeds."""

from __future__ import annotations

import re

import httpx
import pytest
from sane_core.plugins import loader as plugin_loader

from app.adapters.sql.demo_seed import seed_demo
from app.adapters.standalone.feeds import LogMailer
from app.api import create_app
from app.config import Settings

from .fakes import FakeAlerts, FakeGeocoder, FakeHazards, FakeRouter

pytestmark = pytest.mark.anyio


def make_settings(url: str, **kw) -> Settings:
    base = dict(
        database_url=url, auth_url="http://testserver", auth_secret="test", feed_cache_seconds=0
    )
    base.update(kw)
    return Settings(_env_file=None, **base)


@pytest.fixture
async def demo_app(database_url):
    settings = make_settings(database_url, demo=True)
    app = create_app(
        settings,
        hazards=FakeHazards(),
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        router=FakeRouter(),
        mailer=LogMailer(),
    )
    c = app.state.container
    group = await c.group_id()
    async for s in c.db.session():
        assert await seed_demo(s, tenant_id=group, persona_id="default")
    async for s in c.db.session():
        assert not await seed_demo(s, tenant_id=group, persona_id="default")  # idempotent
    yield app
    await app.state.container.close()


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver", follow_redirects=False
    )


async def login(c: httpx.AsyncClient, username: str) -> None:
    r = await c.post("/api/v1/auth/demo", data={"username": username, "password": "demo"})
    assert r.status_code == 303 and r.headers["location"] == "/map"
    assert "sane_session" in c.cookies


async def test_health_and_envelope(demo_app):
    async with client(demo_app) as c:
        assert (await c.get("/api/v1/health")).json()["status"] == "ok"
        r = await c.get("/api/v1/landmarks")
        assert r.status_code == 401
        body = r.json()
        assert body["error"] == "not_authenticated" and body["message"] and body["trace_id"]
        assert (await c.get("/api/v1/auth/providers")).json() == {
            "demo": True,
            "google": False,
            "email": False,
        }


async def test_demo_login_and_landmarks(demo_app):
    async with client(demo_app) as admin, client(demo_app) as member:
        await login(admin, "demo")
        await login(member, "user")
        me = (await member.get("/api/v1/auth/me")).json()
        assert me["id"] == "demo-user-1" and me["role"] == "member"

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
        assert new["shared"] is False and new["userId"] == "demo-user-1"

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
        await login(c, "demo")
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


async def test_zones_and_map_layers_come_from_the_api(demo_app):
    async with client(demo_app) as c:
        assert (await c.get("/api/v1/zones")).status_code == 401
        assert (await c.get("/api/v1/map-layers")).status_code == 401
        await login(c, "demo")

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


async def test_demo_fire_runs_through_the_maps_plugin(database_url):
    # No hazard override: the container's own maps adapter serves the made-up fire.
    settings = make_settings(database_url, demo=True)
    app = create_app(
        settings,
        alerts=FakeAlerts(),
        geocoder=FakeGeocoder(),
        router=FakeRouter(),
        mailer=LogMailer(),
    )
    group = await app.state.container.group_id()
    async for s in app.state.container.db.session():
        await seed_demo(s, tenant_id=group, persona_id="default")
    try:
        async with client(app) as c:
            await login(c, "demo")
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
        await login(admin, "admin")
        await login(member, "member")
        assert (await member.get("/api/v1/admin")).status_code == 403
        ov = (await admin.get("/api/v1/admin")).json()
        assert len(ov["members"]) == 6 and len(ov["pendingInvites"]) == 2

        r = await admin.post("/api/v1/admin/invites", json={"email": "New@Example.com"})
        assert r.status_code == 201 and r.json()["email"] == "new@example.com"
        r = await admin.post("/api/v1/admin/invites", json={"email": "new@example.com"})
        assert r.status_code == 200 and r.json() == {"added": False}
        r = await admin.post("/api/v1/admin/invites", json={"email": "nope"})
        assert r.status_code == 422

        invite_id = next(
            i["id"]
            for i in (await admin.get("/api/v1/admin")).json()["pendingInvites"]
            if i["email"] == "new@example.com"
        )
        assert (await admin.delete(f"/api/v1/admin/invites/{invite_id}")).status_code == 204
        assert len((await admin.get("/api/v1/admin")).json()["pendingInvites"]) == 2


async def test_logout_revokes_session(demo_app):
    async with client(demo_app) as c:
        await login(c, "demo")
        token = c.cookies["sane_session"]
        r = await c.post("/api/v1/auth/logout")
        assert r.status_code == 303 and r.headers["location"] == "/login"
        c.cookies.set("sane_session", token)  # replaying the old cookie must fail
        assert (await c.get("/api/v1/auth/me")).status_code == 401


async def test_health(demo_app):
    async with client(demo_app) as c:
        r = await c.get("/api/v1/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok" and r.json()["version"]
        assert (await c.get("/healthz")).status_code == 404


async def test_demo_login_rejects_bad_credentials(demo_app):
    async with client(demo_app) as c:
        r = await c.post("/api/v1/auth/demo", data={"username": "demo", "password": "x"})
        assert r.headers["location"] == "/login?error=CredentialsSignin"
        r = await c.post("/api/v1/auth/demo", data={"username": "root"})
        assert r.headers["location"] == "/login?error=CredentialsSignin"


async def test_magic_link_flow(database_url):
    mailer = LogMailer()
    settings = make_settings(database_url, owner_email="owner@example.com")
    app = create_app(settings, hazards=FakeHazards(), mailer=mailer)
    try:
        async with client(app) as c:
            # Demo login doesn't exist outside demo mode.
            assert (await c.post("/api/v1/auth/demo", data={"username": "demo"})).status_code == 404

            r = await c.post("/api/v1/auth/magic-link", data={"email": "stranger@example.com"})
            assert r.headers["location"] == "/login?verify=1" and mailer.sent == []

            r = await c.post("/api/v1/auth/magic-link", data={"email": "Owner@Example.com"})
            assert r.headers["location"] == "/login?verify=1" and len(mailer.sent) == 1
            token = re.search(r"token=([0-9a-f]{64})", mailer.sent[0]["html"]).group(1)

            # The emailed link opens a confirm page and doesn't use the token.
            assert f"/login/verify?token={token}" in mailer.sent[0]["html"]
            r = await c.get("/api/v1/auth/magic-link/consume", params={"token": token})
            assert r.status_code == 303 and r.headers["location"] == f"/login/verify?token={token}"
            assert (await c.get("/api/v1/auth/me")).status_code == 401

            r = await c.post("/api/v1/auth/magic-link/consume", data={"token": token})
            assert r.status_code == 303 and r.headers["location"] == "/map"
            me = (await c.get("/api/v1/auth/me")).json()
            assert me["email"] == "owner@example.com" and me["role"] == "admin"

            r = await c.post("/api/v1/auth/magic-link/consume", data={"token": token})
            assert r.headers["location"] == "/login?error=Verification"  # single use
    finally:
        await app.state.container.close()


async def test_magic_link_limits(database_url):
    mailer = LogMailer()
    settings = make_settings(
        database_url,
        owner_email="owner@example.com",
        magic_link_max_per_email=2,
        magic_link_max_per_ip=4,
    )
    app = create_app(settings, hazards=FakeHazards(), mailer=mailer)
    try:
        async with client(app) as c:
            for _ in range(3):
                r = await c.post("/api/v1/auth/magic-link", data={"email": "owner@example.com"})
                assert r.headers["location"] == "/login?verify=1"
            # Past the per-address limit nothing is sent, but the answer is the same.
            assert len(mailer.sent) == 2
            r = await c.post("/api/v1/auth/magic-link", data={"email": "other@example.com"})
            assert r.headers["location"] == "/login?verify=1"
            # The fifth request from one client in the window is refused.
            r = await c.post("/api/v1/auth/magic-link", data={"email": "other@example.com"})
            assert r.headers["location"] == "/login?error=RateLimited"
    finally:
        await app.state.container.close()


async def test_google_login_not_configured(demo_app):
    async with client(demo_app) as c:
        assert (await c.get("/api/v1/auth/google/login")).status_code == 404
        r = await c.get("/api/auth/callback/google")
        assert r.headers["location"] == "/login?error=Configuration"


def test_https_needs_a_real_secret():
    with pytest.raises(ValueError, match="AUTH_SECRET"):
        Settings(_env_file=None, auth_url="https://bugout.example")
    assert Settings(
        _env_file=None, auth_url="https://bugout.example", auth_secret="x"
    ).cookie_secure
