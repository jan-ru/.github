"""This repository's own CI: tests.yml, report.yml and dependabot.yml as files, and the feature check it runs.

The feature check is control-tower's scripts/features.py. Its test runs that script when a control-tower checkout
is at hand (CONTROL_TOWER, the .control-tower the test and features jobs check out, or a sibling ../control-tower);
without one it is skipped locally and fails in CI, so CI never passes it by skipping.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / ".github" / "workflows" / "tests.yml"


def workflow() -> dict:
    return yaml.safe_load(TESTS.read_text())


def runs(job: dict) -> list[str]:
    return [s["run"] for s in job["steps"] if "run" in s]


def test_every_pr_and_push_to_main_runs_the_tests_actionlint_and_the_feature_check():
    wf = workflow()
    # PyYAML reads the key `on` as True
    assert wf[True] == {"pull_request": None, "push": {"branches": ["main"]}}
    jobs = wf["jobs"]
    assert set(jobs) == {"test", "test-python-next", "actionlint", "features"}
    for job in jobs.values():
        assert not any("continue-on-error" in s for s in job["steps"])
        assert "if" not in job

    python = next(s for s in jobs["test"]["steps"] if s.get("uses", "").startswith("actions/setup-python@"))
    assert python["with"]["python-version"] == "3.14"
    assert runs(jobs["test"])[-1] == "python -m pytest -q tests"

    # the same tests on the next Python, ahead of moving the floor; the job's steps match `test` but for the version
    nxt = jobs["test-python-next"]
    nxt_python = next(s for s in nxt["steps"] if s.get("uses", "").startswith("actions/setup-python@"))
    assert nxt_python["with"]["python-version"] == "3.15"
    assert runs(nxt) == runs(jobs["test"])
    nxt_tower = next(s for s in nxt["steps"] if s.get("with", {}).get("repository") == "jan-ru/control-tower")

    (lint,) = jobs["actionlint"]["steps"][1:]
    assert lint["uses"].startswith("docker://rhysd/actionlint@sha256:")

    assert runs(jobs["features"]) == ["python .control-tower/scripts/features.py --root ."]
    tower = next(s for s in jobs["features"]["steps"] if s.get("with", {}).get("repository") == "jan-ru/control-tower")
    assert tower["with"]["path"] == ".control-tower"
    assert len(tower["with"]["ref"]) == 40
    # the test job checks out the same control-tower, so the feature check's own test runs in CI
    tested = next(s for s in jobs["test"]["steps"] if s.get("with", {}).get("repository") == "jan-ru/control-tower")
    assert tested["with"] == tower["with"]
    assert nxt_tower["with"] == tower["with"]


def features_script() -> Path | None:
    candidates = [os.environ.get("CONTROL_TOWER", ""), ROOT / ".control-tower", ROOT.parent / "control-tower"]
    for c in candidates:
        if c and (Path(c) / "scripts" / "features.py").is_file():
            return Path(c) / "scripts" / "features.py"
    return None


REGISTRY = """ignore = []

[[feature]]
id = "demo"
name = "Demo"
spec = "spec.md"
code = ["spec.md", "features.toml", "test_demo.py"]
"""


def check(tmp_path: Path, files: dict[str, str]) -> subprocess.CompletedProcess:
    script = features_script()
    if script is None:
        if os.environ.get("CI"):  # GitHub Actions sets it
            pytest.fail("no control-tower checkout in CI: the test job must check it out to .control-tower")
        pytest.skip("no control-tower checkout: set CONTROL_TOWER")
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    return subprocess.run(
        [sys.executable, str(script), "--root", "."],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONUTF8": "1"},
    )


GOOD = {
    "features.toml": REGISTRY,
    "spec.md": "# Demo\n\n## Behaviour\n\n- It works. `test_demo.py::test_it_works`\n",
    "test_demo.py": "def test_it_works():\n    pass\n",
}


def test_the_feature_check_fails_on_an_unowned_file_or_a_citation_that_does_not_exist(tmp_path):
    (tmp_path / "good").mkdir()
    good = check(tmp_path / "good", GOOD)
    assert good.returncode == 0, good.stdout + good.stderr

    (tmp_path / "orphan").mkdir()
    orphan = check(tmp_path / "orphan", {**GOOD, "orphan.py": ""})
    assert orphan.returncode == 1
    assert "orphan.py" in orphan.stdout

    (tmp_path / "phantom").mkdir()
    gone = GOOD["spec.md"].replace("::test_it_works`", "::test_gone`")
    phantom = check(tmp_path / "phantom", {**GOOD, "spec.md": gone})
    assert phantom.returncode == 1
    assert "test_gone" in phantom.stdout


def test_dependabot_updates_the_actions_and_the_test_requirements_weekly():
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    assert {(u["package-ecosystem"], u["directory"], u["schedule"]["interval"]) for u in config["updates"]} == {
        ("github-actions", "/", "weekly"),
        ("github-actions", "/actions/company-data", "weekly"),
        ("pip", "/tests", "weekly"),
    }
    assert (ROOT / "tests" / "requirements.txt").is_file()


def test_the_daily_report_is_control_tower_s_shared_workflow_which_may_only_read():
    report = yaml.safe_load((ROOT / ".github" / "workflows" / "report.yml").read_text())
    assert set(report[True]) == {"schedule", "workflow_dispatch"}
    assert report["permissions"] == {"actions": "read", "contents": "read", "id-token": "write", "issues": "read"}
    assert list(report["jobs"]) == ["report"]
    assert set(report["jobs"]["report"]) == {"uses"}  # no secret, no input and no right of its own
    called, commit = report["jobs"]["report"]["uses"].split("@")
    assert called == "jan-ru/control-tower/.github/workflows/repository-report.yml"
    assert len(commit) == 40
