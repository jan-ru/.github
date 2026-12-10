"""actions/gitleaks: the scan step, run as written in action.yml, against a stand-in gitleaks.

The install step is not run: tests/fake_gitleaks/gitleaks comes first on PATH. Each test checks
what the step passes to gitleaks, what it writes to GITHUB_OUTPUT, and when it fails.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
ACTION = ROOT / "actions" / "gitleaks" / "action.yml"
FAKE = ROOT / "tests" / "fake_gitleaks"


def scan_script() -> str:
    steps = yaml.safe_load(ACTION.read_text())["runs"]["steps"]
    return next(s["run"] for s in steps if s.get("id") == "scan")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q")
    for n in (1, 2):
        (r / f"f{n}.txt").write_text(str(n))
        git(r, "add", ".")
        git(r, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", f"c{n}")
    return r


class Run:
    def __init__(self, tmp_path: Path, cwd: Path, report: str | None = None, exit_code: int = 0, **env: str):
        self.log = tmp_path / "gitleaks.log"
        self.out = tmp_path / "github_output"
        self.out.write_text("")
        full = {
            **os.environ,
            "PATH": f"{FAKE}{os.pathsep}{os.environ['PATH']}",
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(self.out),
            "FAKE_GITLEAKS_LOG": str(self.log),
            "FAKE_GITLEAKS_EXIT": str(exit_code),
            "BASE": "",
            "HEAD": "",
            **env,
        }
        if report is not None:
            full["FAKE_GITLEAKS_REPORT"] = report
        self.proc = subprocess.run(["bash", "-c", scan_script()], cwd=cwd, env=full, capture_output=True, text=True)

    @property
    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    @property
    def outputs(self) -> dict[str, str]:
        return dict(line.split("=", 1) for line in self.out.read_text().splitlines() if line)


def test_tree_counts_the_findings(tmp_path, repo):
    r = Run(tmp_path, repo, report='[{"RuleID": "a"}, {"RuleID": "b"}]', SCAN="tree")
    assert r.proc.returncode == 0, r.proc.stderr
    assert r.outputs == {"count": "2"}
    assert "::warning::gitleaks found 2 secrets" in r.proc.stdout
    (call,) = r.calls
    assert call[:2] == ["dir", "--redact"] and call[-1] == "."


def test_tree_with_nothing_found_is_zero(tmp_path, repo):
    r = Run(tmp_path, repo, report="[]", SCAN="tree")
    assert r.proc.returncode == 0
    assert r.outputs == {"count": "0"}
    assert "::warning::" not in r.proc.stdout


@pytest.mark.parametrize(("report", "exit_code"), [("[]", 2), ('{"not": "a list"}', 0), (None, 0)])
def test_tree_fails_and_sets_no_count_when_the_scan_fails(tmp_path, repo, report, exit_code):
    r = Run(tmp_path, repo, report=report, exit_code=exit_code, SCAN="tree")
    assert r.proc.returncode != 0
    assert "count" not in r.outputs


def test_commits_scans_exactly_the_range(tmp_path, repo):
    base, head = git(repo, "rev-parse", "HEAD~1"), git(repo, "rev-parse", "HEAD")
    r = Run(tmp_path, repo, SCAN="commits", BASE=base, HEAD=head)
    assert r.proc.returncode == 0, r.proc.stderr
    assert r.calls == [["git", "--redact", "--no-banner", f"--log-opts={base}..{head}", "."]]


def test_commits_fails_on_a_finding(tmp_path, repo):
    base, head = git(repo, "rev-parse", "HEAD~1"), git(repo, "rev-parse", "HEAD")
    r = Run(tmp_path, repo, exit_code=1, SCAN="commits", BASE=base, HEAD=head)
    assert r.proc.returncode != 0


@pytest.mark.parametrize("missing", ["base", "head"])
def test_commits_refuses_a_commit_not_in_the_checkout(tmp_path, repo, missing):
    real = git(repo, "rev-parse", "HEAD")
    env = {"BASE": real, "HEAD": real, missing.upper(): "f" * 40}
    r = Run(tmp_path, repo, SCAN="commits", **env)
    assert r.proc.returncode != 0
    assert "is not in the checkout" in r.proc.stdout
    assert r.calls == []


def test_commits_needs_both_ends(tmp_path, repo):
    r = Run(tmp_path, repo, SCAN="commits", BASE="", HEAD=git(repo, "rev-parse", "HEAD"))
    assert r.proc.returncode != 0
    assert r.calls == []


def test_an_unknown_scan_is_refused(tmp_path, repo):
    r = Run(tmp_path, repo, SCAN="history")
    assert r.proc.returncode != 0
    assert "scan must be tree or commits" in r.proc.stdout
    assert r.calls == []


def test_tree_does_not_fail_on_a_finding(tmp_path, repo):
    r = Run(tmp_path, repo, report='[{"RuleID": "a"}]', SCAN="tree")
    assert r.proc.returncode == 0, r.proc.stderr
    (call,) = r.calls
    # gitleaks exits 1 on a finding unless told otherwise
    assert call[call.index("--exit-code") + 1] == "0"


def test_the_scan_runs_in_the_path_inputs_directory():
    action = yaml.safe_load(ACTION.read_text())
    assert action["inputs"]["path"]["default"] == "."
    step = next(s for s in action["runs"]["steps"] if s.get("id") == "scan")
    assert step["working-directory"] == "${{ inputs.path }}"
    # and both scans name the working directory, not another
    assert [line.split()[-1] for line in step["run"].splitlines() if line.strip().startswith("gitleaks ")] == [".", "."]
