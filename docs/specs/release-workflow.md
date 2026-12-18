# The release workflow: turn a pushed CalVer tag into a full GitHub release, or refuse with the reason

- **Date:** 2026-12-09
- **Status:** implemented and in use. One reusable workflow, `release.yml`, whose step scripts are tested here against
  a fake `gh`; the artifact download and the workflow's wiring run only in Actions. Describes the code at `bed5ee2`
- **Decision records:** [ADR-0001](../adr/0001-releases-from-one-shared-workflow.md)
- **Code:** [`.github/workflows/release.yml`](../../.github/workflows/release.yml); tests in
  [`tests/test_release_workflow.py`](../../tests/test_release_workflow.py) with the stand-in
  [`tests/fake_gh/gh`](../../tests/fake_gh/gh)
- **Related:** [security actions](security-actions.md), [CI](ci.md), [community health](community-health.md).
  Callers: finance-tools and my-svelte-app (`release-assets.yml`), and cap-tools and infra by the README's table

## Goal

One way to release in every repository that holds production software: a person pushes a CalVer tag on `main`, and
everything after it runs without judgement. The workflow refuses any tag that is not a green merge on `main`, takes
the notes from the changelog, requires a `metrics.json` measured at the tag, and makes a full release, never a
pre-release.

## Decisions

- **One reusable workflow, here** (ADR-0001 part 9), called with `on: workflow_call` and pinned by commit SHA.
- **The step scripts are inline.** A called workflow cannot check out its own repository at the caller's pin, so an
  inline script is the only way the pin covers the code that runs. The tests read the scripts out of the YAML and run
  them as written.
- **The guard reads the PR's checks, it does not re-run them** (part 4). "Merged" means "green" only when `main`'s
  ruleset requires a PR, required checks, and up-to-date branches, so the guard refuses a ruleset without all three.
- **Full release, notes from the changelog** (part 5); the `latest` input decides GitHub's "Latest" label per train.
- **No release without `metrics.json` measured at the tag** (part 6).
- **Re-running is safe.** An existing release keeps its notes; the assets are uploaded again with `--clobber`.

## Inputs

| Input | Default | Meaning |
|---|---|---|
| `changelog` | `CHANGELOG.md` | the changelog whose `## [<tag>]` section becomes the notes |
| `latest` | `true` | passed as `--latest=<value>`; one train per repository holds the label |
| `assets-artifact` | `release-assets` | the workflow artifact the caller uploaded, `metrics.json` among it |
| `tag` | empty | an existing tag to release again by hand; empty means the pushed tag |

## The job

One job, `release`, on `ubuntu-latest`, with `concurrency: release-<tag>` (not cancelled in progress) and the
permissions `contents: write`, `pull-requests: read`, `checks: read`, `statuses: read`. The caller must grant the
same. Every refusal prints `::error title=Release refused::<reason>` and `refused: <reason>` on stderr, then exits 1.

1. **Guard, and the notes** (`id: guard`):
   - The tag is `inputs.tag` (its commit read from `repos/<repo>/commits/<tag>`), else the pushed tag and
     `github.sha`; a run started by anything but a tag is refused.
   - The tag must match `^([a-z]+-)?YYYY.0M.0D$` with a real month (01–12) and day (01–31).
   - `compare/<sha>...main` must be `ahead` or `identical`.
   - `rules/branches/main` (one page of 100) must hold a `pull_request` rule and at least one
     `required_status_checks` rule; every such rule must set `strict_required_status_checks_policy`; together they
     must name at least one check.
   - `commits/<sha>/pulls` must hold exactly one PR merged into `main` whose `merge_commit_sha` is the commit.
   - For each required check name on that PR's head: the latest check run (by `completed_at`) decides, passing on
     `success`, `skipped` or `neutral`; with no check run of that name, the combined commit status of that context
     decides (`missing` when there is none). All failures are named in one refusal.
   - The changelog is read raw at the tag; the lines after the heading that starts with `## [<tag>]`, up to the next
     `## `, with leading blank lines dropped, go to `$RUNNER_TEMP/notes.md`. A missing changelog, or a missing or
     blank section, is refused.
   - Outputs `tag` and `sha`.
2. **Fetch the caller's assets:** `actions/download-artifact` (v8.0.2, by SHA) into `$RUNNER_TEMP/assets`.
3. **Create the release and attach the assets** (`id: publish`):
   - `metrics.json` must be present and name `ref: refs/tags/<tag>` and `commit: <sha>`. Nothing else in it is
     checked.
   - If no release exists for the tag: `gh release create <tag> --verify-tag --title <tag> --notes-file notes.md
     --latest=<latest>`. If one exists, its notes are kept.
   - Every file in the assets is uploaded with `--clobber`.

## Behaviour

The tests run with `python -m pytest -q tests` in `tests.yml`, each step script read out of `release.yml` and run with
bash against `tests/fake_gh/gh`. Each statement ends in the tests that prove it.

### The guard

- A tag that meets every part passes, and the guard outputs its tag and commit.
  `tests/test_release_workflow.py::test_a_release_that_meets_every_part_passes`
- A train tag (`edu-YYYY.0M.0D`) passes.
  `tests/test_release_workflow.py::test_a_train_tag_passes`
- A manual re-run names its tag, and the guard reads that tag's commit rather than the event's; a tag that does not
  exist is refused.
  `tests/test_release_workflow.py::test_a_rerun_names_its_tag_and_reads_its_commit`,
  `tests/test_release_workflow.py::test_a_rerun_of_a_tag_that_does_not_exist_is_refused`
- A run started by a branch push is refused.
  `tests/test_release_workflow.py::test_a_branch_push_is_refused`
- A tag that is not CalVer, has an impossible month or day, is unpadded, has a capitalised train or a suffix, is
  refused.
  `tests/test_release_workflow.py::test_a_tag_that_is_not_calver_is_refused`
- A commit that `main` is ahead of, or identical to, is on `main`; one behind or diverged is refused.
  `tests/test_release_workflow.py::test_a_release_that_meets_every_part_passes`,
  `tests/test_release_workflow.py::test_main_identical_to_the_commit_passes`,
  `tests/test_release_workflow.py::test_a_commit_not_on_main_is_refused`
- A ruleset without a pull request rule, without required checks, naming no check, or with any required-checks rule
  that does not require up-to-date branches, is refused.
  `tests/test_release_workflow.py::test_a_ruleset_without_a_pull_request_rule_is_refused`,
  `tests/test_release_workflow.py::test_a_ruleset_without_required_checks_is_refused`,
  `tests/test_release_workflow.py::test_a_ruleset_naming_no_check_is_refused`,
  `tests/test_release_workflow.py::test_a_ruleset_that_does_not_require_up_to_date_branches_is_refused`,
  `tests/test_release_workflow.py::test_a_second_required_checks_rule_that_is_not_strict_is_refused`
- A commit that is not the merge of a PR into `main` (unmerged, another base, another merge commit, or no PR) is
  refused.
  `tests/test_release_workflow.py::test_a_commit_that_is_not_a_pr_merge_into_main_is_refused`,
  `tests/test_release_workflow.py::test_a_commit_with_no_pull_request_is_refused`
- A required check passes on `success` or `skipped`; the latest run decides, both ways; a failed one is refused by
  name, and every failed check is named in one refusal.
  `tests/test_release_workflow.py::test_a_release_that_meets_every_part_passes`,
  `tests/test_release_workflow.py::test_a_skipped_required_check_counts_as_passed`,
  `tests/test_release_workflow.py::test_the_latest_run_of_a_check_decides_a_pass`,
  `tests/test_release_workflow.py::test_the_latest_run_of_a_check_decides_a_failure`,
  `tests/test_release_workflow.py::test_a_failed_required_check_is_refused_by_name`,
  `tests/test_release_workflow.py::test_every_failed_check_is_named`
- A `neutral` check run counts as passing.
  `tests/test_release_workflow.py::test_a_neutral_required_check_counts_as_passed`
- A check with no check run is decided by the commit status of that name: `success` passes, a failure is refused,
  and none at all is refused as `missing`.
  `tests/test_release_workflow.py::test_a_release_that_meets_every_part_passes`,
  `tests/test_release_workflow.py::test_a_failed_commit_status_is_refused`,
  `tests/test_release_workflow.py::test_a_required_check_that_never_ran_is_refused`

### The notes

- The notes are the tag's section only, without the heading or the leading blank lines.
  `tests/test_release_workflow.py::test_the_notes_are_the_tags_section_only`
- A changelog without the tag's section, with an empty one, or with only a heading that starts like the tag, is
  refused; so is a changelog that does not exist at the tag.
  `tests/test_release_workflow.py::test_a_changelog_without_the_tags_section_is_refused`,
  `tests/test_release_workflow.py::test_an_empty_section_is_refused`,
  `tests/test_release_workflow.py::test_a_heading_that_only_starts_like_the_tag_is_not_its_section`,
  `tests/test_release_workflow.py::test_a_missing_changelog_is_refused`

### Publishing

- A new release is a full release, verified against the tag, titled with it, with the notes and the `latest` value;
  every asset is uploaded with `--clobber`.
  `tests/test_release_workflow.py::test_a_new_release_is_a_full_release_with_the_notes`,
  `tests/test_release_workflow.py::test_a_train_without_the_latest_label_is_created_without_it`
- An existing release keeps its notes and gets the assets again.
  `tests/test_release_workflow.py::test_an_existing_release_keeps_its_notes_and_gets_the_assets_again`
- Assets without `metrics.json`, or with one that names another ref or commit, are refused before any release call.
  `tests/test_release_workflow.py::test_assets_without_metrics_are_refused`,
  `tests/test_release_workflow.py::test_metrics_measured_elsewhere_are_refused`
- The workflow never makes a pre-release.
  `tests/test_release_workflow.py::test_the_workflow_never_makes_a_pre_release`
- A caller that uploaded no assets artifact fails at the download step, before the release step.
  `tests/test_release_workflow.py::test_a_missing_assets_artifact_fails_before_the_release_step`
- Two runs for the same tag do not overlap.
  `tests/test_release_workflow.py::test_two_runs_for_the_same_tag_do_not_overlap`

## Known gaps (as found on 2026-12-09)

- **ADR-0001 is behind the code.** It still calls the workflow "still to be written", names jan-ru/system-health
  (now control-tower), and its calling example grants only `contents: write`; the workflow also needs
  `pull-requests`, `checks` and `statuses` read, as its header says. The code adds what the ADR does not state: the
  CalVer pattern check, the ruleset-shape refusals, commit statuses as a fallback for check runs, the `tag` re-run
  input and the `assets-artifact` input.
- **`metrics.json` is not validated** against control-tower's schema; only `ref` and `commit` are compared.
- **No pagination:** `rules/branches/main` reads one page of 100, `commits/<sha>/pulls` and the combined status one
  default page each.
- **Classic branch protection is invisible.** Only rulesets are read, so a repository protected the classic way is
  refused for requiring no PR.
- A check run still in progress has no `completed_at` and sorts first, so an older completed run of the same name
  can decide instead of it. Untested.
- On a re-run, notes changed in the changelog since the first run are not applied.
- The download step, the job's wiring and permissions run only in Actions; actionlint (with shellcheck) checks the
  YAML and inline scripts in CI and was not run locally on 2026-12-09. Locally, `python -m pytest -q tests` on
  Python 3.14.7 passed 59 of 59.

## Out of scope

- Building or measuring the assets, and deploying: the caller's own `assets` and `deploy` jobs (ADR-0001 parts 6, 7).
- Pushing the tag, and the release PR that curates the changelog (parts 2, 3).
- Tagging this repository itself, which makes no GitHub releases.
- Moving callers' pins: each caller's Dependabot.
