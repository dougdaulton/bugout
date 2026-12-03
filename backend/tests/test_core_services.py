import pytest

from app.domain.access import AccessPolicy, AccessService, InviteService, NotAMember
from app.domain.errors import AdminRequired, Forbidden, NotFound, UpstreamError, ValidationFailed
from app.domain.hazards import (
    AlertService,
    FeedRouteCheck,
    GeocodeService,
    MapDataService,
    RouteDangerService,
)
from app.domain.landmarks import LandmarkService, validate_draft, validate_patch
from app.domain.models import Account, Principal, RouteResult, Scope

from .fakes import (
    FakeAlerts,
    FakeGeocoder,
    FakeHazards,
    FakeRouter,
    MemoryInvites,
    MemoryLandmarks,
    MemoryMembers,
)

pytestmark = pytest.mark.anyio

ADMIN = Principal("admin-1", "admin@example.com", "Admin", "admin")
ALICE = Principal("alice", "alice@example.com", "Alice", "member")
BOB = Principal("bob", "bob@example.com", "Bob", "member")


def scope(p: Principal, tenant: str = "local") -> Scope:
    return Scope(p.id, tenant, "default")


HOME = {"name": "Home", "kind": "home", "lat": 47.66, "lng": -117.40}


# ---- validation (same rules as the old zod schema) ----------------------------


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        {**HOME, "name": ""},
        {**HOME, "name": "x" * 121},
        {**HOME, "kind": "castle"},
        {**HOME, "lat": 91},
        {**HOME, "lng": "-117"},
        {**HOME, "lat": True},
        {**HOME, "notes": "x" * 2001},
        {**HOME, "shared": "yes"},
    ],
)
async def test_validate_draft_rejects(bad):
    with pytest.raises(ValidationFailed):
        validate_draft(bad)


async def test_validate_draft_accepts_ints_and_null_notes():
    d = validate_draft({**HOME, "lat": 47, "notes": None})
    assert d.lat == 47.0 and d.notes is None and d.shared is False


async def test_validate_patch():
    assert validate_patch({"name": "New", "junk": 1}) == {"name": "New"}
    assert validate_patch({"notes": None}) == {"notes": None}
    with pytest.raises(ValidationFailed):
        validate_patch({"name": None})


# ---- landmarks ----------------------------------------------------------------


async def test_visibility_and_permissions():
    svc = LandmarkService(MemoryLandmarks(), FakeHazards())
    mine = await svc.create(scope(ALICE), ALICE, HOME)
    forced_private = await svc.create(scope(ALICE), ALICE, {**HOME, "shared": True})
    assert forced_private.shared is False  # members can't share
    shared = await svc.create(scope(ADMIN), ADMIN, {**HOME, "name": "EOC", "shared": True})

    names = {lm.name for lm in await svc.list(scope(BOB))}
    assert names == {"EOC"}  # Bob sees shared, not Alice's

    with pytest.raises(NotFound):  # invisible is absent, not forbidden
        await svc.update(scope(BOB), BOB, mine.id, {"name": "Mine now"})
    with pytest.raises(Forbidden):  # visible but not his
        await svc.delete(scope(BOB), BOB, shared.id)

    updated = await svc.update(scope(ALICE), ALICE, mine.id, {"name": "Casa", "shared": True})
    assert updated.name == "Casa" and updated.shared is False
    await svc.delete(scope(ADMIN), ADMIN, shared.id)
    assert await svc.list(scope(BOB)) == []


async def test_tenant_scope_isolates():
    repo = MemoryLandmarks()
    svc = LandmarkService(repo, FakeHazards())
    lm = await svc.create(scope(ADMIN), ADMIN, {**HOME, "shared": True})
    assert await svc.list(scope(ALICE, "other")) == []
    with pytest.raises(NotFound):
        await svc.update(scope(ADMIN, "other"), ADMIN, lm.id, {"name": "x"})


async def test_statuses_and_home_banner():
    svc = LandmarkService(MemoryLandmarks(), FakeHazards())
    h = await svc.create(scope(ALICE), ALICE, HOME)
    r = await svc.create(
        scope(ALICE), ALICE, {"name": "Rally", "kind": "rally", "lat": 47.70, "lng": -117.20}
    )
    hits, home = await svc.statuses(scope(ALICE))
    assert hits[h.id].status == "l3" and hits[r.id].status == "l1"
    assert home == {"has": True, "status": "l3", "zone": "Test Ridge Fire", "loaded": True}

    # An outage is not an all-clear: every place reads "unknown", never "none".
    down = LandmarkService(svc.repo, FakeHazards(fail={"evac"}))
    hits, home = await down.statuses(scope(ALICE))
    assert {hit.status for hit in hits.values()} == {"unknown"}
    assert home == {"has": True, "status": "unknown", "zone": None, "loaded": False}

    _, home = await svc.statuses(scope(BOB))
    assert home == {"has": False}


# ---- hazards ------------------------------------------------------------------


async def test_map_data_reports_failed_layers():
    snap = await MapDataService(FakeHazards(fail={"perims"})).snapshot()
    assert snap.errors == ["firePerimeters: perims down"]
    assert snap.fire_perimeters["features"] == [] and snap.evac_zones["features"]


async def test_route_danger_driving_and_fallback():
    repo = MemoryLandmarks()
    lms = LandmarkService(repo, FakeHazards())
    a = await lms.create(scope(ALICE), ALICE, {**HOME, "lng": -117.35, "lat": 47.68})
    b = await lms.create(scope(ALICE), ALICE, {**HOME, "lng": -117.25, "lat": 47.68})

    road = RouteResult([(-117.35, 47.60), (-117.25, 47.60)], 5.0, 9.0, "driving")
    check = FeedRouteCheck(FakeHazards())
    route, danger = await RouteDangerService(lms, FakeRouter(road), check).check(
        scope(ALICE), ALICE, a.id, b.id
    )
    assert route.mode == "driving" and danger.worst == "none"

    for router in (FakeRouter(None), FakeRouter(fail=True)):
        route, danger = await RouteDangerService(lms, router, FeedRouteCheck(FakeHazards())).check(
            scope(ALICE), ALICE, a.id, b.id
        )
        assert route.mode == "straight-line" and route.duration_min is None
        assert danger.crosses_fire and danger.worst == "l3"

    with pytest.raises(NotFound):
        await RouteDangerService(lms, FakeRouter(), FeedRouteCheck(FakeHazards())).check(
            scope(BOB), BOB, a.id, b.id
        )


async def test_route_danger_with_a_layer_down_is_never_clear():
    lms = LandmarkService(MemoryLandmarks(), FakeHazards())
    a = await lms.create(scope(ALICE), ALICE, {**HOME, "lng": -117.35, "lat": 47.68})
    b = await lms.create(scope(ALICE), ALICE, {**HOME, "lng": -117.25, "lat": 47.68})
    road = RouteResult([(-117.35, 47.60), (-117.25, 47.60)], 5.0, 9.0, "driving")

    # The road misses every hazard, but with zones unreadable we can't call it clear.
    evac_down = FeedRouteCheck(FakeHazards(fail={"evac"}))
    _, danger = await RouteDangerService(lms, FakeRouter(road), evac_down).check(
        scope(ALICE), ALICE, a.id, b.id
    )
    assert danger.worst == "unknown" and danger.missing_layers == ("evacZones",)

    # A danger found in the layers we could read still stands.
    _, danger = await RouteDangerService(lms, FakeRouter(None), evac_down).check(
        scope(ALICE), ALICE, a.id, b.id
    )
    assert danger.crosses_fire and danger.worst == "l3"
    assert danger.missing_layers == ("evacZones",)


async def test_alerts_sorted_and_best_effort():
    geojson, alerts, err = await AlertService(FakeAlerts()).for_point(47.6, -117.4)
    assert [a.event for a in alerts] == ["Red Flag Warning", "Heat Advisory"]
    assert alerts[0].has_geometry and not alerts[1].has_geometry and err is None
    geojson, alerts, err = await AlertService(FakeAlerts(fail=True)).for_point(47.6, -117.4)
    assert alerts == [] and geojson["features"] == [] and "503" in err


async def test_geocode():
    assert await GeocodeService(FakeGeocoder()).search("  ab ") == []
    assert (await GeocodeService(FakeGeocoder()).search("Main St"))[0].lat == 47.66
    with pytest.raises(UpstreamError):
        await GeocodeService(FakeGeocoder(fail=True)).search("Main St")


# ---- access -------------------------------------------------------------------


def account(members: MemoryMembers, uid: str, email: str, verified: bool = True) -> Account:
    members.know(uid, email.strip().lower(), uid.title())
    return Account(id=uid, email=email, name=uid.title(), email_verified=verified)


async def test_join_gate():
    members, invites = MemoryMembers(), MemoryInvites()
    policy = AccessPolicy(
        owner_email="Owner@Example.com",
        allowed_emails=frozenset({"friend@example.com"}),
        allowed_domains=frozenset({"crew.example.org"}),
    )
    access = AccessService(members, invites, policy)

    owner = await access.join(account(members, "owner", " owner@example.com "))
    assert owner.role == "admin"
    assert (await access.join(account(members, "friend", "friend@example.com"))).role == "member"
    assert (await access.join(account(members, "crew", "a@crew.example.org"))).role == "member"
    with pytest.raises(NotAMember):
        await access.join(account(members, "stranger", "stranger@example.com"))
    # An email no provider proved joins nobody, even the owner's.
    with pytest.raises(NotAMember):
        await access.join(account(members, "fake", "owner@example.com", verified=False))

    await invites.add(email="new@example.com", invited_by=owner.id)
    new = await access.join(account(members, "new", "new@example.com"))
    assert new.role == "member" and not await invites.exists("new@example.com")
    assert (await members.membership("new")).status == "approved"
    # A member gets back in after the invite is used, verified or not.
    assert (await access.join(account(members, "new", "new@example.com", False))).id == "new"


async def test_removed_member_needs_a_new_invite():
    members, invites = MemoryMembers(), MemoryInvites()
    policy = AccessPolicy(owner_email="owner@example.com", allowed_emails=frozenset({"f@x.io"}))
    access = AccessService(members, invites, policy)
    await access.join(account(members, "f", "f@x.io"))
    await access.join(account(members, "owner", "owner@example.com"))
    members.remove("f")
    members.remove("owner")
    with pytest.raises(NotAMember):  # the allowlist admits newcomers, not the removed
        await access.join(account(members, "f", "f@x.io"))
    assert (await access.join(account(members, "owner", "owner@example.com"))).is_admin
    await invites.add(email="f@x.io", invited_by="owner")
    assert (await access.join(account(members, "f", "f@x.io"))).role == "member"


async def test_open_signup_admits_any_proved_email():
    members, invites = MemoryMembers(), MemoryInvites()
    policy = AccessPolicy(owner_email="owner@example.com", open_signup=True)
    access = AccessService(members, invites, policy)
    assert (await access.join(account(members, "owner", "owner@example.com"))).is_admin
    assert (await access.join(account(members, "anna", "anna@example.com"))).role == "member"
    # Open sign-up still wants a proved email.
    with pytest.raises(NotAMember):
        await access.join(account(members, "fake", "fake@example.com", verified=False))
    # Someone removed needs a new invite, open sign-up or not; the owner comes back.
    members.remove("anna")
    members.remove("owner")
    with pytest.raises(NotAMember):
        await access.join(account(members, "anna", "anna@example.com"))
    assert (await access.join(account(members, "owner", "owner@example.com"))).is_admin
    await invites.add(email="anna@example.com", invited_by="owner")
    assert (await access.join(account(members, "anna", "anna@example.com"))).role == "member"


async def test_invite_admin_only_and_dedupe():
    members, invites = MemoryMembers(), MemoryInvites()
    svc = InviteService(members, invites)
    with pytest.raises(AdminRequired):
        await svc.add(ALICE, "x@example.com")
    with pytest.raises(ValidationFailed):
        await svc.add(ADMIN, "not-an-email")
    first = await svc.add(ADMIN, "X@Example.com")
    assert first and first.email == "x@example.com"
    assert await svc.add(ADMIN, "x@example.com") is None
    members.know("m1", "member@example.com")
    await members.add("m1", "member")
    assert await svc.add(ADMIN, "member@example.com") is None  # already a member
    pending, _ = await svc.overview(ADMIN)
    assert [i.email for i in pending] == ["x@example.com"]
    await svc.remove(ADMIN, first.id)
    assert (await svc.overview(ADMIN))[0] == []
