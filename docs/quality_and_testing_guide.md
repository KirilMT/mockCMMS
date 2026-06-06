# Quality & Testing Audit Guide

A **reusable, generic guide** for auditing any part of the mockCMMS repository against its
code-quality and testing standards. Consult it whenever you want to verify that a module, app,
or change respects the conventions — and to know how to fix things when it does not.

> [!IMPORTANT]
> This is a **living methodology doc**, not a status report. Point-in-time test counts and
> completed-work logs are intentionally **not** kept here (they go stale) — the live state lives
> in CI, the coverage report, and GitHub Issues. Outstanding quality work is tracked on the
> [Project board](https://github.tesla.com/orgs/mntc-biw/projects/1) (label `roadmap`).

---

## 1. Scope

The standards apply to **every** Python file (`src/`, `apps/`, `scripts/`, `tests/`, plus root
`run.py` / `conftest.py`) and all frontend assets (`*.js`, `*.css`), templates, and config. No
exclusions — see `AGENTS.md` → "All-Python-Files Policy".

## 2. Quality gates (immutable thresholds)

| Gate                                                    | Threshold    | Enforced by                                                                 |
| :------------------------------------------------------ | :----------- | :-------------------------------------------------------------------------- |
| Backend coverage (total)                                | ≥ 85%        | `coverage report --fail-under=85` (CI + `validate_code.py` + `codecov.yml`) |
| Backend coverage (new/changed code)                     | ≥ 95%        | `diff-cover --fail-under=95` (CI + `validate_code.py` + `codecov.yml`)      |
| Frontend coverage (branches/functions/lines/statements) | ≥ 80%        | `jest` (`package.json`)                                                     |
| Lint / format / type / security                         | **0 issues** | ruff, flake8, black, isort, docformatter, mypy, bandit, djlint              |

80%/85%/95% are **floors**. If coverage drops, fix it by **adding tests**, never by lowering the
threshold or editing the immutable config (`pyproject.toml`, `jest.config.js`, CI workflows).

## 3. The audit loop (iterative, 5 steps)

Run this loop against whatever you are auditing until everything is green:

1. **Format** — `python scripts/format_code.py` (the only file-modifying step; run it first).
2. **Validate** — `python scripts/validate_code.py` (full lint + type + security + tests + coverage),
   or `--quick <files>` for a targeted, fast pass during iteration.
3. **Find gaps** — `pytest --cov=... --cov-report=term-missing` to see exact uncovered lines;
   read the report rather than guessing.
4. **Fix at the source** — write/repair tests (TDD: test first), or fix the code the test exposed.
   Never bypass a failure (no `|| true`, `continue-on-error`, suppressions, or threshold drops).
5. **Re-validate** — repeat 1–2 until the full suite passes.

## 4. Toolchain checklist

A file/area is "audit-clean" only when all of these pass:

- **Python:** `isort` → `black` → `docformatter` (strict order), `ruff`, `flake8`, `mypy`, `bandit`
- **Templates:** `djlint --check`
- **Backend tests:** `pytest` with coverage ≥ thresholds (unit / functional / integration / security / performance / reliability)
- **Frontend:** `eslint`, `jest` (≥80%), `playwright` (E2E + visual)
- **Docs/config:** `prettier --check`, `yamllint`, documentation date stamps (`doc_dates`)

## 5. Test organization

Backend tests live in `tests/backend/<category>/` (`unit/`, `functional/`, `integration/`,
`security/`, `performance/`, `reliability/`); each app keeps its own suite under
`apps/<app>/tests/`. Frontend tests live in `tests/frontend/` (`unit/` Jest, `e2e/` Playwright).
See `tests/README.md` for the full strategy. Search for an existing test before writing a new one.

## 6. Fixing common failures

| Symptom                            | Root-cause fix                                                                               |
| :--------------------------------- | :------------------------------------------------------------------------------------------- |
| Coverage below threshold           | Add targeted tests for the uncovered lines (use `term-missing`). Do **not** lower the floor. |
| Lint/format/type error             | Fix the code; re-run `format_code.py`. Configs are immutable.                                |
| Flaky visual snapshots (Win/Linux) | Use the Dockerized strategy — see `visual_testing_strategy.md` (tracked in issue #126).      |
| Failing test after a code change   | The test defines correct behavior — fix the code, unless requirements genuinely changed.     |

## 7. Open quality work (tracked in GitHub)

The remaining test-suite gaps are tracked as issues (preserve the original specs verbatim):

- **Planning performance tests** — issue [#123](https://github.tesla.com/mntc-biw/mockCMMS/issues/123)
- **Reporting security tests** — issue [#124](https://github.tesla.com/mntc-biw/mockCMMS/issues/124)
- **Reporting integration tests** — issue [#125](https://github.tesla.com/mntc-biw/mockCMMS/issues/125)
- **Dockerized visual regression** — issue [#126](https://github.tesla.com/mntc-biw/mockCMMS/issues/126)

## Appendix — App context notes

Useful background when auditing the modular apps:

- **Planning** (imported from WorkforceManager, fully integrated): legacy `Technician`/`TechnicianSkill`
  references were replaced with core `User`/`UserSkill`; legacy files (`extract_data.py`,
  `dashboard.py`, `data_processing.py`) are omitted from coverage.
- **Reporting** (rebuilt): report storage is database-driven (JSON column), with a unified
  Shift + Weekend rendering pipeline; the Incidents module was removed during the redesign.

---

_Updated June 6, 2026_
