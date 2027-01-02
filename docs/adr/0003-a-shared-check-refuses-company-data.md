---
status: Accepted
date: 2027-01-02
decision-makers: Jan-Ru Muller (sole maintainer)
---
# ADR-0003: One shared check refuses company data in a repository

- **Accepted:** 2027-01-02.
- **Applies to:** every repository of `jan-ru` that works with company data.
- **Component:** `actions/company-data` in this repository, and each caller's `.company-data.toml`.

## Context

jan-ru/control-tower's ADR-0029 decides that company data lives in a data store per company, never in a repository.
Nothing enforces it in most repositories. gitleaks finds secrets, and an export, an audit file or a company's register
is not a secret to it. One repository has a check of its own, which does not recognise a register.

## Decision

1. **One composite action, here:** `actions/company-data`, a Python script without dependencies. Callers pin a full
   commit SHA (ADR-0002 part 2) and run it as a step inside a check they already require, so no ruleset changes.
2. **It recognises company data by its form, not by names:** a data file's extension, an audit file's root element, a
   register's structure, an IBAN's check number.
3. **What may stay is on the repository's own list,** `.company-data.toml`: the made-up companies, and each approved
   file by its path, the SHA-256 of its content and a reason. A changed file is looked at again. There are no patterns.
4. **A file that has to go but cannot yet is a temporary exception** that names the issue which ends it. It gives a
   warning on every run, so that it is not forgotten.
5. **Approving a file never approves a register in it.** Only made-up companies, or a temporary exception, let one pass.
6. **The output names the file, the line and the rule, never what was found.** A log can be public.
7. **When in doubt it fails:** a missing or invalid list, or files that cannot be read.

## Considered and not chosen

- **A secret list of real company names.** It finds only the companies on it, and a pull request from a fork or from
  Dependabot cannot read the secret.
- **A copy of the check in each repository.** ADR-0002 gives the reasons against copies.
- **gitleaks rules.** They match text, and cannot tell a register for a made-up company from a real one.

## Consequences

- A new data file needs an entry on the list in the same pull request, with a reason that a reviewer reads.
- Generated data files are listed one by one, and regenerating one means updating its SHA-256.
- A company's name in ordinary text is not found. Review stays needed.
- The check runs after the push. What it finds on a pull request has already left the machine, and is an incident.
