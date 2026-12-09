# Community health: the account's default security policy, issue and PR templates, and a profile page

- **Date:** 2026-12-09
- **Status:** in place, static files with no tests. Describes the code at `bed5ee2`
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

Nothing here is tested: `python -m pytest -q tests` in `tests.yml` covers no file of this feature. Each statement ends
in the tests that prove it.

- A repository with no `SECURITY.md` of its own shows this policy. `untested`
- A repository with no issue templates of its own offers the bug report and the feature request, labelled `bug` and
  `enhancement`. `untested`
- A repository with no PR template of its own fills new PRs with this one. `untested`
- `profile/README.md` lists the repositories and their Dependabot coverage. `untested`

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
