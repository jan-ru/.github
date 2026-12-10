"""actions/scorecard/shape.jq: Scorecard's raw JSON as ADR-0005's object (jan-ru/control-tower).

Run with the jq on PATH, as the action runs it: `jq -c -f shape.jq`.
"""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHAPE = ROOT / "actions" / "scorecard" / "shape.jq"


def shape(raw: dict) -> dict | None:
    out = subprocess.run(
        ["jq", "-c", "-f", str(SHAPE)], input=json.dumps(raw), capture_output=True, text=True, check=True
    ).stdout
    return json.loads(out) if out.strip() else None


def raw(score=6.8, version="v5.7.0", checks=(("Binary-Artifacts", 10), ("SAST", 0))) -> dict:
    return {
        "date": "2026-12-07T10:00:00Z",
        "repo": {"name": "github.com/jan-ru/demo", "commit": "a" * 40},
        "scorecard": {"version": version, "commit": "b" * 40},
        "score": score,
        "checks": [{"name": n, "score": s, "reason": "r", "details": None} for n, s in checks],
    }


def test_every_check_decided():
    assert shape(raw()) == {"version": "v5.7.0", "score": 6.8, "checks": {"Binary-Artifacts": 10, "SAST": 0}}


def test_an_undecided_check_is_left_out():
    result = shape(raw(checks=(("Binary-Artifacts", 10), ("Fuzzing", -1))))
    assert result == {"version": "v5.7.0", "score": 6.8, "checks": {"Binary-Artifacts": 10}}


def test_no_check_decided_leaves_checks_out():
    assert shape(raw(checks=(("Fuzzing", -1),))) == {"version": "v5.7.0", "score": 6.8}


def test_a_fractional_check_score_is_left_out():
    assert shape(raw(checks=(("SAST", 7.5), ("CI-Tests", 10))))["checks"] == {"CI-Tests": 10}


def test_an_overall_minus_one_gives_nothing():
    assert shape(raw(score=-1)) is None


def test_a_missing_version_gives_nothing():
    assert shape(raw(version="")) is None
    bare = raw()
    del bare["scorecard"]
    assert shape(bare) is None


def test_an_overall_score_above_ten_gives_nothing():
    assert shape(raw(score=10.1)) is None
