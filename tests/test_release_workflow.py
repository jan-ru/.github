"""The shared release workflow's own steps, run as written in .github/workflows/release.yml.

Each test reads a step's `run:` script out of the workflow file and runs it with bash against a
fake `gh` (tests/fake_gh/gh), so what is tested is exactly what the workflow runs. The fixture
starts as a release that must pass; each test breaks one thing ADR-0001 requires and asserts
the refusal names it.
"""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
FAKE_GH = ROOT / "tests" / "fake_gh"

REPO = "jan-ru/demo"
TAG = "2026.11.22"
SHA = "a" * 40
HEAD = "b" * 40

CHANGELOG = """# Changelog

## [Unreleased]

- not released yet

## [2026.11.22] — 2026-11-22

Two PRs: the release workflow.

- Added the guard (#3)

## [2026.11.15] — 2026-11-15

- an older release
"""


def step(step_id: str) -> str:
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["release"]["steps"]
    return next(s["run"] for s in steps if s.get("id") == step_id)


def check_runs(*runs: tuple[str, str]) -> dict:
    return {
        "check_runs": [{"conclusion": c, "status": "completed", "completed_at": t} for c, t in runs]
    }


def fixtures() -> dict:
    api = f"repos/{REPO}"
    return {
        f"{api}/compare/{SHA}...main": {"status": "ahead"},
        f"{api}/rules/branches/main?per_page=100": [
            {"type": "deletion"},
            {"type": "pull_request", "parameters": {}},
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [{"context": "test"}, {"context": "lint"}],
                },
            },
        ],
        f"{api}/commits/{SHA}/pulls": [
            {
                "number": 7,
                "merged_at": "2026-11-22T10:00:00Z",
                "base": {"ref": "main"},
                "merge_commit_sha": SHA,
                "head": {"sha": HEAD},
            },
        ],
        f"{api}/commits/{HEAD}/check-runs#check_name=test&filter=latest": check_runs(
            ("success", "2026-11-22T09:00:00Z")
        ),
        # lint reports as a commit status, not a check run
        f"{api}/commits/{HEAD}/check-runs#check_name=lint&filter=latest": check_runs(),
        f"{api}/commits/{HEAD}/status": {"statuses": [{"context": "lint", "state": "success"}]},
        f"{api}/contents/CHANGELOG.md?ref={TAG}": {"__raw__": CHANGELOG},
        f"{api}/commits/{TAG}": {"sha": SHA},
    }


class Run:
    def __init__(self, tmp_path: Path, step_id: str, fx: dict, env: dict):
        self.tmp = tmp_path
        (tmp_path / "fixtures.json").write_text(json.dumps(fx))
        self.output = tmp_path / "github_output"
        self.output.touch()
        self.log = tmp_path / "gh.log"
        self.log.touch()
        full_env = {
            "PATH": f"{FAKE_GH}:{os.environ['PATH']}",
            "FAKE_GH_FIXTURES": str(tmp_path / "fixtures.json"),
            "FAKE_GH_LOG": str(self.log),
            "GITHUB_OUTPUT": str(self.output),
            "RUNNER_TEMP": str(tmp_path),
            "REPO": REPO,
            "REF_TYPE": "tag",
            "REF_NAME": TAG,
            "EVENT_SHA": SHA,
            "INPUT_TAG": "",
            "CHANGELOG": "CHANGELOG.md",
            "LATEST": "true",
            **env,
        }
        self.proc = subprocess.run(
            ["bash", "-c", step(step_id)], env=full_env, capture_output=True, text=True
        )

    @property
    def ok(self) -> bool:
        return self.proc.returncode == 0

    @property
    def refusal(self) -> str:
        assert self.proc.returncode != 0, self.proc.stdout
        lines = [line for line in self.proc.stderr.splitlines() if line.startswith("refused: ")]
        assert lines, self.proc.stderr
        return lines[-1]

    def outputs(self) -> dict:
        return dict(line.split("=", 1) for line in self.output.read_text().splitlines())

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]


def guard(tmp_path: Path, fx: dict | None = None, **env: str) -> Run:
    return Run(tmp_path, "guard", fixtures() if fx is None else fx, env)


# --- the guard passes a release that meets every part ---------------------------------------


def test_a_release_that_meets_every_part_passes(tmp_path):
    run = guard(tmp_path)
    assert run.ok, run.proc.stderr
    assert run.outputs() == {"tag": TAG, "sha": SHA}
    assert "guard passed: 2026.11.22" in run.proc.stdout


def test_the_notes_are_the_tags_section_only(tmp_path):
    run = guard(tmp_path)
    assert run.ok, run.proc.stderr
    assert (
        tmp_path / "notes.md"
    ).read_text() == "Two PRs: the release workflow.\n\n- Added the guard (#3)\n\n"


def test_a_train_tag_passes(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/contents/CHANGELOG.md?ref=edu-2026.11.22"] = {
        "__raw__": "## [edu-2026.11.22]\n\n- edu\n"
    }
    run = guard(tmp_path, fx, REF_NAME="edu-2026.11.22")
    assert run.ok, run.proc.stderr
    assert run.outputs()["tag"] == "edu-2026.11.22"


def test_a_rerun_names_its_tag_and_reads_its_commit(tmp_path):
    run = guard(tmp_path, REF_TYPE="branch", REF_NAME="main", EVENT_SHA="c" * 40, INPUT_TAG=TAG)
    assert run.ok, run.proc.stderr
    assert run.outputs() == {"tag": TAG, "sha": SHA}


def test_main_identical_to_the_commit_passes(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/compare/{SHA}...main"] = {"status": "identical"}
    assert guard(tmp_path, fx).ok


def test_a_skipped_required_check_counts_as_passed(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("skipped", "2026-11-22T09:00:00Z")
    )
    assert guard(tmp_path, fx).ok


def test_a_neutral_required_check_counts_as_passed(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("neutral", "2026-11-22T09:00:00Z")
    )
    run = guard(tmp_path, fx)
    assert run.ok, run.proc.stderr
    assert "check ok: test (neutral)" in run.proc.stdout


def test_the_latest_run_of_a_check_decides_a_pass(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("success", "2026-11-22T09:30:00Z"), ("failure", "2026-11-22T09:00:00Z")
    )
    assert guard(tmp_path, fx).ok


# --- part 1: the tag --------------------------------------------------------------------------


def test_a_branch_push_is_refused(tmp_path):
    assert (
        "releases a tag; it was started for the branch main"
        in guard(tmp_path, REF_TYPE="branch", REF_NAME="main").refusal
    )


@pytest.mark.parametrize(
    "tag", ["v1.2.0", "2026.13.01", "2026.11.32", "2026.1.5", "Edu-2026.11.22", "2026.11.22-rc1"]
)
def test_a_tag_that_is_not_calver_is_refused(tmp_path, tag):
    assert f"tag {tag} is not YYYY.0M.0D" in guard(tmp_path, REF_NAME=tag).refusal


def test_a_rerun_of_a_tag_that_does_not_exist_is_refused(tmp_path):
    run = guard(tmp_path, REF_TYPE="branch", REF_NAME="main", INPUT_TAG="2026.01.01")
    assert "no tag 2026.01.01 in jan-ru/demo" in run.refusal


# --- part 4: the guard ------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["behind", "diverged"])
def test_a_commit_not_on_main_is_refused(tmp_path, status):
    fx = fixtures()
    fx[f"repos/{REPO}/compare/{SHA}...main"] = {"status": status}
    assert f"is not on main (compare: {status})" in guard(tmp_path, fx).refusal


def _rules(fx: dict) -> list:
    return fx[f"repos/{REPO}/rules/branches/main?per_page=100"]


def test_a_ruleset_without_a_pull_request_rule_is_refused(tmp_path):
    fx = fixtures()
    _rules(fx)[:] = [r for r in _rules(fx) if r["type"] != "pull_request"]
    assert "does not require a pull request" in guard(tmp_path, fx).refusal


def test_a_ruleset_without_required_checks_is_refused(tmp_path):
    fx = fixtures()
    _rules(fx)[:] = [r for r in _rules(fx) if r["type"] != "required_status_checks"]
    assert "requires no status checks" in guard(tmp_path, fx).refusal


def test_a_ruleset_that_does_not_require_up_to_date_branches_is_refused(tmp_path):
    fx = fixtures()
    _rules(fx)[2]["parameters"]["strict_required_status_checks_policy"] = False
    assert "does not require branches to be up to date" in guard(tmp_path, fx).refusal


def test_a_second_required_checks_rule_that_is_not_strict_is_refused(tmp_path):
    fx = fixtures()
    _rules(fx).append(
        {
            "type": "required_status_checks",
            "parameters": {
                "strict_required_status_checks_policy": False,
                "required_status_checks": [{"context": "test"}],
            },
        }
    )
    assert "does not require branches to be up to date" in guard(tmp_path, fx).refusal


def test_a_ruleset_naming_no_check_is_refused(tmp_path):
    fx = fixtures()
    _rules(fx)[2]["parameters"]["required_status_checks"] = []
    assert "names no required check" in guard(tmp_path, fx).refusal


@pytest.mark.parametrize(
    "change",
    [
        {"merged_at": None},
        {"base": {"ref": "develop"}},
        {"merge_commit_sha": "d" * 40},
    ],
)
def test_a_commit_that_is_not_a_pr_merge_into_main_is_refused(tmp_path, change):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{SHA}/pulls"][0].update(change)
    assert "is not the merge of a pull request into main" in guard(tmp_path, fx).refusal


def test_a_commit_with_no_pull_request_is_refused(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{SHA}/pulls"] = []
    assert "is not the merge of a pull request into main" in guard(tmp_path, fx).refusal


def test_a_failed_required_check_is_refused_by_name(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("failure", "2026-11-22T09:00:00Z")
    )
    assert guard(tmp_path, fx).refusal.endswith(
        "PR #7 did not pass every required check: test=failure"
    )


def test_the_latest_run_of_a_check_decides_a_failure(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("success", "2026-11-22T09:00:00Z"), ("failure", "2026-11-22T09:30:00Z")
    )
    assert "test=failure" in guard(tmp_path, fx).refusal


def test_a_required_check_that_never_ran_is_refused(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/status"] = {"statuses": []}
    assert guard(tmp_path, fx).refusal.endswith("did not pass every required check: lint=missing")


def test_a_failed_commit_status_is_refused(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/status"] = {
        "statuses": [{"context": "lint", "state": "failure"}]
    }
    assert "lint=failure" in guard(tmp_path, fx).refusal


def test_every_failed_check_is_named(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/commits/{HEAD}/check-runs#check_name=test&filter=latest"] = check_runs(
        ("cancelled", "2026-11-22T09:00:00Z")
    )
    fx[f"repos/{REPO}/commits/{HEAD}/status"] = {"statuses": []}
    assert guard(tmp_path, fx).refusal.endswith("check: lint=missing test=cancelled")


# --- part 5: the notes ------------------------------------------------------------------------


def test_a_changelog_without_the_tags_section_is_refused(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/contents/CHANGELOG.md?ref={TAG}"] = {
        "__raw__": CHANGELOG.replace("[2026.11.22]", "[2026.11.21]")
    }
    assert "has no section, or an empty one, for 2026.11.22" in guard(tmp_path, fx).refusal


def test_an_empty_section_is_refused(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/contents/CHANGELOG.md?ref={TAG}"] = {
        "__raw__": "## [2026.11.22] — 2026-11-22\n\n  \n## [2026.11.15]\n\n- old\n"
    }
    assert "has no section, or an empty one" in guard(tmp_path, fx).refusal


def test_a_missing_changelog_is_refused(tmp_path):
    run = guard(tmp_path, CHANGELOG="CHANGELOG-education.md")
    assert "no CHANGELOG-education.md at 2026.11.22" in run.refusal


def test_a_heading_that_only_starts_like_the_tag_is_not_its_section(tmp_path):
    fx = fixtures()
    fx[f"repos/{REPO}/contents/CHANGELOG.md?ref={TAG}"] = {
        "__raw__": "## [2026.11.22.1]\n\n- another\n"
    }
    assert "has no section" in guard(tmp_path, fx).refusal


# --- parts 5 and 6: publishing ----------------------------------------------------------------


def publish(
    tmp_path: Path, metrics: dict | None, *, exists: bool = False, latest: str = "true"
) -> Run:
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "coverage.md").write_text("# coverage\n")
    if metrics is not None:
        (assets / "metrics.json").write_text(json.dumps(metrics))
    (tmp_path / "notes.md").write_text("- notes\n")
    return Run(
        tmp_path,
        "publish",
        {"release:exists": exists},
        {
            "TAG": TAG,
            "SHA": SHA,
            "ASSETS": str(assets),
            "NOTES": str(tmp_path / "notes.md"),
            "LATEST": latest,
        },
    )


MEASURED = {"schema_version": 1, "ref": f"refs/tags/{TAG}", "commit": SHA}


def test_a_new_release_is_a_full_release_with_the_notes(tmp_path):
    run = publish(tmp_path, MEASURED)
    assert run.ok, run.proc.stderr
    create, upload = [
        c for c in run.calls() if c[:2] in (["release", "create"], ["release", "upload"])
    ]
    assert create == [
        "release",
        "create",
        TAG,
        "-R",
        REPO,
        "--verify-tag",
        "--title",
        TAG,
        "--notes-file",
        str(tmp_path / "notes.md"),
        "--latest=true",
    ]
    assert upload[:5] == ["release", "upload", TAG, "-R", REPO]
    assert "--clobber" in upload
    assert sorted(Path(p).name for p in upload[6:]) == ["coverage.md", "metrics.json"]


def test_a_train_without_the_latest_label_is_created_without_it(tmp_path):
    run = publish(tmp_path, MEASURED, latest="false")
    assert run.ok, run.proc.stderr
    assert "--latest=false" in next(c for c in run.calls() if c[:2] == ["release", "create"])


def test_an_existing_release_keeps_its_notes_and_gets_the_assets_again(tmp_path):
    run = publish(tmp_path, MEASURED, exists=True)
    assert run.ok, run.proc.stderr
    kinds = [c[:2] for c in run.calls()]
    assert ["release", "create"] not in kinds
    assert ["release", "upload"] in kinds
    assert "its notes are kept" in run.proc.stdout


def test_assets_without_metrics_are_refused(tmp_path):
    run = publish(tmp_path, None)
    assert "the assets hold no metrics.json" in run.refusal
    assert not [c for c in run.calls() if c[:1] == ["release"]]


@pytest.mark.parametrize("change", [{"ref": "refs/heads/main"}, {"commit": "e" * 40}])
def test_metrics_measured_elsewhere_are_refused(tmp_path, change):
    run = publish(tmp_path, {**MEASURED, **change})
    assert "metrics.json was not measured at 2026.11.22" in run.refusal
    assert not [c for c in run.calls() if c[:1] == ["release"]]


def test_the_workflow_never_makes_a_pre_release():
    assert "--prerelease" not in WORKFLOW.read_text()


def release_job() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["release"]


def test_a_missing_assets_artifact_fails_before_the_release_step():
    steps = release_job()["steps"]
    download = next(i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/download-artifact@"))
    publish_at = next(i for i, s in enumerate(steps) if s.get("id") == "publish")
    assert download < publish_at
    assert steps[download]["with"]["name"] == "${{ inputs.assets-artifact }}"
    # download-artifact fails when the named artifact does not exist; nothing lets the job go on past it
    assert "continue-on-error" not in steps[download]
    assert "if" not in steps[publish_at]


def test_two_runs_for_the_same_tag_do_not_overlap():
    assert release_job()["concurrency"] == {
        "group": "release-${{ inputs.tag || github.ref_name }}",
        "cancel-in-progress": False,
    }
