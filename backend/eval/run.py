"""Scores Bugout's geospatial domain logic against the labeled cases in cases.json.

    uv run python eval/run.py            # print the score table
    uv run python eval/run.py --readme   # also write it into ../../../README.md

tests/test_eval.py runs the same cases and fails below 100%.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.domain.geo import annotate_evac, normalize_level, path_danger, status_for_point

HERE = Path(__file__).resolve().parent
README = HERE.parents[2] / "README.md"
START, END = "<!-- eval:start -->", "<!-- eval:end -->"


@dataclass
class Result:
    group: str
    id: str
    what: str
    expected: Any
    got: Any

    @property
    def ok(self) -> bool:
        return self.expected == self.got


def _layers(cases: dict) -> tuple[dict, dict]:
    evac = []
    for z in cases["layers"]["evac"]:
        geometry = (
            {"type": "MultiPolygon", "coordinates": z["multi"]}
            if "multi" in z
            else {"type": "Polygon", "coordinates": z["poly"]}
        )
        evac.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {"EvacLevel": z["level"], "IncidentName": z["name"]},
            }
        )
    fire = [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": p}, "properties": {}}
        for p in cases["layers"]["fire"]
    ]
    return (
        annotate_evac({"type": "FeatureCollection", "features": evac}),
        {"type": "FeatureCollection", "features": fire},
    )


def run(cases: dict | None = None) -> list[Result]:
    cases = cases or json.loads((HERE / "cases.json").read_text())
    evac, fire = _layers(cases)
    out: list[Result] = []
    for c in cases["points"]:
        got = status_for_point(*c["at"], evac).status
        out.append(Result("Zone for a place", c["id"], c["what"], c["expect"], got))
    for c in cases["levels"]:
        got = normalize_level(c["raw"])
        out.append(Result("Reading a zone's level", c["id"], repr(c["raw"]), c["expect"], got))
    for c in cases["routes"]:
        d = path_danger([tuple(p) for p in c["path"]], fire, evac)
        got = {"fire": d.crosses_fire, "worst": d.worst}
        out.append(Result("Is the way out safe?", c["id"], c["what"], c["expect"], got))
    return out


def table(results: list[Result]) -> str:
    groups: dict[str, list[Result]] = {}
    for r in results:
        groups.setdefault(r.group, []).append(r)
    lines = ["| Check | Cases | Passed |", "|---|---:|---:|"]
    for name, rs in groups.items():
        lines.append(f"| {name} | {len(rs)} | {sum(r.ok for r in rs)} |")
    passed = sum(r.ok for r in results)
    lines.append(f"| **All** | **{len(results)}** | **{passed}** |")
    return "\n".join(lines)


def main() -> int:
    results = run()
    for r in results:
        if not r.ok:
            print(f"FAIL {r.id} {r.what}: expected {r.expected!r}, got {r.got!r}")
    print(table(results))
    if "--readme" in sys.argv:
        text = README.read_text()
        head, _, rest = text.partition(START)
        _, _, tail = rest.partition(END)
        README.write_text(f"{head}{START}\n{table(results)}\n{END}{tail}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
