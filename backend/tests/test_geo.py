from app.domain.geo import (
    annotate_evac,
    haversine_miles,
    normalize_level,
    path_danger,
    status_for_point,
    worst_status,
)
from app.domain.models import ZoneHit

from .fakes import EVAC, PERIMETERS, square


def test_normalize_level_matches_srec_codes():
    assert [normalize_level(v) for v in ("01", "02", "03", "1", 3)] == [1, 2, 3, 1, 3]
    assert normalize_level("Level 2 - Set") == 2
    assert normalize_level("GO NOW") == 3
    for inactive in ("100", "800", "04", "999", None, ""):
        assert normalize_level(inactive) is None


def test_annotate_picks_first_present_field():
    fc = annotate_evac({"features": [{"properties": {"EvacStatus": "02", "NAME": "Zone A"}}]})
    props = fc["features"][0]["properties"]
    assert props["__level"] == 2 and props["__name"] == "Zone A"
    fc = annotate_evac({"features": [{"properties": {}}]})
    assert fc["features"][0]["properties"]["__name"] == "Evacuation area"


def test_status_for_point():
    assert status_for_point(-117.40, 47.66, EVAC) == ZoneHit("l3", "Test Ridge Fire")
    assert status_for_point(-117.20, 47.70, EVAC) == ZoneHit("l1", "North Valley")
    assert status_for_point(-116.00, 47.00, EVAC) == ZoneHit("none", None)
    # Inside an inactive (all-clear) zone: in a zone, but no active level.
    assert status_for_point(-117.00, 47.90, EVAC).status == "none"


def test_point_on_boundary_counts_as_inside():
    edge = -117.40 + 0.02
    assert status_for_point(edge, 47.66, EVAC).status == "l3"


def test_most_severe_overlapping_zone_wins():
    fc = annotate_evac(
        {
            "features": [
                {"geometry": square(0, 0, 1), "properties": {"EvacLevel": "01", "NAME": "Wide"}},
                {"geometry": square(0, 0, 0.5), "properties": {"EvacLevel": "02", "NAME": "Inner"}},
            ]
        }
    )
    assert status_for_point(0, 0, fc).status == "l2"


def test_bad_geometry_is_skipped():
    fc = {
        "features": [
            {"geometry": {"type": "Polygon", "coordinates": "nope"}, "properties": {"__level": 3}}
        ]
    }
    assert status_for_point(0, 0, fc).status == "none"


def test_worst_status():
    hits = [ZoneHit("l1", "A"), ZoneHit("l3", "B"), ZoneHit("none", None)]
    assert worst_status(hits) == ZoneHit("l3", "B")
    assert worst_status([]) == ZoneHit("none", None)


def test_path_danger_fire_and_zones():
    through_fire = [(-117.35, 47.68), (-117.25, 47.68)]
    d = path_danger(through_fire, PERIMETERS, EVAC)
    assert d.crosses_fire and d.worst == "l3"

    through_l3 = [(-117.45, 47.66), (-117.35, 47.66)]
    d = path_danger(through_l3, {"features": []}, EVAC)
    assert not d.crosses_fire and d.active_evac_zones == ["Test Ridge Fire"] and d.worst == "l3"

    # Level 1 zones don't count against a route.
    through_l1 = [(-117.25, 47.70), (-117.15, 47.70)]
    assert path_danger(through_l1, {"features": []}, EVAC).worst == "none"

    assert path_danger([(0, 0)], PERIMETERS, EVAC).worst == "none"


def test_haversine():
    # Spokane to Coeur d'Alene is about 30 miles.
    assert 28 < haversine_miles((-117.43, 47.66), (-116.78, 47.68)) < 33
