# Design decisions

Decisions that hold for every repository of `jan-ru`, and for what this repository shares with them. A decision
that concerns one repository is recorded in that repository.

One decision per ADR. A changed decision is a new ADR that supersedes the old one, which stays with its status set to
`Superseded by ADR-N`. Status is one of `Proposed`, `Accepted`, `Deprecated` or `Superseded by ADR-N`, and this table
lists every ADR with the same status as its file.

| ADR | Title | Status | File |
|---|---|---|---|
| ADR-0001 | A release is a tag that one shared workflow turns into a full release, and production runs only releases | Accepted | [0001-releases-from-one-shared-workflow.md](0001-releases-from-one-shared-workflow.md) |
| ADR-0002 | Scorecard and gitleaks run from shared actions in this repository | Accepted | [0002-shared-security-actions.md](0002-shared-security-actions.md) |
| ADR-0003 | One shared check refuses company data in a repository | Proposed | [0003-a-shared-check-refuses-company-data.md](0003-a-shared-check-refuses-company-data.md) |
