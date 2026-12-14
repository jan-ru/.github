# CI: this repository's own tests, actionlint, the feature registry check, and Dependabot

- **Date:** 2026-12-09
- **Status:** implemented; runs on every PR and push to `main`. Describes the code at `bed5ee2`
- **Decision records:** [ADR-0001](../adr/0001-releases-from-one-shared-workflow.md) (consequences: its own tests and
  Dependabot), [ADR-0002](../adr/0002-shared-security-actions.md) (what the tests cover); control-tower's ADR-0016 for
  `features.toml`
- **Code:** [`.github/workflows/tests.yml`](../../.github/workflows/tests.yml),
  [`.github/dependabot.yml`](../../.github/dependabot.yml), [`tests/requirements.txt`](../../tests/requirements.txt),
  [`features.toml`](../../features.toml)
- **Related:** [release workflow](release-workflow.md), [security actions](security-actions.md),
  [community health](community-health.md)

## Goal

Prove what this repository shares before a caller moves its pin: the release workflow's scripts, the gitleaks scan
and Scorecard's shape run as tests; the workflows pass actionlint; every file belongs to a feature.

## Decisions

- **Python 3.14**, with pytest and PyYAML pinned in `tests/requirements.txt` (pytest 9.2.0, PyYAML 6.0.4).
- **Every action pinned by commit SHA**, and actionlint by image digest.
- **One feature check for every repository:** control-tower's standard-library `scripts/features.py`, checked out at
  a pinned commit.

## `tests.yml`

On `pull_request` and on `push` to `main`, with `contents: read`. Three jobs:

| Job | What it runs |
|---|---|
| `test` | checkout, control-tower at `448046a` into `.control-tower` (as `features`), Python 3.14, `pip install -r tests/requirements.txt`, `python -m pytest -q tests` |
| `actionlint` | `rhysd/actionlint` 1.7.12 by digest, `-color`; the image carries shellcheck, so `run:` blocks are checked |
| `features` | checkout without credentials, control-tower at `448046a` into `.control-tower`, Python 3.14, `python .control-tower/scripts/features.py --root .`; 5-minute timeout |

## `dependabot.yml`

Weekly: `github-actions` at `/`, and `pip` at `/tests`. Callers move their own pins to this repository.

## Behaviour

`tests/test_ci.py` reads `tests.yml` and `dependabot.yml`, and runs control-tower's `features.py` on a small
repository when a control-tower checkout is at hand: the `test` job checks one out; locally it is skipped without
one, and in CI it fails without one. Each statement ends in
the tests that prove it.

- Every PR and every push to `main` runs the tests on Python 3.14 and, in a job that is not required, on 3.15; actionlint with shellcheck over the workflows, and
  the feature registry check.
  `tests/test_ci.py::test_every_pr_and_push_to_main_runs_the_tests_actionlint_and_the_feature_check`
- The feature check fails when a tracked file belongs to no feature or a spec cites a test that does not exist.
  `tests/test_ci.py::test_the_feature_check_fails_on_an_unowned_file_or_a_citation_that_does_not_exist`
- Dependabot proposes weekly updates of the pinned actions and of the test requirements.
  `tests/test_ci.py::test_dependabot_updates_the_actions_and_the_test_requirements_weekly`

## Known gaps (as found on 2026-12-09)

- **The control-tower pin is not watched.** It is a checkout `ref:`, not a `uses:`, so Dependabot never moves it; it
  is bumped by hand. Local control-tower was at `4ef8443` on 2026-12-09; the specs pass with both that and the pinned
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
