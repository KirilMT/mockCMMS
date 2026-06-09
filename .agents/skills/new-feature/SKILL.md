---
name: new-feature
description: Use when scaffolding a new feature, adding a new modular app, or implementing a significant new capability.
---

# New Feature Workflow

## Use this skill when

- Adding a new feature to the core CMMS (`src/`)
- Creating a new modular app in `apps/`
- Implementing a significant new capability that spans multiple files

## Do not use this skill when

- Fixing a bug (see Skill: `bug-tracking`)
- Refactoring existing code without adding new functionality
- Making small, isolated changes to a single file

---

## Step 1: Plan Before Coding

1. **Analyze** — state your understanding of the requirement.
2. **Search for an existing issue** — if none, **create one now** (see `AGENTS.md` → "Issue-First Workflow").
3. **Claim the issue** — assign yourself, add to the [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1) board with **Status → In Progress**.
4. Outline the implementation plan with exact files.
5. **Check constraints** — review AGENTS.md boundaries (immutable config, import rules, etc.).
6. **Check for cross-branch file overlap (avoid future merge conflicts)** — before
   creating the branch, list the files the task will touch, paying extra attention
   to **shared, frequently-edited files** that many tasks touch (core/shared
   `src/` modules, services, shared configs, governance docs, agent skills, …).
   Check whether another **unmerged** branch / open PR already edits them:

   ```bash
   gh pr list --repo mntc-biw/mockCMMS --state open --limit 100 \
     --json number,headRefName,files \
     --jq '.[] | {number, headRefName, files: [.files[].path]}'
   ```

   If a file you plan to edit overlaps an unmerged branch:
   - **Branch off that branch** (stacked: `git checkout <other-branch>; git checkout -b <new>`), or
   - plan to **rebase** onto it / sequence the merges, so you do not create a guaranteed conflict.

   > ⚠️ **collab will NOT warn you about this.** Its locks are keyed on `file_path`,
   > are identity-scoped, and are **branch-agnostic** — a single author editing the
   > same file on two branches is invisible to it (you cannot lock yourself out).
   > Same-author cross-branch divergence is a **git** concern, not a lock concern.

7. **Create a feature branch** — `git checkout -b feat/issue-<N>-desc` (or `feat/<N>-desc` — the issue number `<N>` must be present).

> **Issue-First Rule:** If no GitHub Issue exists for this task, create it **before** writing any code. The issue number is used in the branch name and the commit message (`Closes #<N>`).

## Step 2: Write Tests First

Before implementing:

1. Search for existing tests: `findstr /S "def test_" tests\backend\*.py`
2. Run existing tests to establish baseline: `pytest tests/backend -q`
3. Write test stubs for the new functionality.
4. Tests should fail initially (red-green-refactor).

See Skill: `testing-workflow` for test placement and patterns.

## Step 3: Implement the Feature

### Core Feature (in `src/`)

| Component      | Location                            |
| -------------- | ----------------------------------- |
| Routes (API)   | `src/routes/api.py`                 |
| Routes (web)   | `src/routes/main.py`                |
| Business logic | `src/services/`                     |
| Templates      | `src/templates/`                    |
| Static assets  | `src/static/css/`, `src/static/js/` |
| Configuration  | `src/config/`                       |

### New Modular App (in `apps/`)

```
apps/<app_name>/
├── src/
│   ├── __init__.py
│   ├── app.py              # Flask factory
│   ├── routes/
│   │   └── <app_name>.py   # Blueprint
│   ├── services/           # Business logic
│   ├── templates/
│   └── static/
│       ├── css/
│       └── js/
├── docs/
│   └── <app_name>_concept_and_modular_architecture.md   # design/data-model (roadmap work → GitHub Issues + board)
├── tests/
├── config/
├── instance/
├── setup.py
└── README.md
```

**Critical rules for new apps:**

- Add toggle to `.env.example`: `<APP_NAME>_ENABLED=False`
- Register blueprint conditionally in `src/app.py` (check env var)
- **NEVER** import `apps/*` at module level in `src/` — use conditional imports inside functions
- Add app tests to `apps/<app_name>/tests/`
- Track app roadmap work as **GitHub Issues** (`roadmap` + `component: <app_name>` labels) under a dedicated **Milestone** on the [Project board](https://github.tesla.com/orgs/mntc-biw/projects/1) — see Skill: `roadmap-tracking` (do not create a `*_roadmap.md` file)
- Track app bugs as **GitHub Issues** with the `component: <app_name>` label (do not create a `*_bug_tracking.md` file)

### Separation of Concerns

- JavaScript → `.js` files only (no inline `<script>` or `onclick=""`)
- CSS → `.css` files only (no `style="..."`)
- HTML → `.html` templates only
- Use event listeners in JS, not inline handlers

## Step 4: Validate

```bash
python scripts/format_code.py      # Auto-fix formatting
python scripts/validate_code.py    # Full lint + test + coverage
```

Ensure coverage threshold is met with the new code.

### If You Added New Root-Level `.py` Files or Top-Level Packages

**Every** new Python file must be included in ALL validation tools. Update:

| Location                                             | What to update                                                  |
| ---------------------------------------------------- | --------------------------------------------------------------- |
| `scripts/validate_code.py` → `python_targets`        | Add file/dir to the default list                                |
| `scripts/validate_code.py` → `_cov_sources`          | Add `"--cov=<path>"` entry                                      |
| `scripts/validate_code.py` → `_FULL_TESTPATHS`       | Add test directory (if new test root)                           |
| `scripts/validate_code.py` → `_BACKEND_MAP`          | Add prefix → test dir mapping                                   |
| `scripts/format_code.py` → `format_python()` targets | Add file/dir to the list                                        |
| `.github/workflows/ci.yml`                           | Add to isort, black, docformatter, ruff, bandit, pytest `--cov` |

**Missing any of these causes 0% coverage → CI failure.**

## Step 5: Document

1. Update the feature's **GitHub Issue** (status, `status: partial`, board **Status**) and **close** it when done — see Skill: `roadmap-tracking`. Keep concept/architecture docs current for design changes.
2. Add/update docstrings for all public functions and classes
3. Create testing guide in `docs/` if the feature affects UI

## Step 6: Commit

Follow Skill: `commit-workflow`.

## Safety

- Always check if the feature touches protected files (see "Key Boundaries" in AGENTS.md).
- New code must include tests — coverage must not drop.
- CSRF tokens required on all new forms.
- No hardcoded values — use `.env` for configuration.

_Updated June 9, 2026_
