# paperfetch-oa

Open-access-only Python CLI for searching PubMed and fetching legal open-access full text from a DOI or title. See `README.md` for installation, usage, and the resolver ladder.

## Repo map

| Path | Purpose |
|---|---|
| `papers/cli.py` | CLI entry point (`papers get`, `papers search`, `papers status`) and OA resolver ladder |
| `papers/pubmed.py` | PubMed citation and abstract search via NCBI E-utilities |
| `papers/*.py` | Individual OA resolvers, PDF download/SSRF guard, text/section extraction, and cache helpers |
| `tests/` | Offline `pytest` suite (fixtures in `tests/fixtures/`) and privacy hygiene gate |
| `docs/pipeline.workflow.json` | Machine-readable workflow spec for `papers get` |
| `pyproject.toml` | Package metadata and `papers` console script entry point |

## Maintenance notes

- **OA-only scope:** Only public, unauthenticated open-access sources belong in this repository. Never add paywall bypasses, institutional login/proxy code, or credentials.
- **Docs stay in sync with code:** Whenever the resolver ladder, CLI subcommands, or environment variables change in `papers/`, update `README.md` and `docs/pipeline.workflow.json` in the same PR.
- **Tests:** Run `python -m pytest -q` (offline only, no network or API keys required).
