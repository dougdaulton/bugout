"""Landmarks: validation, permissions, and the use cases behind the map screen."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from .errors import Forbidden, NotFound, ValidationFailed
from .geo import status_for_point, worst_status
from .models import LANDMARK_KINDS, Landmark, LandmarkDraft, Principal, Scope, ZoneHit
from .ports import HazardFeed, LandmarkRepository

NAME_MAX = 120
NOTES_MAX = 2000


def _is_number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _check_field(key: str, value: Any) -> None:
    """Raise ValidationFailed if ``value`` is not acceptable for ``key``."""
    ok = True
    if key == "name":
        ok = isinstance(value, str) and 1 <= len(value) <= NAME_MAX
    elif key == "kind":
        ok = value in LANDMARK_KINDS
    elif key == "lat":
        ok = _is_number(value) and -90 <= value <= 90
    elif key == "lng":
        ok = _is_number(value) and -180 <= value <= 180
    elif key == "notes":
        ok = value is None or (isinstance(value, str) and len(value) <= NOTES_MAX)
    elif key == "shared":
        ok = isinstance(value, bool)
    if not ok:
        raise ValidationFailed(
            f"Invalid landmark: bad '{key}'",
            key="bugout.error.landmark_field_invalid",
            params={"field": key},
        )


def validate_draft(data: Mapping[str, Any] | None) -> LandmarkDraft:
    """Validate a new landmark (same rules the old zod schema enforced)."""
    if not isinstance(data, Mapping):
        raise ValidationFailed("Invalid landmark", key="bugout.error.landmark_invalid")
    for key in ("name", "kind", "lat", "lng"):
        if key not in data:
            raise ValidationFailed(
                f"Invalid landmark: '{key}' is required",
                key="bugout.error.landmark_field_required",
                params={"field": key},
            )
        _check_field(key, data[key])
    for key in ("notes", "shared"):
        if key in data and data[key] is not None:
            _check_field(key, data[key])
    return LandmarkDraft(
        name=data["name"],
        kind=data["kind"],
        lat=float(data["lat"]),
        lng=float(data["lng"]),
        notes=data.get("notes"),
        shared=data.get("shared") is True,
    )


def validate_patch(data: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate a partial update. Unknown keys are ignored, as zod did."""
    if not isinstance(data, Mapping):
        raise ValidationFailed("Invalid update", key="bugout.error.update_invalid")
    patch: dict[str, Any] = {}
    for key in ("name", "kind", "lat", "lng", "notes", "shared"):
        if key not in data:
            continue
        value = data[key]
        _check_field(key, value)
        patch[key] = float(value) if key in ("lat", "lng") else value
    return patch


def can_manage(landmark: Landmark, principal: Principal) -> bool:
    """Owners manage their own; admins can also manage shared landmarks."""
    return landmark.user_id == principal.id or (landmark.shared and principal.is_admin)


def is_visible(landmark: Landmark, principal: Principal) -> bool:
    return landmark.user_id == principal.id or landmark.shared


class LandmarkService:
    def __init__(self, repo: LandmarkRepository, hazards: HazardFeed) -> None:
        self.repo = repo
        self.hazards = hazards

    async def list(self, scope: Scope) -> list[Landmark]:
        return await self.repo.list_visible(scope)

    async def _get_visible(self, scope: Scope, principal: Principal, landmark_id: str) -> Landmark:
        landmark = await self.repo.get(scope, landmark_id)
        if landmark is None or not is_visible(landmark, principal):
            raise NotFound("Landmark not found", key="bugout.error.landmark_not_found")
        return landmark

    async def create(self, scope: Scope, principal: Principal, data: Any) -> Landmark:
        draft = validate_draft(data)
        # Only admins can create shared (everyone-sees) landmarks.
        if draft.shared and not principal.is_admin:
            draft = replace(draft, shared=False)
        return await self.repo.add(scope, draft)

    async def update(
        self, scope: Scope, principal: Principal, landmark_id: str, data: Any
    ) -> Landmark:
        patch = validate_patch(data)
        existing = await self._get_visible(scope, principal, landmark_id)
        if not can_manage(existing, principal):
            raise Forbidden(
                "Only the owner (or an admin, for shared landmarks) can edit this",
                key="bugout.error.landmark_edit_forbidden",
            )
        if "shared" in patch and not principal.is_admin:
            del patch["shared"]  # only admins may flip the shared flag
        return await self.repo.update(scope, landmark_id, patch)

    async def delete(self, scope: Scope, principal: Principal, landmark_id: str) -> None:
        existing = await self._get_visible(scope, principal, landmark_id)
        if not can_manage(existing, principal):
            raise Forbidden(
                "Only the owner (or an admin, for shared landmarks) can delete this",
                key="bugout.error.landmark_delete_forbidden",
            )
        await self.repo.delete(scope, landmark_id)

    async def get_pair(
        self, scope: Scope, principal: Principal, first_id: str, second_id: str
    ) -> tuple[Landmark, Landmark]:
        a = await self._get_visible(scope, principal, first_id)
        b = await self._get_visible(scope, principal, second_id)
        return a, b

    async def statuses(self, scope: Scope) -> tuple[dict[str, ZoneHit], dict[str, Any]]:
        """Evac status for each visible landmark plus the home summary banner.

        If the evacuation feed can't be read, every landmark is "unknown", never
        "none": an outage must not read as an all-clear.
        """
        landmarks = await self.repo.list_visible(scope)
        try:
            evac = await self.hazards.evac_zones()
        except Exception:  # noqa: BLE001 - a feed outage shows as "unknown"
            evac = None
        if evac is None:
            hits = {lm.id: ZoneHit(status="unknown", zone_name=None) for lm in landmarks}
        else:
            hits = {lm.id: status_for_point(lm.lng, lm.lat, evac) for lm in landmarks}
        homes = [hits[lm.id] for lm in landmarks if lm.kind == "home"]
        if not homes:
            home: dict[str, Any] = {"has": False}
        else:
            worst = worst_status(homes)
            home = {
                "has": True,
                "status": worst.status,
                "zone": worst.zone_name,
                "loaded": evac is not None,
            }
        return hits, home
