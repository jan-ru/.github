---
status: Accepted
date: 2026-11-22
decision-makers: Jan-Ru Muller (sole maintainer)
---
# ADR-0001: A release is a tag that one shared workflow turns into a full release, and production runs only releases

- **Accepted:** 2026-11-22, in #1.
- **Applies to:** every repository of `jan-ru` that holds production software. Today those are `finance-tools`,
  `cap-tools`, `my-svelte-app` and, since 2026-12-18, `infra`, with the exception to part 7 under *Exceptions*.
- **Component:** `.github/workflows/release.yml` in this repository (still to be written), and the calling workflow
  in each repository.

## Context

The three repositories release in three different ways:

- **finance-tools:** pushing a tag starts `release-assets.yml`. It creates a GitHub pre-release from the changelog
  section and attaches `metrics.json`. A finance tag also starts `publish-images.yml`, which deploys.
- **my-svelte-app:** releases by hand, following its `RELEASING.md`. Vercel deploys every merge to `main`, so a
  release ships no code: it is "a dated, curated record".
- **cap-tools:** has no tags and no releases.

All releases that exist are marked as pre-releases. jan-ru/system-health shows release status from these releases
(its ADR-0007). Its metrics come from a workflow artifact on `main` for cap-tools and my-svelte-app, and from the
release assets for finance-tools.

Three ways of doing one thing drift further apart with every change. A release that is not what runs in production
names nothing in particular. And a pre-release that is deployed says, by GitHub's own definition, the opposite of
what it is.

## Decision

**A release is a CalVer tag on `main`, pushed by a person. One shared workflow in this repository turns it into a
full GitHub release. Production runs only releases.** Every repository holding production software follows this,
and states only what is specific to it.

### The parts of the decision

1. **Tag:** `YYYY.0M.0D`, the date the release was cut. A repository with more than one release train prefixes the
   train's tags (`edu-YYYY.0M.0D`, as in finance-tools' ADR-073). The tag is the version: there is no version number
   in a manifest to bump. The exception is a repository that publishes a library to a package registry. It uses
   SemVer, because people who depend on it need its compatibility promise, and this ADR is then amended for it.
2. **Changelog:** a `CHANGELOG.md` at the root (one per train, which the calling workflow names), in the
   [Keep a Changelog](https://keepachangelog.com) format. Every PR adds its entry under `## [Unreleased]`. A release
   PR (`release/<tag>`) renames that heading to `## [<tag>] — YYYY-MM-DD` and curates it, together with whatever
   else the repository refreshes at a release. The tag is pushed on that PR's merge commit.
3. **Trigger:** a person pushes the tag. Nothing else starts a release. Everything after the tag needs no judgement,
   so it runs without a person.
4. **Guard:** the shared workflow refuses the tag unless both of these hold. A refused tag gets no release, and the
   run fails with the reason:
   - the tagged commit is reachable from `main`;
   - the commit is the merge of a pull request whose head passed every required check of the `main` ruleset.

   This only means "green" when the ruleset requires a PR, requires the gate checks, and requires the branch to be
   up to date with `main` before merging (`strict_required_status_checks_policy`). With all three, a squash commit's
   content is exactly what the checks ran on. So every repository's `main` ruleset requires all three. The guard
   reads the PR's checks rather than running the gates again at the tag, so it adds no CI run.
5. **Release:** created as a full release, never a pre-release. Its notes are the changelog section of the tag. The
   workflow refuses a tag whose section is missing or empty. Only one release per repository can carry GitHub's
   "Latest" label, so a repository with trains names the train that holds it (finance-tools: the finance train). The
   other trains are created with `--latest=false`.
6. **Assets:** the calling repository builds its assets in its own job and hands them over as one workflow artifact,
   `release-assets`. It must contain `metrics.json` in jan-ru/system-health's format (its ADR-0003), measured at the
   tag. The shared workflow refuses to create a release without it, because system-health flags every release
   without one once the first one carries it (its ADR-0007). A measurement that fails does not block the release:
   it is recorded in `metrics.json` as a failed gate, and what was not measured is omitted, as ADR-0003 says.
7. **Production:** a repository deploys production only from a release, in a job of its calling workflow that runs
   after the release is created. Nothing deploys production on a push to `main`. Previews of pull requests are not
   production and are unaffected. Rolling back is deploying an earlier release again, by hand (`workflow_dispatch`
   naming the tag). A failed deploy is re-run, not re-released.
8. **Observation:** jan-ru/system-health reads every repository with `kind = "release"`. It then describes what was
   released, which after part 7 is what runs.
9. **Where it lives:** the reusable workflow (`on: workflow_call`) is in this repository, at
   `.github/workflows/release.yml`. It is not in system-health, which only observes (its ADR-0001). Callers pin it by
   commit SHA, and Dependabot's `github-actions` ecosystem moves the pin, so each repository adopts a change in its
   own PR.
10. **Visibility:** this repository is **public**. GitHub does not let a public repository (my-svelte-app) call a
    reusable workflow from a private one. A private repository can be shared only with other private repositories
    ([GitHub Docs](https://docs.github.com/actions/creating-actions/sharing-actions-and-workflows-from-your-private-repository)).
    This repository holds only issue and PR templates and this workflow, and no secrets. Secrets stay in each
    calling repository and are passed explicitly.

### Exceptions

- **infra deploys by hand (part 7), amended 2026-12-18.** infra's production is servers, not an app: its Deploy
  workflow creates and changes the shared Hetzner host and Rivet's control plane, and also destroys them. A deploy
  there is a decision a person makes, so it is not a job that runs after every release. What part 7 is for still
  holds: infra's Deploy workflow runs only by hand from a tag that has a published release and refuses any other ref,
  and its `production` environment accepts only CalVer tags. So production is always a release, a rollback is a run
  from an earlier release's tag, and nothing deploys on a push to `main`. Parts 1 to 6 apply unchanged.

### The shape of a calling workflow

```yaml
on:
  push:
    tags: ["20[0-9][0-9].[0-9][0-9].[0-9][0-9]"]
jobs:
  assets:          # this repository's own: measures at the tag, uploads `release-assets`
  release:
    needs: assets
    uses: jan-ru/.github/.github/workflows/release.yml@<sha>
    with: { changelog: CHANGELOG.md, latest: true }
    permissions: { contents: write }
  deploy:          # this repository's own: production, from the release just created
    needs: release
```

## Alternatives ruled out

- **Releasing by hand in every repository** (my-svelte-app today). The steps after the tag need no judgement, and
  repeating them by hand is where they drift and get skipped.
- **A copy of one release workflow in each repository.** It starts as one way and becomes three with the first fix
  that reaches only one copy.
- **Deploying every merge to `main`, with releases as labels.** Production is then ahead of every release, so the
  release notes and the metrics describe something that is not running. It also means two ways of working.
- **Pre-releases.** By GitHub's definition a pre-release is not ready for production, which is false for a release
  that is deployed.
- **Running the gates again at the tag.** It costs a full CI run per release, to prove what the ruleset already
  proved for that same content.
- **The workflow in system-health.** It would turn the observer into an actor (system-health ADR-0001).
- **This repository private, shared with the private repositories only.** my-svelte-app could not use it, and there
  would be two ways again.

## Consequences

- **This repository** becomes public, and gets the shared workflow, its own tests, and Dependabot for the callers
  to follow.
- **cap-tools** gets a root `CHANGELOG.md`, a `main` ruleset (PR, its gate checks, up to date), and a calling
  workflow whose `assets` job is its present `metrics` job run at the tag. Its first release waits for a green
  `main`. It moves first, because it has nothing to migrate.
- **my-svelte-app** turns off Vercel's production deploys from Git and deploys from its `deploy` job instead. That
  needs a Vercel token as a secret. Its `RELEASING.md` ("a release does not ship code") and `docs/workflows.md` are
  rewritten.
- **finance-tools** moves `release-assets.yml` and `publish-images.yml` onto the shared workflow, keeping its two
  trains: the finance train holds "Latest", and the education train is created with `--latest=false`. Its ruleset
  adds the up-to-date requirement. With many PRs open, each merge then makes the others re-run their checks before
  they can merge. That is the price of the guard meaning "green". It moves last, because its workflow does the most.
- **infra** (amended 2026-12-18) gets a root `CHANGELOG.md`, its `release-assets.yml` (which ran after a release made
  by hand) becomes a calling workflow whose `assets` job hands over `metrics.json` and `sbom.cdx.json`, its `main`
  ruleset requires its type check too, and its Deploy workflow and `production` environment accept only released
  tags. Its first release, 2026.12.18, was made by hand before this and stays as it is.
- **system-health** switches cap-tools and my-svelte-app to `kind = "release"`. Between releases it shows the last
  release, not the latest push to `main`. That is the point, and its "commits since" column shows what is waiting.
- **Every release** from then on is a full release, so GitHub's "Latest" label and the releases page mean what they
  say. The existing pre-releases stay as they are, as history.
