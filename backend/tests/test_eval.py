"""The labeled geospatial eval (eval/cases.json) must score 100%."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from run import run  # noqa: E402


def test_geospatial_eval_scores_every_case():
    failed = [f"{r.id} {r.what}: expected {r.expected!r}, got {r.got!r}" for r in run() if not r.ok]
    assert not failed, "\n".join(failed)
