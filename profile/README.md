# Jan-Ru Muller

Software engineer working on financial analytics, SAP/UI5, and data tooling.

## Repositories

| Repo | Purpose | Stack |
|---|---|---|
| [finance-tools](https://github.com/jan-ru/finance-tools) | Financial data tooling monorepo (fintran, B2T, fpa, excel2budget, caseware, a-bos, …) | Python, TypeScript, DuckDB |
| [cap-tools](https://github.com/jan-ru/cap-tools) | SAP CAP/UI5 tools monorepo (cap_aas, cap_cds_fiori, cap_oclif_keycloack, duck_ui5, …) | TypeScript, SAP CAP, UI5 |
| [my-svelte-app](https://github.com/jan-ru/my-svelte-app) | Svelte application | TypeScript, SvelteKit |
| [a-bos-effect](https://github.com/jan-ru/a-bos-effect) | a-bos in TypeScript: its HTTP API, `abos serve` and a Cloudflare Worker | TypeScript, Effect, Cloudflare |
| [businessglossary](https://github.com/jan-ru/businessglossary) | Business glossary: a research plan, and the term tables finance-tools renders | Python |
| [control-tower](https://github.com/jan-ru/control-tower) | Cross-repo quality, security and performance indicators, and the repositories' settings as code | Python, TypeScript |
| [infra](https://github.com/jan-ru/infra) | Shared infrastructure as code: the Hetzner host, its Docker swarm and the Rivet control plane | TypeScript, Effect, Alchemy |
| [design-tokens](https://github.com/jan-ru/design-tokens) | The SAP Horizon design tokens and their renderers, released for the other repositories | Python |
| [phd-research](https://github.com/jan-ru/phd-research) | PhD research monorepo (lss_greenbelt, yr2_website, biblatex2qmd) | TeX, Python |
| [syncdb](https://github.com/jan-ru/syncdb) | Database sync tooling | Python |
| [.github](https://github.com/jan-ru/.github) | The shared release workflow, the security actions and the default community health files | GitHub Actions, Python |

## Dependabot coverage

| Repo | npm | Python | Docker | GitHub Actions | Schedule |
|---|:---:|:---:|:---:|:---:|---|
| [finance-tools](https://github.com/jan-ru/finance-tools) | `/` | uv `/` | 9 images | ✓ | 1st |
| [cap-tools](https://github.com/jan-ru/cap-tools) | `/` | pip `duck_ui5/` | | `jan-ru/.github` only | 1st and 15th |
| [my-svelte-app](https://github.com/jan-ru/my-svelte-app) | `/` | | | ✓ | 1st and 15th |
| [businessglossary](https://github.com/jan-ru/businessglossary) | | uv `/` | | ✓ | weekly, Monday |
| [phd-research](https://github.com/jan-ru/phd-research) | | pip `biblatex2qmd/` | | | weekly, Monday |
| [syncdb](https://github.com/jan-ru/syncdb) | | pip `/` | | | weekly, Monday |
| [a-bos-effect](https://github.com/jan-ru/a-bos-effect) | | | | ✓ | weekly, Monday |
| [infra](https://github.com/jan-ru/infra) | | | | ✓ | weekly, Monday |
| [design-tokens](https://github.com/jan-ru/design-tokens) | | uv `/` | | ✓ | weekly, Monday |
| [.github](https://github.com/jan-ru/.github) | | pip `tests/` | | ✓ | weekly |

control-tower has no Dependabot configuration yet.
