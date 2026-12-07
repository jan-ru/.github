---
status: Accepted
date: 2026-12-07
decision-makers: Jan-Ru Muller (sole maintainer)
---
# ADR-0002: Scorecard and gitleaks run from shared actions in this repository

- **Accepted:** 2026-12-07.
- **Applies to:** every repository of `jan-ru` that publishes a `metrics.json` for jan-ru/control-tower.
- **Component:** `actions/scorecard` and `actions/gitleaks` in this repository, and the jobs that call them.
- **Changes** one rule of jan-ru/control-tower's ADR-0009 and ADR-0011: "each repository runs its own copy". Everything
  else they decide stays.

## Context

control-tower's ADR-0009 (Scorecard) and ADR-0011 (gitleaks) have each repository run the tool itself: a pinned
release checked against its SHA-256, the same commands, the same output. finance-tools, cap-tools and my-svelte-app
each hold a copy of those steps. ADR-0011 kept copies because the steps were short, and said a shared version could
replace them if they drifted.

businessglossary is the fourth repository to need them. Four copies means four places to bump a version and hash,
and four chances for the commands to drift apart. jan-ru is a personal account, so GitHub cannot add a workflow to
every repository on its own: each repository has to call something. A few lines that call one shared definition cost
no more than a copy.

## Decision

1. **Two composite actions, here:** `actions/scorecard` and `actions/gitleaks`. They install the pinned release,
   check it against its SHA-256, and run the commands ADR-0009 and ADR-0011 decide:
   - Scorecard in default mode, with no checkout. Its result is shaped by `shape.jq` into ADR-0005's object and
     given as the outputs `result` and `file`.
   - gitleaks with `scan: tree`, which counts the findings in a directory and returns them as the output `count`. It
     never fails on a finding.
   - gitleaks with `scan: commits`, which checks a pull request's own commits. It first checks that both are in the
     checkout, and fails on any finding.
   - Both modes are redacted, and no report is kept.
2. **Callers pin a full commit SHA**, `jan-ru/.github/actions/<name>@<sha>`. A change here reaches a repository only
   when that repository moves its pin.
3. **Versions change here, once.** A new version and its hash are one pull request in this repository. Callers then
   move their pins.
4. **Composite actions, not a reusable workflow.** The pull request check has to run inside each repository's own
   required check (ADR-0011), which a reusable workflow, being a separate job, cannot. An action is a step, so it can.
5. **What stays in each repository:**
   - its `.gitleaks.toml`;
   - the job that calls each action, with the permissions Scorecard needs (`contents`, `actions`, `checks`,
     `issues`, `pull-requests`, `statuses`, `security-events`, each `read`);
   - writing the results into its `metrics.json`.

## Consequences

- businessglossary is the first caller. finance-tools, cap-tools and my-svelte-app move over one pull request each,
  when convenient. Until then their copies and the shared actions run the same versions and give the same results.
- The actions' logic is tested here: `shape.jq` against raw Scorecard results, and the gitleaks scan step against a
  stand-in `gitleaks`. actionlint checks workflows, not `action.yml` files, so it doesn't cover them.
- A repository that is not listed in control-tower can use the actions too, for the pull request check alone.
