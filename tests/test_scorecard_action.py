"""actions/scorecard: the run step, as written in action.yml, against a stand-in Scorecard binary.

The install step is not run (tests/test_install_steps.py covers it): the stand-in sits where the install step puts
the real one, $RUNNER_TEMP/scorecard-bin/scorecard, and prints a raw result the test chooses. shape.jq runs with the
jq on PATH.
"""

import json
import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "actions" / "scorecard" / "action.yml"


def run_script() -> str:
    steps = yaml.safe_load(ACTION.read_text())["runs"]["steps"]
    return next(s["run"] for s in steps if s.get("id") == "shape")


def raw(score: float) -> dict:
    return {
        "scorecard": {"version": "v5.7.0", "commit": "b" * 40},
        "score": score,
        "checks": [{"name": "SAST", "score": 4}],
    }


class Run:
    def __init__(self, tmp_path: Path, result: dict):
        self.temp = tmp_path / "runner_temp"
        (self.temp / "scorecard-bin").mkdir(parents=True)
        (tmp_path / "raw.json").write_text(json.dumps(result))
        fake = self.temp / "scorecard-bin" / "scorecard"
        fake.write_text('#!/usr/bin/env bash\ncat "$FAKE_SCORECARD_RAW"\n')
        fake.chmod(0o755)
        self.out = tmp_path / "github_output"
        self.out.write_text("")
        self.summary = tmp_path / "step_summary"
        self.summary.write_text("")
        env = {
            **os.environ,
            "RUNNER_TEMP": str(self.temp),
            "GITHUB_OUTPUT": str(self.out),
            "GITHUB_STEP_SUMMARY": str(self.summary),
            "GITHUB_AUTH_TOKEN": "t",
            "REPOSITORY": "jan-ru/demo",
            "SHAPE": str(ROOT / "actions" / "scorecard" / "shape.jq"),
            "FAKE_SCORECARD_RAW": str(tmp_path / "raw.json"),
        }
        self.proc = subprocess.run(["bash", "-c", run_script()], env=env, capture_output=True, text=True)

    @property
    def outputs(self) -> dict[str, str]:
        return dict(line.split("=", 1) for line in self.out.read_text().splitlines() if line)


def test_a_shaped_result_sets_result_and_file(tmp_path):
    r = Run(tmp_path, raw(6.8))
    assert r.proc.returncode == 0, r.proc.stderr
    expected = {"version": "v5.7.0", "score": 6.8, "checks": {"SAST": 4}}
    assert set(r.outputs) == {"result", "file"}
    assert json.loads(r.outputs["result"]) == expected
    assert json.loads(Path(r.outputs["file"]).read_text()) == expected
    assert r.summary.read_text() == ""


def test_no_shaped_result_sets_only_a_summary_line(tmp_path):
    r = Run(tmp_path, raw(-1))
    assert r.proc.returncode == 0, r.proc.stderr
    assert r.outputs == {}
    assert r.summary.read_text().strip() == "No Scorecard result: Scorecard decided no check"
