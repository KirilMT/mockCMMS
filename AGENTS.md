# AGENTS.md — mockCMMS

> Single source of truth for all AI coding assistants (Antigravity, Gemini CLI, Claude Code, GitHub Copilot, Jules).
> Tool-specific overrides live in `CLAUDE.md`, `.github/copilot-instructions.md`.
> Workflow-heavy procedures live in `.agents/skills/`.

---

## CRITICAL ENVIRONMENT RULE - SHELL COMPATIBILITY (Permanent)

Never assume the shell. Detect the active terminal shell first, then use only shell-native syntax for all commands.

Mandatory behavior:

1. At the beginning of every new session, run environment detection for the current shell.
2. After detection, use only commands compatible with that shell.
3. Do not mix shell syntaxes in a single command.
4. If complex logic is needed, write a shell-native script (`.ps1` for PowerShell, `.sh` for bash/zsh).
5. This rule has highest priority.

PowerShell patterns:

```powershell
Write-Host "=== ENVIRONMENT DETECTION ===" -ForegroundColor Green
$PSVersionTable
Get-Command git
Get-Content <file> -TotalCount 300
Get-Content <file> -Tail 50
(Get-Content <file> | Measure-Object -Line).Lines
Get-Content <file> | Select-String -Pattern "..."
```

Bash/zsh patterns:

```bash
echo "=== ENVIRONMENT DETECTION ==="
echo "$SHELL"
git --version
head -n 300 <file>
tail -n 50 <file>
wc -l <file>
grep -n "..." <file>
```

Before outputting any terminal command, internally verify it is compatible with the detected shell (or is plain `git`). If unsure, run detection again and use shell-native file-reading/search patterns.

**AI / Cursor agent tool shells and `.venv`:** Agent-driven terminal runs (tooling shells) often **do not** inherit your IDE's "activate venv on new terminal" behavior. Do not assume `python`, `pip`, or `collab` on `PATH` point at this repo's `.venv` (`VIRTUAL_ENV` may be unset). For mockCMMS, prefer explicit venv paths on Windows:

- Python: `.\.venv\Scripts\python.exe`
- Collab CLI: `.\.venv\Scripts\collab.exe` (lock checks, daemon, dashboard)
- Or run `.\.venv\Scripts\Activate.ps1` first, then use `python`, `pip`, and `collab` as usual.

On macOS/Linux after activation, use `.venv/bin/collab` when `collab` is not on `PATH`.

---

## Project Overview

mockCMMS is a **Computerized Maintenance Management System** — a Flask web app for tracking maintenance orders, assets, and users. It uses a modular monorepo architecture: core CMMS in `src/`, optional apps in `apps/`.

**Login:** `admin` / `admin123` (source: `test_data/dummy_data.json`)

---

## Stack

| Layer             | Technology                                     | Version             |
| ----------------- | ---------------------------------------------- | ------------------- |
| Language          | Python                                         | 3.12 (target ≥3.10) |
| Framework         | Flask, SQLAlchemy, Jinja2                      | —                   |
| Frontend          | Vanilla JS (ES6+), CSS3                        | —                   |
| Database          | SQLite (dev), PostgreSQL (prod-ready)          | —                   |
| Python Linting    | Ruff, Flake8, Mypy, Pylint                     | —                   |
| Python Formatting | isort → Black → docformatter (strict order)    | —                   |
| JS Linting        | ESLint 9                                       | —                   |
| JS/CSS Formatting | Prettier, Stylelint                            | —                   |
| Backend Tests     | Pytest (coverage ≥85%)                         | —                   |
| Frontend Tests    | Jest 30 (coverage ≥80%), Playwright (E2E)      | —                   |
| Package Managers  | pip (`requirements.txt`), npm (`package.json`) | —                   |

---

## Repository Structure

```
mockCMMS/
├── src/                        # Core CMMS application
│   ├── app.py                  # Flask factory (entry point for config)
│   ├── routes/                 # API (api.py) and web routes (main.py)
│   ├── services/               # Business logic (db_utils.py, db_seeding.py)
│   ├── static/                 # CSS, JS, images
│   ├── templates/              # Jinja2 templates
│   └── config/                 # App configuration
├── apps/                       # Modular extensions (each is a Flask blueprint)
│   ├── planning/               # Skill-based technician task assignment
│   └── reporting/              # Report generation (PDF, Markdown)
├── scripts/hooks/              # Git hooks for lock lifecycle + validation chaining
├── tests/
│   ├── backend/                # Pytest: unit/, functional/, integration/,
│   │                           #         security/, performance/, reliability/
│   └── frontend/               # Jest unit tests + Playwright E2E
├── scripts/                    # Automation (see Key Scripts below)
├── docs/                       # Project documentation
├── test_data/                  # Fixtures, dummy_data.json
├── run.py                      # Application entry point
├── pyproject.toml              # Python tooling config (pytest, ruff, black, mypy)
├── package.json                # JS tooling config (jest, eslint, prettier)
├── .env                        # Environment config (PLANNING_ENABLED, REPORTING_ENABLED)
└── .pre-commit-config.yaml     # Pre-commit hooks
```

---

## Setup

```powershell
# Windows (PowerShell)
.\scripts\setup.ps1        # Production dependencies + venv
.\scripts\setup-dev.ps1    # Dev dependencies (testing, linting)
python run.py              # Start the server
```

```bash
# macOS / Linux
bash scripts/setup.sh      # Production dependencies + venv
bash scripts/setup-dev.sh  # Dev dependencies (testing, linting)
python run.py              # Start the server
```

The `.ps1` (Windows) and `.sh` (Linux/macOS) setup scripts are functional
mirrors. The `.sh` scripts run fully non-interactively under CI / AI agents
(detected via `CI` / `GITHUB_ACTIONS` / `CURSOR_AGENT`), so RoboDev and CI never
block on prompts.

**Collab file locking:** `collab-runtime==0.8.1` in `requirements-dev.txt` (installed by
`setup-dev.ps1` / `setup-dev.sh`). Never install the bare `collab` PyPI package — it is an
unrelated project with no CLI. See README → "Collab runtime (file locking)" for commands,
hooks, and verification.

**Modular apps** — toggle in `.env`:

```dotenv
PLANNING_ENABLED=True    # apps/planning
REPORTING_ENABLED=True   # apps/reporting
```

---

## Key Scripts

| Script                             | Purpose                                                        | Usage                                                  |
| ---------------------------------- | -------------------------------------------------------------- | ------------------------------------------------------ |
| `scripts/format_code.py`           | Auto-fix all formatting (isort, black, docformatter, prettier) | `python scripts/format_code.py`                        |
| `scripts/validate_code.py`         | Full CI simulation (lint, test, coverage)                      | `python scripts/validate_code.py`                      |
| `scripts/validate_code.py --quick` | Fast mode: honors `.env`, targeted tests, skips slow checks    | `python scripts/validate_code.py --quick`              |
| `scripts/validate_code.py <files>` | Targeted Mode: Validates only specific staged files (fast)     | `python scripts/validate_code.py src/app.py`           |
| `scripts/generate_tests.py`        | Generate test stubs for new modules                            | `python scripts/generate_tests.py src/services/foo.py` |

---

## Testing

### Commands

```bash
# Backend
pytest tests/backend                           # Run all backend tests
pytest --cov=src --cov=apps --cov=scripts \
  --cov=run.py \
  --cov=conftest.py tests/backend             # With comprehensive coverage

# Frontend
npm test                                        # Jest unit tests
npm run test:coverage                           # Jest with coverage
npm run test:e2e                                # Playwright E2E

# Full validation (total health check)
python scripts/validate_code.py                 # Full suite: lint + test + coverage

# Targeted validation (automatic via pre-commit)
python scripts/validate_code.py --quick <files> # Rapid check for staged files
```

### Coverage Thresholds (IMMUTABLE)

- **Backend (pytest):** ≥85% total (`ci.yml` + `validate_code.py` Step 10 via `coverage report --fail-under=85` + `codecov.yml` project status)
- **Backend (diff-cover):** ≥95% on new/changed code (`ci.yml` + `validate_code.py` Step 11 + `codecov.yml` patch status)
- **Frontend (jest):** ≥80% branches, functions, lines, statements (`package.json`)
- 80% is the **floor**. If coverage drops even to 79.9%, it is a failure.
- Fix by adding tests, not by lowering thresholds.

### All-Python-Files Policy (STRICT)

**Every** Python file in the repository must be linted, formatted, type-checked, tested, and covered. No exclusions. This applies to:

- `src/`, `apps/`, `tests/`, `scripts/`
- Root-level files: `run.py`, `conftest.py`

**When adding a new root-level `.py` file or top-level package**, you must update these locations:

| Location                                             | What to update                                                  |
| ---------------------------------------------------- | --------------------------------------------------------------- |
| `scripts/validate_code.py` → `python_targets`        | Add file/dir to the default list                                |
| `scripts/validate_code.py` → `_cov_sources`          | Add `"--cov=<path>"` entry                                      |
| `scripts/validate_code.py` → `_FULL_TESTPATHS`       | Add test directory (if new test root)                           |
| `scripts/validate_code.py` → `_BACKEND_MAP`          | Add prefix → test dir mapping                                   |
| `scripts/format_code.py` → `format_python()` targets | Add file/dir to the list                                        |
| `.github/workflows/ci.yml`                           | Add to isort, black, docformatter, ruff, bandit, pytest `--cov` |

Missing any of these causes 0% coverage → false failure.

### Test Organization

Tests live in `tests/backend/` organized by category: `unit/`, `functional/`, `integration/`, `security/`, `performance/`, `reliability/`. See `tests/README.md`.

### Test-Driven Development

1. Write/update tests **before** implementing code.
2. Run tests before AND after changes.
3. If a test fails after a code change: fix the **code** (tests define correct behavior), unless requirements genuinely changed.
4. Search for existing tests before creating new ones to avoid duplicates.

---

## Code Conventions

### Architecture

- **NEVER import `apps/*` at module level in `src/`.** Use conditional imports inside functions to avoid `UnboundExecutionError`.
- Separation of concerns: JS in `.js`, CSS in `.css`, HTML in `.html`. No inline styles, scripts, or event handlers.
- SOLID, DRY, KISS. No over-engineering.
- Comments explain **why**, not what. Never reference bug/issue numbers in comments.
- All public functions/classes must have docstrings.
- No hardcoded secrets — use `.env`.

### Formatting (STRICT ORDER for Python)

1. `isort` — sort imports
2. `black` — format code
3. `docformatter` — format docstrings

Or just run: `python scripts/format_code.py`

### Error Handling

- No silent failures. Catch, log, and handle errors.
- CSRF tokens required on all forms — check templates before modifying.

---

## Key Boundaries (DO NOT TOUCH)

| Item                                                                                                    | Rule                                                                                                                          |
| ------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `tests/frontend/e2e/__screenshots__/`                                                                   | **SACRED.** Never update unless you intentionally modified UI/CSS. Failing visual tests = bug in code, not in screenshots.    |
| `pyproject.toml`, `jest.config.js`, `playwright.config.js`, `pytest.ini`, `.flake8`, `eslint.config.js` | **IMMUTABLE.** Never modify to make tests pass. Fix the code, not the config.                                                 |
| `.github/workflows/`                                                                                    | **IMMUTABLE.** Never modify CI to skip failing checks.                                                                        |
| Bug tracking (GitHub Issues on `mntc-biw/mockCMMS`)                                                     | **ASK user** before filing bugs. All bugs live in GitHub Issues — the old `*bug_tracking.md` files were migrated and removed. |
| `test_data/dummy_data.json`                                                                             | Seed data source. Do not remove or restructure without approval.                                                              |

---

## Documentation Structure (Modular)

- **Roadmap / planned work:** **GitHub Issues** (label `roadmap`), grouped by **Milestone** (one per app/track) and visualised on the **Project board** [`mockCMMS Roadmap`](https://github.tesla.com/orgs/mntc-biw/projects/1) (source of truth). See Skill: `roadmap-tracking`.
- **Bug tracking:** **GitHub Issues** on [`mntc-biw/mockCMMS`](https://github.tesla.com/mntc-biw/mockCMMS/issues) (source of truth). Scope with `component:*` labels. See Skill: `bug-tracking`.
- **App architecture / design:** `docs/<App> app/*_concept_and_modular_architecture.md` (concept + data model) and `apps/planning/docs/roadmap/` phase docs.
- **Roadmap history:** the legacy `*_roadmap.md` files were migrated to GitHub Issues on June 4, 2026 and removed; each issue body preserves the full original entry verbatim, and the planned-app acceptance criteria live in the milestone descriptions.
- **Bug history:** migrated to GitHub Issues on June 4, 2026; the legacy `*bug_tracking.md` files were removed (full history lives in the issues, which record each original Bug ID).
- Documentation must be clean, current, and concise. Remove outdated content.

### Living Document Rules

- Track roadmap progress in **GitHub Issues + the Project board**, not in Markdown — see Skill: `roadmap-tracking`.
- Mark roadmap/bug work complete by **closing** the issue — never delete historical entries (closed issues are the history).
- Before adding new items, search existing issues to avoid duplicates.
- Update issue labels, board **Status**, and `status: partial` as progress changes.
- Keep concept/architecture docs and planning phase docs current when design decisions change.

---

## Git & Commit Standards

- **Conventional Commits:** `type(scope): description` (e.g., `fix(ui): resolve overflow in MO modal`)
- **Pull Request Titles:** Must strictly follow Conventional Commits (e.g., `feat(ui): ...`). Using the `--fill` flag with `gh pr create` often defaults to the raw branch name, breaking the `Validate PR Title` CI check. Always manually specify `--title "type(scope): msg"`.
- **Feature branches:** Never commit to `main`. Use `type/feature-name`.
- **New branches (no upstream):** push first, then open the PR — `git push -u origin HEAD` then `gh pr create --title "type(scope): msg" --body "..."`. Do **not** rely on `gh pr create` to push: it only pushes via an interactive prompt (which AI agents / CI cannot answer), and `--head` disables pushing — so it fails on an unpushed branch. Always open the PR immediately after the push so no orphan branch is left.
- **Tracked branches:** Use `git push` normally (then `gh pr create` only if no PR exists yet).
- **Multiple remotes:** be explicit — `git push -u origin HEAD` and `gh pr create --repo <owner>/<repo> ...`.
- **Pre-commit hooks** are enabled: Unified validation (format + lint + targeted tests).

> For the full commit workflow procedure, see **Skill: `commit-workflow`**.

---

## Issue-First Workflow (MANDATORY — every task must trace to a GitHub Issue)

**No code shall be written without a corresponding GitHub Issue.** This is the single source of truth for what is being done, who is doing it, and where it stands.

### When you receive a task request (direct chat, not from an existing Issue)

1. **Understand the task** — restate it to the user to confirm scope.
2. **Search existing issues** — `gh issue list --repo mntc-biw/mockCMMS --search "<keywords>" --state all`. If a match exists, use it.
3. **If no issue exists → create one NOW**, before touching any code:
   - Title: concise, action-oriented (e.g., `chore: bump collab-runtime to 0.7.0`)
   - Body: brief description of what is being done and why
   - Labels: `enhancement` (or `bug` for defects) + `priority:*` + `component:*`
   - Assignee: the developer responsible for the task
   - Project: add to [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1)
   - Board **Status**: set to `In Progress`
4. **Branch naming** — recommended: `feat/issue-<N>-desc` (features) or `fix/issue-<N>-desc` (bugs). Other patterns are acceptable (`feat/<N>-desc`, `feature/<N>-description`) as long as the issue number `<N>` appears in the branch name.
5. **Commit messages** — include `Closes #<N>` or `Fixes #<N>` in the body so the issue auto-closes on merge.

### When NOT to create an issue

- The task is explicitly linked to an existing issue the user referenced
- The user says "no issue needed" (rare — default is to create one)

> For bugs discovered during work, the user-confirmation step in Skill: `bug-tracking` gates issue creation — but once confirmed, the issue **must** be created before any fix code is written.

---

## Agent Behavior Rules

### Autonomy

- Operate autonomously until the final `git commit`. The user should be able to leave for 20+ minutes and return to completed work.
- Only `git commit` and `git push` require user approval.
- Never pause for "Should I proceed?" during lint/format/test loops.

**SafeToAutoRun Authorization:**
All standard operations MUST be auto-approved:

| Category       | Commands                                                                              |
| -------------- | ------------------------------------------------------------------------------------- |
| **Python**     | `python`, `pytest`, `pip`, `ruff`, `black`, `isort`, `mypy`, `docformatter`, `bandit` |
| **Node.js**    | `npm`, `npx`, `node`, `prettier`, `eslint`, `jest`, `playwright`                      |
| **Shell**      | `Get-Content`, `Select-String`, `Remove-Item`, `Copy-Item`, `findstr`, `dir`          |
| **Git (read)** | `git status`, `git diff`, `git log`, `git branch`, `git show`                         |
| **Complex**    | Pipes (`\|`), redirections (`>`), chaining (`;`) — all auto-run                       |

### Decision Making

- Verify things yourself before asking the user.
- Ask only when genuinely blocked: missing requirements, design decisions, user preferences.
- If validation fails, self-correct up to 3 attempts before reporting to the user.
- **When unsure what to do next:** Run tests first. If tests pass, audit code quality. If quality is good, look at the roadmap for the next task.

### Root-Cause Resolution (No Bypassing) — applies to every skill

- **ALWAYS research the official online documentation.** When anything is unclear, or a tool, library, integration, or check behaves unexpectedly, read its **official documentation first** to understand the actual mechanism, then act on that. The overwhelming majority of "stuck" situations are solved simply by consulting the official docs. This research step is mandatory in every skill workflow — never guess or improvise around the docs.
- **Never bypass a failure — this is not acceptable.** Ignoring, omitting, skipping, disabling, or working around a failing test, lint rule, check, or CI step is forbidden. This includes adding `|| true` / `continue-on-error` / blanket suppressions, lowering thresholds, or editing generated/build artifacts to silence the signal. Stop bypassing: a failure is a signal — find the root cause and apply a robust fix at the source.
- **Do not create new or throwaway files to sidestep a problem.** Repeatedly spawning new files to dodge an error is forbidden. Fixing the real file or config is almost always correct — find the root cause and fix that instead.

### Background Command Monitoring

For long-running commands, monitor until completion — never prompt "still running?":

| Command                    | Expected Duration |
| -------------------------- | ----------------- |
| `validate_code.py --quick` | ~5 min            |
| `validate_code.py` (full)  | ~15-20 min        |
| `pytest tests/backend`     | ~5 min            |
| `npm run test:e2e`         | ~5 min            |

Use `command_status` with `WaitDurationSeconds=300` and keep polling until DONE.

### Browser Verification

When verifying UI changes:

1. **Check server** — verify `python run.py` is running before using a browser tool/subagent.
2. **Demonstrate** ALL implemented/changed features via browser.
3. **Login:** `admin` / `admin123`
4. **Evidence accuracy** — describe ONLY what's visible in screenshots. Trust the screenshot over assumptions. Zero tolerance for hallucination.

### Artifact Management

- **One artifact per type per task:** ONE implementation plan, ONE task list, ONE walkthrough.
- **Update, don't recreate** — always update existing artifacts.
- **Never delete completed work** in artifacts.
- Use `task.md`, `implementation_plan.md`, `walkthrough.md` naming.

### Debug Log Rules

- Location: `logs/` directory (create if missing).
- Extension: `.log` only.
- Naming: `debug_<context>_<timestamp>.log`
- **Cleanup:** Delete log files after reading content.

### File Locking Protocol

This repository uses an installed `collab` runtime for collaborative file locking. **Before editing any file**, agents must follow this protocol:

1. **Identify all files** the task requires — source, tests, docs, config — before touching anything.
2. **Check lock status (AI agents: mandatory every time before edits):** run lock checks before edits. When the venv is not activated, use `.\.venv\Scripts\collab.exe active` (Windows) or `.venv/bin/collab active` (POSIX). With an activated venv, `collab active` is fine. Optional targeted check: `collab status path/to/file.py` (same executable path rules).

- Devs may also see automatic warning popups when opening a file already being edited by another dev.
- AI agents must **not** rely on popup warnings and must always run an explicit lock command.

3. **Decision gate:**

- Unlocked → proceed with edits (lock acquisition is automatic when editing starts).
- Locked by the **current developer** (the dev using this agent) → proceed.
- Locked by **another developer** → **STOP**. Report which files are blocked and by whom. Do not edit. Ask the user how to proceed.

4. **Do not require manual lock commands** as part of normal workflow; acquisition/release is automatic via watcher/daemon behavior.

> **ABSOLUTE RULE FOR AI AGENTS:** Force-releasing another developer's lock is forbidden under all circumstances. Do not do it.

See **Skill: `file-locking`** for the complete workflow and CLI reference.

### Background Process Monitoring (Daemon)

When working with long-running background tasks, specifically the collaborative daemon, observe these rules:

- **Daemon Startup Handshake:** Always wait for PID polling to complete. `daemon-start` may report success only after the child writes its metadata to the configured pid file (`COLLAB_PID_FILE` when set).
- **PID Source of Truth:** Never trust `proc.pid` from `subprocess.Popen` for the collab daemon on Windows. Use `LockClient._read_pid()` (or parse the configured pid metadata file) to find the real child process.
- **Verification:** Always run `python scripts/validate_code.py` (Full Mode) before pushing or finishing a major task to ensure global repository health.

### File Safety

- **NEVER** use `git checkout` or `git restore` to fix corrupted files — uncommitted work will be lost.
- Make small, targeted edits. For large files (>1000 lines), split into modules first.
- Never create temporary files in the project directory — use artifacts or `/tmp/`.

### Parallel & Concurrent Work

- **One writer per working tree.** Two tasks editing, formatting, committing, or running `validate_code.py` in the **same** checkout cause silent overwrites and Git index races. Additional chats on a tree must be read-only or serialized.
- For **2+ simultaneous tasks**, give each its own **Git worktree** (own files, branch, `.venv`, `.env`, and `FLASK_RUN_PORT`). Use Cursor-native worktrees (Agents Window, or `/worktree` in the Editor Window) — per-worktree setup is wired in `.cursor/worktrees.json`. See Skill: `parallel-worktrees`.
- **collab is branch-agnostic per developer:** it does **not** warn when the same author edits the same file on two branches. Check open PRs for file overlap before going parallel.
- **Background-agent etiquette:** a parent agent must not launch a subagent that runs heavy validation or Git writes while the parent is doing the same in the same tree.

### Version Management

Releases are automatically managed by **Google Release Please**. AI agents should **never** trigger releases directly, nor should they modify `CHANGELOG.md` or version tags. Release Please automatically opens a "Release PR", and the release is cut unconditionally when this PR is merged.

See `.github/CONTRIBUTING.md` and `.github/GIT_WORKFLOW.md` for full details.

---

## Key References

| Document                                                                              | Purpose                                                                  |
| ------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `.github/CONTRIBUTING.md`                                                             | Contribution process, commit conventions, PR workflow                    |
| `.github/GIT_WORKFLOW.md`                                                             | Branching strategy, push vs PR rules                                     |
| `tests/README.md`                                                                     | Test suite organization and strategy                                     |
| [Project board `mockCMMS Roadmap`](https://github.tesla.com/orgs/mntc-biw/projects/1) | Roadmap status, planned work, priorities (see Skill: `roadmap-tracking`) |

---

## Skills (Workflow Procedures)

Complex, multi-step workflows are documented as Skills in `.agents/skills/`:

| Skill                 | Trigger                                                                |
| --------------------- | ---------------------------------------------------------------------- |
| `shell-compatibility` | Mandatory shell detection and shell-native terminal command usage      |
| `file-locking`        | Check locks, acquire, edit safely, release — **run before every edit** |
| `repo-navigation`     | Finding files efficiently; mapping a task to its start-here files      |
| `testing-workflow`    | Writing tests, debugging coverage, running validation                  |
| `commit-workflow`     | Staging, reviewing, and committing changes                             |
| `bug-tracking`        | Discovering, reporting, and fixing bugs                                |
| `roadmap-tracking`    | Planning/tracking roadmap work via GitHub Issues, Milestones, board    |
| `new-feature`         | Scaffolding a new feature or modular app                               |
| `parallel-worktrees`  | Running 2+ tasks at once in isolated Git worktrees (zero interference) |
| `skills-maintenance`  | Creating, updating, or auditing skills in `.agents/skills/`            |

> **To use a Skill:** Read `.agents/skills/<name>/SKILL.md` before starting the workflow.

_Updated June 14, 2026_
