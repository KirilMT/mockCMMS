# RoboDev Guidelines — mockCMMS

Instructions for the **RoboDev code-generation agent** (Claude Code in a Linux
microVM). `AGENTS.md` is auto-loaded and remains the source of truth for
conventions, the shell-compatibility rule, and the skills index — **read it**.
This file adds the operational rules that have actually caused RoboDev PRs to
fail CI, and the exact sequence that prevents it.

> These guidelines apply only to RoboDev (referenced via
> `robodevGuidelinesFilePath` in `.robodev/settings.yaml`). They do not affect
> local developer machines.

---

## 0. The one rule that fixes most failures

**Never open or update a PR until `format_code.py` AND `validate_code.py` both
pass locally in your sandbox.** Every RoboDev PR that has failed CI so far failed
because this step was skipped — e.g. an edited `.md` was not prettier-formatted
(CI's prettier check covers `.agents/**/*.md`, `docs/**`, `*.md`, `*.json`), or
the PR title was not a valid Conventional Commit. Both are caught by the
pre-flight below. CI is just re-running these same checks on Linux — make them
green before you push, not after.

### 0a. NEVER hand-format to satisfy a linter (this caused a real CI failure)

`scripts/format_code.py` is the **only** tool allowed to format code (it runs
isort → black → docformatter → prettier/djlint). **Do not** manually wrap a long
line, reorder imports, or tweak whitespace to silence a linter. A line you break
by hand to clear `ruff E501` can still **fail `black --check`** in CI, because
black has its own wrapping rules — and the CI step `black --check src apps tests
scripts run.py conftest.py` is part of the required **Python Backend Tests**
check. The correct fix for any ruff/black/isort/docformatter complaint is: fix
the underlying code, then run `python scripts/format_code.py` and let it format.

### 0b. Re-validate after your FINAL edit — no exceptions

`format_code.py` + `validate_code.py` must be the **last thing** you do before
committing. If you touch any file again after validating — **even a one-line lint
tweak** — you MUST re-run BOTH before committing. Do not run `validate_code.py`,
then hand-edit a file, then commit having only re-run `ruff` (this is exactly the
sequence that shipped a black violation to CI).

### 0c. Do not rely on git hooks as your safety net

The repo's pre-commit/pre-push hooks (which run `validate_code.py`) are a
developer convenience, **not** a guarantee for you: RoboDev commits
programmatically in its microVM, and hooks may not fire in every execution path.
Collab lock hooks honor `LOCK_STRICT` from `.env` (set automatically by
`setup-dev.sh` from Supabase reachability): **fail-secure** (`LOCK_STRICT=1`)
when the lock service is reachable, **fail-open** (`LOCK_STRICT=0`) when it is
not (e.g. RoboDev sandbox before `*.supabase.co` is allowlisted). They do not
replace the full pre-flight. Treat the pre-flight in §2 as _your_
responsibility. CI + the `reactToCIFailures` auto-fix are the real enforcement —
do not let work reach them broken.

---

## 1. Environment: Linux. Use the cross-platform tooling.

- You run on **Linux** (the CI runners are Linux too). Windows only exists on
  human local machines.
- **Do not run `.ps1` scripts** (`setup.ps1`, `setup-dev.ps1`) or Windows paths
  (`.\.venv\Scripts\...`). Use the POSIX setup script `scripts/setup-dev.sh`
  instead (the functional Linux/macOS mirror of `setup-dev.ps1`).
- `scripts/format_code.py` and `scripts/validate_code.py` **are cross-platform** —
  run them with the venv `python`. Per the shell-compatibility rule in
  `AGENTS.md`, use bash-native commands and POSIX paths (`.venv/bin/...`).

## 2. Bootstrap once, then run the pre-flight

Run the POSIX dev setup script (creates the venv, installs the SAME pinned Python +
npm toolchain CI uses, plus Playwright and the git hooks). It is idempotent and
runs non-interactively in your sandbox:

```bash
bash scripts/setup-dev.sh
. .venv/bin/activate
```

If `setup-dev.sh` is unavailable on the branch you are working from, bootstrap
manually instead:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt         # includes requirements.txt + collab-runtime
npm ci || npm install                        # prettier/eslint/jest/playwright (docs + frontend checks)
npx playwright install --with-deps chromium  # only if you will run E2E tests
```

Then run the pre-flight — **both MUST be green before committing**:

```bash
python scripts/format_code.py    # isort -> black -> docformatter -> prettier (incl. .agents/**/*.md)
python scripts/validate_code.py  # full: lint + type-check + tests + coverage
#   (use `python scripts/validate_code.py --quick` while iterating)
```

If a tool is "not found", setup failed — fix that first; never work around it.
After bootstrap, all tools resolve from `.venv/bin` (and `node_modules`).

## 3. Conventional Commits are enforced (PR title AND every commit)

`.github/workflows/semantic-pr.yml` and the `commit-msg` hook require:

- Format `type(scope): subject` — scope optional.
- Types **only**: `feat fix chore refactor perf revert docs test style build ci`.
- Subject **must start lowercase** (`^(?![A-Z]).+$`).
- Docs/README/skill/badge changes → `docs:` (e.g.
  `docs: add dependabot and module-coverage badges`). Never `Updates ...`,
  `Update ...`, `Adds ...`, `Add ...`.
- `Closes #<n>` / `Fixes #<n>` goes in the commit **body**, not the subject.

Good: `fix(ui): resolve overflow in MO modal`,
`docs: sync roadmap-tracking skill`, `test(api): cover 404 path`.

## 4. File locking (collab) — MANDATORY, never bypass

collab prevents merge conflicts by locking files while they are edited, backed by
a **shared team Supabase project**. The lock state is **global, not per-clone**:
even though you work in your own isolated clone, another developer or AI agent
editing the same file on another branch/PR holds a lock you can see and **must
respect**. Your edits get merged into `main`, so the locking rules apply to you
exactly as they do to humans. This is **not optional and not bypassable** — it is
mandated by `AGENTS.md` and `.agents/skills/file-locking/SKILL.md`.

- `collab-runtime` is installed by step 2 (pinned in `requirements-dev.txt`).
  `setup-dev.sh` writes `.env` from `.env.example` with the shared Supabase URL +
  public anon key, so locking works in your sandbox.
- **Before editing any file**, enumerate every file the task will touch and run a
  lock check: `.venv/bin/collab active` (or `collab active` with the venv
  activated). Optional per-file: `collab status path/to/file.py`.
- Decision gate, per file:
  - **Unlocked** → proceed (your lock is acquired automatically as you edit).
  - **Locked by the current developer / your own agent id** → proceed.
  - **Locked by anyone else → STOP immediately.** Do not edit. Report which files
    are locked and by whom, and ask the user how to proceed.
- **Never** force-release another developer's lock, and **never** bypass the lock
  hooks (no `git commit/push --no-verify`, no disabling/uninstalling hooks).
  `LOCK_STRICT` is written by `setup-dev.sh` after probing Supabase: `1`
  (fail-secure) when reachable, `0` (fail-open) when the sandbox cannot reach
  `*.supabase.co` — re-run setup after the egress allowlist is fixed.
- When `collab active` cannot connect, report it. If `LOCK_STRICT=0` (set by
  setup because Supabase is unreachable), hooks allow commits but **cross-developer
  lock conflicts still block** when the service is reachable; get the Supabase
  host allowlisted (robodev#1662) for full locking.

## 5. Read and follow the skills

`AGENTS.md` indexes them; open the relevant `.agents/skills/<name>/SKILL.md`
before acting and follow it:

- `repo-navigation` — find the right files first.
- `testing-workflow` — tests, coverage, running validation.
- `commit-workflow` — staging, Conventional Commits, PR creation.
- `shell-compatibility` — detect the shell, use bash-native commands here.
- `file-locking` — see §4.
- `bug-tracking`, `roadmap-tracking`, `new-feature` — as the task requires.

## 6. Never bypass a failure

- All checks must pass for real. **Never** skip/disable/weaken a test, lint rule,
  or threshold, and never edit immutable files to go green: `pyproject.toml`,
  `jest.config.js`, `playwright.config.js`, `pytest.ini`, `.flake8`,
  `eslint.config.js`, anything under `.github/workflows/`, and the
  `tests/frontend/e2e/__screenshots__/` baselines. Fix the **code**.
- Coverage gates: backend ≥85% total and ≥95% on new/changed lines (diff-cover);
  frontend ≥80% branches/functions/lines/statements. Add tests, never lower gates.
- If validation fails, self-correct (~3 attempts) before reporting.

## 7. Architecture rules that break CI if ignored

- **Never import `apps/*` at module level inside `src/`** — use conditional
  imports inside functions (avoids `UnboundExecutionError`).
- Keep concerns separated (JS/CSS/HTML in their own files; no inline
  styles/scripts/handlers). CSRF tokens required on all forms.
- Comments explain _why_, not _what_; never reference issue/bug numbers in code.
- New root-level `.py` file or top-level package → wire it into every
  coverage/lint/test location in `AGENTS.md` → "All-Python-Files Policy"
  (otherwise coverage drops to 0% and CI fails).
