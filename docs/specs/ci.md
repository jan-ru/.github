# CI: this repository's own tests, actionlint, the feature registry check, its metrics, its daily report, and Dependabot

- **Date:** 2026-12-09
- **Status:** implemented; runs on every PR and push to `main`. Describes the code at `bed5ee2`
- **Decision records:** [ADR-0001](../adr/0001-releases-from-one-shared-workflow.md) (consequences: its own tests and
  Dependabot), [ADR-0002](../adr/0002-shared-security-actions.md) (what the tests cover); control-tower's ADR-0016 for
  `features.toml` and ADR-0003 for `metrics.json`
- **Code:** [`.github/workflows/tests.yml`](../../.github/workflows/tests.yml),
  [`.github/workflows/metrics.yml`](../../.github/workflows/metrics.yml), [`scripts/metrics.py`](../../scripts/metrics.py),
  [`.github/workflows/report.yml`](../../.github/workflows/report.yml),
  [`.github/dependabot.yml`](../../.github/dependabot.yml), [`tests/requirements.txt`](../../tests/requirements.txt),
  [`features.toml`](../../features.toml)
- **Related:** [release workflow](release-workflow.md), [security actions](security-actions.md),
  [community health](community-health.md)

## Goal

Prove what this repository shares before a caller moves its pin: the release workflow's scripts, the gitleaks scan
and Scorecard's shape run as tests; the workflows pass actionlint; every file belongs to a feature.

## Decisions

- **Python 3.14**, with pytest and PyYAML pinned in `tests/requirements.txt` (pytest 9.2.0, PyYAML 6.0.5).
- **Every action pinned by commit SHA**, and actionlint by image digest.
- **One feature check for every repository:** control-tower's standard-library `scripts/features.py`, checked out at
  a pinned commit.

## `tests.yml`

On `pull_request` and on `push` to `main`, with `contents: read`. Four jobs:

| Job | What it runs |
|---|---|
| `test` | checkout, control-tower at `448046a` into `.control-tower` (as `features`), Python 3.14, `pip install -r tests/requirements.txt`, `python -m pytest -q tests` |
| `test-python-next` | the same as `test` on Python 3.15, as `test (Python 3.15)`; not a required check |
| `actionlint` | `rhysd/actionlint` 1.7.12 by digest, `-color`; the image carries shellcheck, so `run:` blocks are checked |
| `features` | checkout without credentials, control-tower at `448046a` into `.control-tower`, Python 3.14, `python .control-tower/scripts/features.py --root .`; 5-minute timeout |

## `metrics.yml`

On `pull_request` and on `push` to `main`, with `contents: read`: one job, `metrics`, with a 15-minute timeout. It
measures the commit and writes `metrics.json` in control-tower's format (its ADR-0003):

| Field | From |
|---|---|
| `security.secrets_found` | this repository's own gitleaks action, `scan: tree`, before control-tower is checked out |
| `quality.tests` | pytest's JUnit report of `tests/`, on Python 3.14 |
| `gates` | the outcomes of the tests, actionlint and the feature check, run as in `tests.yml` |

Left out, so not measured:

- **`coverage_pct`:** what this repository ships is shell and jq in workflow and action files. Python line coverage
  would describe only `scripts/metrics.py`.
- **`vulnerabilities`:** the dependencies are the two test requirements, and no scanner runs over them here.
- **`scorecard`:** not run here.

## `report.yml`

Every day at 05:17 UTC, or by hand, jan-ru/control-tower's shared workflow makes this repository's report on itself: a page
as the run's summary, and a file that goes to the app at `https://report.jrmuller.nl`, behind a login (control-tower
ADR-0050 to ADR-0052). It may read this repository, and uses no secret.

## `dependabot.yml`

Weekly: `github-actions` at `/` and at `/actions/company-data` (the action that it uses), and `pip` at
`/tests`. Callers move their own pins to this repository.

## Behaviour

`tests/test_ci.py` reads `tests.yml`, `report.yml` and `dependabot.yml`, and runs control-tower's `features.py` on a small
repository when a control-tower checkout is at hand: the `test` job checks one out; locally it is skipped without
one, and in CI it fails without one. Each statement ends in
the tests that prove it.

- Every PR and every push to `main` runs the tests on Python 3.14 and, in a job that is not required, on 3.15; actionlint with shellcheck over the workflows, and
  the feature registry check.
  `tests/test_ci.py::test_every_pr_and_push_to_main_runs_the_tests_actionlint_and_the_feature_check`
- The feature check fails when a tracked file belongs to no feature or a spec cites a test that does not exist.
  `tests/test_ci.py::test_the_feature_check_fails_on_an_unowned_file_or_a_citation_that_does_not_exist`
- Every push to `main` uploads `metrics.json` as the artifact `metrics`, after it passes control-tower's schema; a pull
  request builds and checks the file without uploading it.
  `tests/test_metrics.py::test_every_push_to_main_uploads_the_file_and_a_pull_request_only_builds_it`
- The file names the repository, the commit, the ref and the run that measured it.
  `tests/test_metrics.py::test_the_file_names_the_repository_the_commit_the_ref_and_the_run`
- On a pull request the ref is the head branch.
  `tests/test_metrics.py::test_a_pull_request_is_measured_under_its_head_branch`
- A measuring step that fails does not stop the file.
  `tests/test_metrics.py::test_a_measuring_step_that_fails_still_leaves_a_file`
- A gate passes only when its step succeeded.
  `tests/test_metrics.py::test_a_gate_passed_only_when_its_step_succeeded`
- The gates run the same commands, actionlint image and control-tower commit as `tests.yml`.
  `tests/test_metrics.py::test_the_gates_are_measured_with_what_tests_yml_runs`
- The tests are counted from the JUnit report, an error as a failure.
  `tests/test_metrics.py::test_the_tests_are_counted_from_the_junit_report_and_an_error_is_a_failure`
- Without a JUnit report the test counts are left out.
  `tests/test_metrics.py::test_a_missing_junit_report_leaves_the_tests_out`
- No secrets found is 0; a failed scan leaves the count out.
  `tests/test_metrics.py::test_no_secrets_is_0_and_a_failed_scan_is_left_out`
- The secret scan covers this repository's files only, not control-tower's.
  `tests/test_metrics.py::test_the_secrets_are_counted_in_this_repository_only`
- The daily report comes from control-tower's shared workflow, pinned to a commit, daily and by hand, which may only read
  and ask for a signed token.
  `tests/test_ci.py::test_the_daily_report_is_control_tower_s_shared_workflow_which_may_only_read`
- Dependabot proposes weekly updates of the pinned actions, of the action that `actions/company-data` uses and of the
  test requirements.
  `tests/test_ci.py::test_dependabot_updates_the_actions_and_the_test_requirements_weekly`

## Known gaps (as found on 2026-12-09)

- **The control-tower pin is not watched.** It is a checkout `ref:`, not a `uses:`, so Dependabot never moves it; it
  is bumped by hand, in `tests.yml` and `metrics.yml` together. Local control-tower was at `4ef8443` on 2026-12-09; the specs pass with both that and the pinned
  `448046a`.
- **actionlint does not read `action.yml`**, so the composite actions' scripts are not shellchecked (see
  [security actions](security-actions.md)); the workflow's header comment reads as if they were.
- Whether Dependabot's `github-actions` ecosystem moves the `docker://` actionlint digest was not verified.
- `test` and `actionlint` have no timeout of their own (GitHub's 6-hour default).
- Locally on 2026-12-09: `python -m pytest -q tests` on Python 3.14.7 passed 59 of 59; actionlint was not run.

## Out of scope

- What the tests assert: the [release workflow](release-workflow.md) and [security actions](security-actions.md)
  specs.
- The callers' Dependabot, which moves their pins to this repository.
- Branch protection of this repository's `main`.
