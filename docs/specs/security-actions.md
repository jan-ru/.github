# The security actions: pinned gitleaks and OpenSSF Scorecard, run as steps in each repository's own jobs

- **Date:** 2026-12-09
- **Status:** implemented and in use. Two composite actions; the gitleaks scan step and Scorecard's `shape.jq` are
  tested here, the install steps and the Scorecard run step are not. Describes the code at `bed5ee2`
- **Decision records:** [ADR-0002](../adr/0002-shared-security-actions.md) (changes one rule of control-tower's
  ADR-0009 and ADR-0011, and shapes results per its ADR-0005)
- **Code:** [`actions/gitleaks/action.yml`](../../actions/gitleaks/action.yml),
  [`actions/scorecard/action.yml`](../../actions/scorecard/action.yml),
  [`actions/scorecard/shape.jq`](../../actions/scorecard/shape.jq); tests in
  [`tests/test_gitleaks_action.py`](../../tests/test_gitleaks_action.py) with the stand-in
  [`tests/fake_gitleaks/gitleaks`](../../tests/fake_gitleaks/gitleaks), and
  [`tests/test_scorecard_shape.py`](../../tests/test_scorecard_shape.py)
- **Related:** [release workflow](release-workflow.md), [CI](ci.md). Callers: finance-tools, my-svelte-app and
  businessglossary (gitleaks in their PR checks, both actions in `release-assets.yml`), and cap-tools by the README's
  table

## Goal

One definition of how every repository runs gitleaks and Scorecard for its `metrics.json` and its pull request check:
the same pinned versions, checked against their hashes, the same commands and the same output, changed here once.

## Decisions

- **Composite actions, not a reusable workflow** (ADR-0002 part 4): the PR secret check has to run inside each
  repository's own required check, and an action is a step.
- **Callers pin a full commit SHA** (part 2); a version and its hash change here in one PR (part 3).
- **Each tool is downloaded and checked against its SHA-256** before it runs.
- **What stays with the caller** (part 5): its `.gitleaks.toml`, the job and its permissions, and writing the results
  into `metrics.json`.

## `actions/gitleaks`

Inputs: `scan` (`tree` or `commits`, required), `path` (default `.`, the scan's working directory), `base` and `head`
(for `commits`). Output: `count`.

1. **Install:** gitleaks 8.30.1 `linux_x64`, `curl` with 3 retries and a 120 s limit, `sha256sum -c`, extracted to
   `$RUNNER_TEMP/gitleaks-bin` and added to `PATH`.
2. **Scan** (`id: scan`), in `path`:
   - `tree`: `gitleaks dir --redact --no-banner --exit-code 0 --report-format json --report-path <tmp> .`; `count` is
     the length of the report, which must be a JSON list; a count above 0 prints a `::warning::`.
   - `commits`: both `base` and `head` must be given and resolve to commits in the checkout (gitleaks would report no
     leaks for a range git cannot resolve); then `gitleaks git --redact --no-banner --log-opts=<base>..<head> .`,
     which fails the step on a finding.
   - any other `scan` fails with `::error::`.

No report leaves the runner. The `.gitleaks.toml` in `path`, if any, is picked up by gitleaks itself.

## `actions/scorecard`

Inputs: `token` (required, normally `github.token`), `repository` (default the caller's). Outputs: `result` (compact
JSON, or empty) and `file` (its path, set only with a result). The calling job grants `contents`, `actions`,
`checks`, `issues`, `pull-requests`, `statuses` and `security-events`, each `read`.

1. **Install:** Scorecard 5.7.0 `linux_amd64`, checked the same way, into `$RUNNER_TEMP/scorecard-bin` (not `PATH`).
2. **Run** (`id: shape`): `scorecard --repo=github.com/<repository> --format=json` through the API, no checkout;
   `shape.jq` turns the raw result into ADR-0005's object `{version, score, checks?}`. An empty shape writes "No
   Scorecard result" to the step summary and sets no output.

`shape.jq` keeps the version and overall score as Scorecard reports them, and each check whose score is an integer
0–10 (Scorecard's -1 is undecided). An overall score outside 0–10, or no version, gives nothing.

## Behaviour

The tests run with `python -m pytest -q tests` in `tests.yml`: the gitleaks scan step read out of `action.yml` and run
with bash against the stand-in, Scorecard's run step against a stand-in binary, both install steps against a
stand-in `curl`, and `shape.jq` with the `jq` on `PATH`. Each statement ends in the tests that prove it.

### gitleaks

- `scan: tree` runs `gitleaks dir --redact` on the directory, sets `count` to the number of findings and warns when it
  is above 0.
  `tests/test_gitleaks_action.py::test_tree_counts_the_findings`,
  `tests/test_gitleaks_action.py::test_tree_with_nothing_found_is_zero`
- `scan: tree` fails and sets no `count` when gitleaks exits non-zero, or its report is missing or not a list.
  `tests/test_gitleaks_action.py::test_tree_fails_and_sets_no_count_when_the_scan_fails`
- `scan: tree` does not fail on a finding (`--exit-code 0`).
  `tests/test_gitleaks_action.py::test_tree_does_not_fail_on_a_finding`
- `scan: commits` scans exactly `base..head`, redacted, and fails on a finding.
  `tests/test_gitleaks_action.py::test_commits_scans_exactly_the_range`,
  `tests/test_gitleaks_action.py::test_commits_fails_on_a_finding`
- `scan: commits` fails without running gitleaks when either end is missing or not in the checkout.
  `tests/test_gitleaks_action.py::test_commits_refuses_a_commit_not_in_the_checkout`,
  `tests/test_gitleaks_action.py::test_commits_needs_both_ends`
- Any other `scan` fails without running gitleaks.
  `tests/test_gitleaks_action.py::test_an_unknown_scan_is_refused`
- The scan runs in the `path` input's directory.
  `tests/test_gitleaks_action.py::test_the_scan_runs_in_the_path_inputs_directory`
- The install step refuses a download whose SHA-256 does not match.
  `tests/test_install_steps.py::test_gitleaks_install_refuses_a_download_whose_sha256_does_not_match`

### Scorecard

- Every decided check is kept with the version and overall score.
  `tests/test_scorecard_shape.py::test_every_check_decided`
- An undecided (-1) or fractional check score is left out, and with no decided check `checks` is left out.
  `tests/test_scorecard_shape.py::test_an_undecided_check_is_left_out`,
  `tests/test_scorecard_shape.py::test_a_fractional_check_score_is_left_out`,
  `tests/test_scorecard_shape.py::test_no_check_decided_leaves_checks_out`
- An overall score of -1, or an empty or missing version, gives nothing.
  `tests/test_scorecard_shape.py::test_an_overall_minus_one_gives_nothing`,
  `tests/test_scorecard_shape.py::test_a_missing_version_gives_nothing`
- An overall score above 10 gives nothing.
  `tests/test_scorecard_shape.py::test_an_overall_score_above_ten_gives_nothing`
- The action sets `result` and `file` from the shaped result, or only a step-summary line when there is none.
  `tests/test_scorecard_action.py::test_a_shaped_result_sets_result_and_file`,
  `tests/test_scorecard_action.py::test_no_shaped_result_sets_only_a_summary_line`
- The install step refuses a download whose SHA-256 does not match.
  `tests/test_install_steps.py::test_scorecard_install_refuses_a_download_whose_sha256_does_not_match`

## Known gaps (as found on 2026-12-09)

- **The scripts in `action.yml` are not linted.** actionlint and its shellcheck read workflows, not `action.yml`
  files (as ADR-0002 says); `tests.yml`'s header reads as if everything were covered.
- **The versions are not watched.** gitleaks 8.30.1 and Scorecard 5.7.0 are env values in the install steps, so
  Dependabot never proposes a new one; they move by hand (ADR-0002 part 3).
- ADR-0002 names businessglossary as the first caller with the others to follow; local checkouts of finance-tools,
  my-svelte-app and businessglossary all call the actions now.
- `tests/fake_gh/gh` is listed under this feature in `features.toml`, but no security test uses it.
- Locally, `python -m pytest -q tests` on Python 3.14.7 passed 59 of 59; the real downloads and Scorecard itself run
  only in Actions.

## Out of scope

- Each repository's `.gitleaks.toml`, its calling jobs and permissions, and writing results into `metrics.json`.
- What control-tower does with the results (its ADR-0005, ADR-0009, ADR-0011).
- Keeping a gitleaks report or uploading Scorecard results as SARIF.
