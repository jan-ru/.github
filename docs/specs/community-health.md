# Community health: the account's default security policy, issue and PR templates, and a profile page

- **Date:** 2026-12-09
- **Status:** in place, static files read by `tests/test_community_health.py`. Describes the code at `bed5ee2`
- **Decision records:** none; [ADR-0001](../adr/0001-releases-from-one-shared-workflow.md) part 10 is why this
  repository is public
- **Code:** [`SECURITY.md`](../../SECURITY.md), [`ISSUE_TEMPLATE/`](../../ISSUE_TEMPLATE),
  [`PULL_REQUEST_TEMPLATE.md`](../../PULL_REQUEST_TEMPLATE.md), [`profile/README.md`](../../profile/README.md)
- **Related:** [release workflow](release-workflow.md), [security actions](security-actions.md), [CI](ci.md)

## Goal

Give every `jan-ru` repository without files of its own a security policy, issue templates and a PR template, through
GitHub's default community health files: a public repository named `.github` whose files GitHub uses for any
repository of the account, public or private, that has no file of that type.

## Decisions

- **Defaults, not copies.** A repository's own file takes precedence; nothing here is pushed anywhere.
- **`SECURITY.md` is generated** by control-tower's github-config (README); this copy is its output.

## The files

- **`SECURITY.md`:** report privately through the repository's Security tab ("Report a vulnerability"), never in a
  public issue; acknowledgement in about a week, best effort; real client data, personal data or credentials found
  anywhere are to be reported the same way.
- **`ISSUE_TEMPLATE/bug_report.md`** (label `bug`) and **`feature_request.md`** (label `enhancement`), each asking for
  the affected repo or sub-project. No `config.yml`, so blank issues stay allowed.
- **`PULL_REQUEST_TEMPLATE.md`:** related issue, summary, test plan, and the Definition of Done from
  jan-ru/control-tower's `docs/procedures/change.md` (§4), with a line that no secrets, client data or personal data
  are included.
- **`profile/README.md`:** the repositories with purpose and stack, and each one's Dependabot coverage.

## Behaviour

`tests/test_community_health.py` reads the files as GitHub serves them; GitHub's own part, using them for a
repository that has none of its own, is not run. Each statement ends in the tests that prove it.

- A repository with no `SECURITY.md` of its own shows this policy.
  `tests/test_community_health.py::test_the_security_policy_sends_reports_to_private_reporting`
- A repository with no issue templates of its own offers the bug report and the feature request, labelled `bug` and
  `enhancement`.
  `tests/test_community_health.py::test_the_issue_templates_are_a_bug_report_and_a_feature_request_with_their_labels`
- A repository with no PR template of its own fills new PRs with this one.
  `tests/test_community_health.py::test_the_pr_template_has_its_sections_and_the_definition_of_done`
- `profile/README.md` lists the repositories and their Dependabot coverage.
  `tests/test_community_health.py::test_the_profile_gives_every_repository_its_dependabot_coverage`

## Known gaps (as found on 2026-12-09)

- **The profile page is never shown.** `jan-ru` is a personal account. GitHub renders `profile/README.md` from a
  `.github` repository only for organizations; a personal profile README comes from a public repository named
  `jan-ru/jan-ru`, which does not exist.
- **The issue templates may not be found.** GitHub's docs place default issue templates in `.github/ISSUE_TEMPLATE`;
  here they are at the root, `ISSUE_TEMPLATE/`. Not checked against a live repository.
- The bug template's runtime example names Python 3.12, and the PR template's sub-project example (`telco_v3`) is from
  one repository.
- The profile's tables are written by hand and drift from the repositories (they were last refreshed in #9).

## Out of scope

- Generating `SECURITY.md`: control-tower's github-config.
- Any repository's own community health files, and its private vulnerability reporting setting.
- `README.md` of this repository, which describes the repository rather than the account.
