"""This repository's own metrics.json: scripts/metrics.py run as a program, and metrics.yml as a file."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
SHA = "0123456789abcdef0123456789abcdef01234567"
MAIN = {
    "GITHUB_REPOSITORY": "jan-ru/.github",
    "GITHUB_SHA": SHA,
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_HEAD_REF": "",
    "GITHUB_SERVER_URL": "https://github.com",
    "GITHUB_RUN_ID": "42",
}
JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests"><testsuite name="pytest" errors="1" failures="2" skipped="3" tests="10" />
</testsuites>
"""


def run(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "metrics.py"), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **MAIN, **(env or {})},
    )


def metrics(*args: str, env: dict[str, str] | None = None) -> dict:
    result = run(*args, env=env)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_the_file_names_the_repository_the_commit_the_ref_and_the_run():
    doc = metrics()
    assert doc.pop("measured_at").endswith("Z")
    assert doc == {
        "schema_version": 1,
        "repo": "jan-ru/.github",
        "commit": SHA,
        "ref": "refs/heads/main",
        "source": {"run_url": "https://github.com/jan-ru/.github/actions/runs/42"},
    }


def test_a_pull_request_is_measured_under_its_head_branch():
    doc = metrics(env={"GITHUB_REF": "refs/pull/7/merge", "GITHUB_HEAD_REF": "feat/x"})
    assert doc["ref"] == "refs/heads/feat/x"


def test_the_tests_are_counted_from_the_junit_report_and_an_error_is_a_failure(tmp_path):
    report = tmp_path / "junit.xml"
    report.write_text(JUNIT)
    assert metrics("--junit", str(report))["quality"] == {"tests": {"passed": 4, "failed": 3, "skipped": 3}}


def test_a_missing_junit_report_leaves_the_tests_out(tmp_path):
    assert "quality" not in metrics("--junit", str(tmp_path / "none.xml"))


def test_no_secrets_is_0_and_a_failed_scan_is_left_out():
    assert metrics("--secrets-found", "0")["security"] == {"secrets_found": 0}
    assert metrics("--secrets-found", "2")["security"] == {"secrets_found": 2}
    assert "security" not in metrics("--secrets-found", "")
    assert run("--secrets-found", "many").returncode == 2


def test_a_gate_passed_only_when_its_step_succeeded():
    doc = metrics("--gate", "tests=success", "--gate", "actionlint=failure", "--gate", "features=")
    assert doc["gates"] == [
        {"name": "tests", "passed": True},
        {"name": "actionlint", "passed": False},
        {"name": "features", "passed": False},
    ]
    assert run("--gate", "tests").returncode == 2


@pytest.fixture
def workflow() -> dict:
    return yaml.safe_load((WORKFLOWS / "metrics.yml").read_text())


def index(steps: list[dict], text: str) -> int:
    (found,) = [i for i, s in enumerate(steps) if text in s.get("uses", "") + s.get("run", "")]
    return found


def test_every_push_to_main_uploads_the_file_and_a_pull_request_only_builds_it(workflow):
    # PyYAML reads the key `on` as True
    assert workflow[True] == {"pull_request": None, "push": {"branches": ["main"]}}
    assert workflow["permissions"] == {"contents": "read"}
    # never the name of a required check (test, actionlint): this job passes when a measurement fails
    assert set(workflow["jobs"]) == {"metrics"}
    steps = workflow["jobs"]["metrics"]["steps"]
    upload = steps[-1]
    assert upload["uses"].startswith("actions/upload-artifact@")
    assert upload["if"] == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert upload["with"] == {
        "name": "metrics",
        "path": "metrics.json",
        "retention-days": 90,
        "if-no-files-found": "error",
    }
    # the schema check comes before it and can stop it
    check = steps[index(steps, "check-jsonschema")]
    assert "continue-on-error" not in check
    assert "--schemafile .control-tower/schema/metrics.v1.schema.json metrics.json" in check["run"]


def test_a_measuring_step_that_fails_still_leaves_a_file(workflow):
    steps = workflow["jobs"]["metrics"]["steps"]
    assert {s["id"] for s in steps if s.get("continue-on-error")} == {"secrets", "tests", "actionlint", "features"}
    write = steps[index(steps, "scripts/metrics.py")]
    assert write["env"] == {
        "TESTS": "${{ steps.tests.outcome }}",
        "ACTIONLINT": "${{ steps.actionlint.outcome }}",
        "FEATURES": "${{ steps.features.outcome }}",
        "SECRETS_FOUND": "${{ steps.secrets.outputs.count }}",
    }


def test_the_secrets_are_counted_in_this_repository_only(workflow):
    steps = workflow["jobs"]["metrics"]["steps"]
    assert steps[1]["uses"] == "./actions/gitleaks"
    (tower,) = [i for i, s in enumerate(steps) if s.get("with", {}).get("repository") == "jan-ru/control-tower"]
    assert tower > 1


def test_the_gates_are_measured_with_what_tests_yml_runs(workflow):
    jobs = yaml.safe_load((WORKFLOWS / "tests.yml").read_text())["jobs"]
    steps = {s["id"]: s for s in workflow["jobs"]["metrics"]["steps"] if "id" in s}
    assert steps["tests"]["run"].startswith(jobs["test"]["steps"][-1]["run"] + " ")
    assert steps["actionlint"]["uses"] == jobs["actionlint"]["steps"][-1]["uses"]
    assert steps["features"]["run"] == jobs["features"]["steps"][-1]["run"]

    def tower(job: dict) -> dict:
        return next(s["with"] for s in job["steps"] if s.get("with", {}).get("repository") == "jan-ru/control-tower")

    assert tower(workflow["jobs"]["metrics"]) == tower(jobs["features"])
