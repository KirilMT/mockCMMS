# How to Contribute

We'd love to accept your patches and contributions to this project. There are
just a few small guidelines you need to follow.

## Commit Message & Release Automation

To ensure high-quality releases and clear project history, all commits and releases must follow these rules:

### Supported Commit Types

The following commit types are supported for release automation and changelog generation:

- feat, fix, chore, refactor, perf, remove, revert, docs, test, style, build, ci

Use only these types in your commit messages for releases.

### Commit Message Standards & Enforcement

All commits must follow the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) format. This is enforced by a `commit-msg` hook and a pre-filled `.gitmessage` template, which are set up automatically by the dev setup script (`scripts/setup-dev.ps1` on Windows, `scripts/setup-dev.sh` on Linux/macOS).

- **Template:** When you run `git commit`, the `.gitmessage` template will be loaded in your editor.
- **Enforcement:** Commits that do not follow the required format will be rejected.

#### Format Example

```
feat(module): add new feature

This is a detailed description of the change.
- Bullet 1
- Bullet 2
```

### Release Process

Releases are managed through the **CI/CD pipeline** using Google Release Please:

1. Merge your changes to `main` via a pull request.
2. The Release Please GitHub Action automatically opens (or updates) a "Release PR" titled "chore(main): release x.y.z".
3. This automated PR gathers all your Conventional Commits and generates the `CHANGELOG.md` and version bumps in `pyproject.toml` and `README.md`.
4. When you are ready to cut a release, simply **merge the Release PR**.
5. GitHub Actions will then automatically tag the commit and create a GitHub Release.

See also: [GIT_WORKFLOW.md](GIT_WORKFLOW.md) for workflow details (including "Why a Two-PR Workflow?").

> [!NOTE]
> Why the extra PR? Release Please uses a **Two-PR Workflow** (an industry standard used by Google, Node.js, etc.). Instead of cutting a new release instantly every single time a developer merges code, it gathers all changes into a "Release PR" batch. Maintainers can review the drafted changelog there, and release them all at once whenever they are ready.

### Commit Message Structure

#### First line

The first line of the change description is a short one-line summary of the change, following the structure `type(scope): description`:

- **type:** One of the supported commit types above.
- **scope:** The name of the package or component affected by the change (e.g., `planning`, `reporting`, `mockCMMS`, `advanced-table`, `ci`, `docs`), provided in parentheses before the colon.
- **description:** A short summary, written to complete the sentence "This change modifies the codebase to ..." (no capital letter, not a complete sentence, no trailing period).

Keep the first line as short as possible (preferably under 76 characters). Follow the first line by a blank line.

#### Main content

The rest of the commit message should provide context for the change and explain what it does. Write in complete sentences with correct punctuation. Don't use HTML, Markdown, or any other markup language. Add any relevant information, such as benchmark data if the change affects performance.

#### Referencing issues

To automatically close an issue when a pull request (PR) is merged on GitHub, include a **Closing Keyword** followed immediately by the issue number in the PR's description or a commit message.

**Supported Closing Keywords:**

| Keyword      | Example        |
| :----------- | :------------- |
| **Close**    | `Close #12`    |
| **Closes**   | `Closes #12`   |
| **Closed**   | `Closed #12`   |
| **Fix**      | `Fix #12`      |
| **Fixes**    | `Fixes #12`    |
| **Fixed**    | `Fixed #12`    |
| **Resolve**  | `Resolve #12`  |
| **Resolves** | `Resolves #12` |
| **Resolved** | `Resolved #12` |

**Important Rules:**

1. **Strict Syntax:** The keyword must be followed by the issue number (e.g., `#12`).
2. **Multiple Issues:** To close multiple issues, repeat the keyword for each one.
   - ✅ **Correct:** `Closes #1, Closes #2, Fixes #3`
   - ❌ **Incorrect:** `Closes #1, #2, #3`
3. **Real Issue IDs:** Use the integer ID assigned by GitHub (e.g., `#42`), not custom references (e.g., `#R1` or `Bug #42`).
4. **No "Fix:" Prefix:** The conventional commit type `fix:` does **not** trigger a close. You must still include `Fixes #12` in the body or footer.

**Common Pitfalls (Why your issue didn't close):**

- Using `fix: Bug #12` (The `fix:` prefix is for humans/changelogs, not GitHub automation).
- Using `#R1` instead of `#1`.
- Putting text between the keyword and number: `Fixes critical bug #12` (Will not work).

If the change is a partial step towards the resolution of the issue, write "For `#12345`" instead. This will leave a comment in the issue linking back to the pull request, but it will not close the issue when the change is applied.

## 🚀 Getting Started (Onboarding)

New to the project? Follow this learning path to get up to speed:

### Step 1: Understand the Big Picture (1-2 hours)

1. Browse the **[Project board `mockCMMS Roadmap`](https://github.tesla.com/orgs/mntc-biw/projects/1)** (GitHub Issues labelled `roadmap`, grouped by milestone) to understand the project's vision and planned work.
2. If working on a specific app, read its concept/architecture doc in `docs/<App> app/` or `apps/<app_name>/docs/`, and filter the board by the `component: <app>` label.
3. Read this **CONTRIBUTING guide** in its entirety.

**Issue labels vs project fields:** Labels are the source of truth. The board fields
**Issue type**, **Component**, and **Priority** sync automatically from labels via
`.github/workflows/sync-project-fields.yml`.

| `component:*` label                     | Use for                                                       |
| --------------------------------------- | ------------------------------------------------------------- |
| `component: core`                       | CMMS application code (`src/`, templates, static)             |
| `component: infrastructure`             | CI/CD, GitHub Actions, release automation, dev tooling, hooks |
| `component: planning` / `reporting` / … | Modular apps under `apps/<name>/`                             |

Roadmap items get a **milestone**; bugs and infrastructure tasks typically do not.

### Step 2: Set Up Your Environment (2-3 hours)

1. Follow the setup instructions in **[README.md](../README.md)**.
2. Run the test suite locally: `python scripts/validate_code.py --backend` (or `pytest`) to ensure everything works.
3. Familiarize yourself with the **[Git Workflow](GIT_WORKFLOW.md)**.

### Step 3: Dive into the Codebase (4-6 hours)

1. Start with `src/app.py` to understand the Flask factory pattern.
2. Explore routes in `src/routes/`.
3. Review `src/services/db_utils.py` for database interactions.

## Community Guidelines

### Our Pledge

We, as members, contributors, and leaders, pledge to make participation in our
community a harassment-free experience for everyone, regardless of age, body
size, visible or invisible disability, ethnicity, sex characteristics, gender
identity and expression, level of experience, education, socio-economic status,
nationality, personal appearance, race, religion, or sexual identity and
orientation.

We pledge to act and interact in ways that contribute to an open, welcoming,
diverse, inclusive, and healthy community.

### Our Standards

Examples of behavior that contributes to a positive environment for our
community include:

- Demonstrating empathy and kindness toward other people
- Being respectful of differing opinions, viewpoints, and experiences
- Giving and gracefully accepting constructive feedback
- Accepting responsibility and apologizing to those affected by our mistakes,
  and learning from the experience
- Focusing on what is best not just for us as individuals, but for the overall
  community

Examples of unacceptable behavior include:

- The use of sexualized language or imagery, and sexual attention or advances of
  any kind
- Trolling, insulting or derogatory comments, and personal or political attacks
- Public or private harassment
- Publishing others' private information, such as a physical or email address,
  without their explicit permission
- Other conduct which could reasonably be considered inappropriate in a
  professional setting

### Enforcement Responsibilities

Community leaders are responsible for clarifying and enforcing our standards and
will take appropriate and fair corrective action in response to any behavior
that they deem inappropriate, threatening, offensive, or harmful.

Community leaders have the right and responsibility to remove, edit, or reject
comments, commits, code, wiki edits, issues, and other contributions that are
not aligned to this Code of Conduct, and will communicate reasons for moderation
decisions when appropriate.

### Scope

This Code of Conduct applies within all community spaces, and also applies when
an individual is officially representing the community in public spaces.
Examples of representing our community include using an official e-mail address,
posting via an official social media account, or acting as an appointed
representative at an online or offline event.

### Enforcement

Instances of abusive, harassing, or otherwise unacceptable behavior may be
reported to the project team. All complaints will be reviewed and investigated
promptly and fairly.

All community leaders are obligated to respect the privacy and security of the
reporter of any incident.

## Coding Standards

To maintain a high level of code quality, all contributions must adhere to the
following standards.

### 1. Code Style & Formatting

- **Python:** All Python code must follow the
  [PEP 8 style guide](https://www.python.org/dev/peps/pep-0008/).
- **JavaScript:** All JavaScript code should adhere to the
  [Google JavaScript Style Guide](https://google.github.io/styleguide/jsguide.html).
- **General:** Code should be clear, concise, and well-formatted.

### 2. Separation of Concerns

To ensure the project is maintainable, we strictly enforce the separation of
logic, styling, and structure.

- **No Inline Styles:** Do not use `style="..."` attributes in HTML. Use
  external CSS classes instead.
- **No Inline Scripts:** Do not use `<script>` tags within HTML files. All
  JavaScript must be in external `.js` files.
- **No Inline Event Handlers:** Do not use `onclick="..."` or other inline event
  handlers. Use event listeners in your JavaScript files.

### 3. Comment Standards

Good comments are crucial for explaining the "why" behind the code.

- **Explain Intent, Not Implementation:** Code should be self-explanatory.
  Comments should clarify complex business logic, algorithms, or non-obvious
  decisions.
- **No Issue References:** Do not reference bug or issue numbers in code
  comments (e.g., `// Fix for #123`). Use commit messages for this.
- **Professionalism:** Use proper grammar and punctuation. Avoid commented-out
  code blocks; remove them instead.

## 🛠️ Development Tools & Scripts

We provide automated scripts to make your life easier. Use them!

### 1. `scripts/validate_code.py` (The Validator)

**Simulates the CI pipeline locally.** Runs all linters, formatters, and tests.

```bash
python scripts/validate_code.py            # Health Mode: Force all apps ENABLED
python scripts/validate_code.py --quick    # Developer Mode: Honors .env, skips slow tests
python scripts/validate_code.py --backend  # Python only
python scripts/validate_code.py --frontend # JS/CSS only
```

### 2. `scripts/format_code.py` (The Formatter)

**Auto-formats the codebase.** Always run this before validating and before committing; if you edit any file after formatting, run it again.

```bash
python scripts/format_code.py
```

### 3. `scripts/build_portable.py` (The Packager)

**Generates a zero-installation, portable ZIP distribution of the app.** Use this when you need to send a demo version to management, stakeholders, or testers who don't have Python or Git installed.

```bash
python scripts/build_portable.py
```

It automatically embeds a Python 3.12 interpreter, pre-seeds a fresh database, isolates dependencies, and scripts a one-click `START_mockCMMS.bat` browser-opening interface.

## 🏆 Critical Best Practices (Do's and Don'ts)

### ✅ Do's

- **Run Validation Locally:** `python scripts/validate_code.py` must pass before you commit.
- **Use Feature Branches:** Never work directly on `main`.
- **Write Clear Commits:** Follow the `feat:`, `fix:` conventions.

### ❌ Don'ts

- **Don't Merge Failing Tests:** If CI fails, your PR is not ready.
- **Don't Refactor Without Tests:** Verification is mandatory.
- **Don't Ignore Linters:** Warnings are there for a reason.

## Testing Standards

**As of December 2025, this project follows a strict test-first approach with
comprehensive test coverage.**

### Testing Philosophy

**Core Principle: Tests are the safety net for all code changes.**

### When Adding New Code

1. **Check for existing tests** - Search the `tests/` directory for related test
   files.
2. **Run existing tests** - Verify current tests pass: `pytest tests/`.
3. **Create/Update tests FIRST** - Write tests for new functionality before
   implementing.
4. **Implement code** - Write the actual feature/fix.
5. **Verify tests pass** - All tests (old + new) must pass.
6. **Check coverage** - Run `pytest --cov-report=term-missing tests/backend`
   to ensure new code paths are tested.

### When Modifying Existing Code

1. **Review test file** - Read existing tests in the file you're modifying.
2. **Consolidate if needed** - Merge duplicate tests into comprehensive ones.

### Before Submitting a Pull Request

1. Run the full validation: `python scripts/validate_code.py`.
2. Ensure all checks pass (lint + test + coverage).
3. Add tests for new functionality.
4. Maintain or improve code coverage (≥85% overall, ≥95% on new code).
5. All Python files must be linted, tested, and covered — no exclusions.

**Reference:** See `tests/README.md` for test suite organization and complete
testing strategy.

### Test File Standard

This repository enforces a clear test-file layout for long-running or complex test suites. The Test File Standard applies repository-wide — to `tests/` and `apps/<name>/tests/` (for example `apps/planning/tests/`, `apps/reporting/tests/`). Use this standard whenever you split or reorganize Python tests.

#### Purpose

- Reduce editor and CI friction for very large test files.
- Make it obvious which tests map to which production source files.
- Prevent accidental duplication during refactors.

#### Standard (short)

- Canonical test file: A canonical test file named `test_<source>.py` should exist at the appropriate test root for each production source that has tests. Examples:
  - Core/shared modules: `tests/backend/unit/test_<source>.py`
  - App-specific modules: `apps/<app>/tests/unit/test_<source>.py` (e.g. `apps/planning/tests/unit/test_scheduler.py`)
- Split when the canonical file exceeds **1,500 lines** or **200 test functions**.
- Use a subfolder under the same test root: `<test-root>/unit/<source>/` with smaller files named `test_<source>_<topic>.py`.
- Keep shared fixtures in `conftest.py` at the test root (for example `tests/backend/conftest.py` or `apps/<app>/tests/conftest.py`) or a shared helpers module such as `_helpers.py`.
- Helper naming convention: modules that provide test utilities, loaders, or shared helpers (and are not test cases) MUST be named with a leading underscore (for example `_helpers.py`) and MUST NOT start with the `test_` prefix. This prevents pytest from accidentally collecting helper modules as tests. Test files themselves must always start with `test_` and follow the `test_<source>_<topic>.py` pattern when split into topic modules.

#### Why a shim file?

Keeping a small `test_<source>.py` file at the canonical location ensures CI and reviewers can quickly find the test mapping and satisfies tooling that expects a file-per-source mapping.

#### Repository-wide folder layout example

```
tests/backend/unit/
├── test_db_utils.py             # shim (canonical anchor)
└── db_utils/
    ├── test_db_utils_crud.py
    ├── test_db_utils_queries.py
    └── test_db_utils_errors.py

apps/planning/tests/unit/
└── test_planning_scheduler.py
```

#### Splitting guidelines

1. Identify logical topics: CLI, daemon lifecycle, PID handling, process-info parsing, HTTP/dashboard helpers, edge-case/error paths.
2. Prefer focused modules that are <1,500 lines and <200 tests.
3. Factor repeated setup into fixtures in the root `conftest.py` for that test tree.
4. When tests are similar except for inputs, prefer `pytest.mark.parametrize`.

#### Dedup & safety checklist

- Before removing or collapsing tests, run an AST-normalized-body hash to highlight exact duplicates.
- For near-duplicates, perform a manual semantic review to ensure you're not losing coverage of distinct branches.
- Always run the formatter and quick validation after making moves:

```bash
python scripts/format_code.py
python scripts/validate_code.py --quick
```

#### Migration steps (recommended)

1. Create the target folder under the same test root (for example `tests/backend/unit/<source>/` or `apps/<app>/tests/unit/<source>/`).
2. Move groups of tests into `test_<source>_<topic>.py` files. Keep functions intact and preserve imports/fixtures.
3. Leave `test_<source>.py` at the test root as a tiny shim with a short docstring pointing to the folder.
4. Run formatting and `--quick` validation. Fix any failures.
5. Open a single PR with the refactor and descriptive commit message: `refactor(tests): split test_<source> into topic modules`.

#### Notes

- The threshold values are defaults. If a module's tests are exceptional in size, consult the team before changing thresholds.
- This standard applies repository-wide; adapt the test-root conventions to the specific test tree you are working in (`tests/`, `apps/<app>/tests/`).

## Collaborative File Locking

This repository uses an installed `collab` file-locking runtime to prevent merge conflicts when multiple contributors work concurrently.

The runtime is pinned as `collab-runtime==0.8.1` in `requirements-dev.txt` and installed via
the dev setup script (`setup-dev.ps1` on Windows, `setup-dev.sh` on Linux/macOS) or
`pip install -r requirements-dev.txt`. **Never** install the unrelated
public `collab` package from PyPI. To change the version, edit the pin in
`requirements-dev.txt` — see README → "Collab runtime (file locking)".

### Workflow (devs and AI agents)

1. **Identify all files** your task may modify before you start.
2. **Check locks:**
   Run `collab active` before edits (`collab active --mine` to see only your locks).
   Optional targeted check: `collab status path/to/file.py`.
   For devs, the watcher/IDE also detects conflicts automatically when a locked file is opened and shows a warning notification popup.
   For AI agents, explicit lock checks are mandatory before edits (AI agents do not see popup notifications).
3. **Decision gate:**
   - Unlocked → proceed with edits (lock handling is automatic while editing).
   - Locked by the current developer → proceed.
   - Locked by another developer → **do not edit**. Coordinate with the lock owner or wait.

### Diagnostic commands (collab-runtime 0.7.0+)

| Command                | Purpose                                                                      |
| :--------------------- | :--------------------------------------------------------------------------- |
| `collab --version`     | Print installed `collab-runtime` version                                     |
| `collab info`          | Daemon state, identity, active lock count, config paths                      |
| `collab ping`          | Supabase connectivity check with latency                                     |
| `collab logs`          | Recent log lines (default 50; `--follow` / `-f` for tail mode)               |
| `collab restart`       | Stop and restart the watcher (`--interval`, `--timeout`, `--open-dashboard`) |
| `collab active --mine` | List only locks held by you (developer + agent)                              |

> **GitHub Copilot agents:** Copilot has no native `afterFileEdit` hook. After every file edit, run `collab claim <paths...> --reason "..."` via the project venv (see `.github/copilot-instructions.md`).

> **Never force-release another developer's lock.**
>
> For AI agents this is forbidden under all circumstances.

---

## Working on Multiple Tasks in Parallel (Git Worktrees)

Need to work on two (or more) things at once without one task's edits, formatting,
tests, or dev server interfering with another? Use **Git worktrees** — each task gets
its own working directory and branch while sharing one clone's history. Do **not** open
the same folder twice or switch branches in a shared checkout: both share one working
tree and will clobber each other.

### The interference rule

- **One working tree per task, one writer per tree.** Two tasks running
  `format_code.py` / `validate_code.py`, editing files, or committing in the **same**
  checkout cause silent last-writer-wins overwrites and Git index races.
- A worktree is a **full checkout**: `AGENTS.md`, `.agents/skills/`, and `scripts/` are
  all present in it.

### Recommended: Cursor-native worktrees

Cursor creates and tracks worktrees for you, and this repo pre-wires per-worktree setup
in `.cursor/worktrees.json` (copies `.env`, assigns a **unique `FLASK_RUN_PORT`** in
5002–5099 — reserving 5001 for Playwright E2E in the main checkout — then runs `setup-dev` to build that tree's own `.venv` and hooks):

- **Agents Window:** start each agent in its own worktree — many run in parallel in one window.
- **Editor Window:** run `/worktree <task>`; later `/apply-worktree` to bring changes back, or `/delete-worktree` to remove.

### Plain Git (any editor)

```powershell
# From the main checkout — creates a sibling worktree on a new branch
git fetch origin
git worktree add ..\mockCMMS-wt-60 -b feat/issue-60-desc origin/main

# Then, inside the new worktree, recreate the gitignored dev environment:
#   1. Copy .env from the main checkout
#   2. Set a unique FLASK_RUN_PORT (so it does not clash with the main 5000)
#   3. .\scripts\setup-dev.ps1   (Windows)   |   bash scripts/setup-dev.sh (Linux/macOS)

git worktree list          # see all worktrees
git worktree remove ..\mockCMMS-wt-60   # clean up after the branch is merged
```

> **Heads-up — collab is branch-agnostic per developer.** File locks will **not** warn
> you when you (or your agents) edit the **same file** on two branches. Before going
> parallel, check open PRs for file overlap and sequence/stack the work if it overlaps.

> **Do not nest a worktree inside the repo** — it would be double-collected by `pytest`
> and re-scanned by the formatters/validators. Keep worktrees as siblings, outside the
> project directory.

AI agents: see Skill: `parallel-worktrees` and `AGENTS.md` → "Parallel & Concurrent Work".

---

## Contribution Process

### Before contributing code

Before doing any significant work, open an issue to propose your idea and ensure
alignment. You can either
[file a new issue](https://github.com/KirilMT/mockCMMS/issues/new/choose), or
comment on an [existing one](https://github.com/KirilMT/mockCMMS/issues). A pull
request (PR) that does not go through this coordination process may be closed to
avoid wasted effort.

**Issue-First Rule (mandatory for AI agents and recommended for all contributors):** Every task must trace to a GitHub Issue. When starting work that does not yet have an issue:

1. Search existing issues for duplicates.
2. If none exists, **create the issue now** — before writing any code.
3. Assign yourself, add `enhancement` (or `bug`) + `priority:*` + `component:*` labels, and set the [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1) board **Status → In Progress**.
4. Include the issue number in your branch name (e.g., `feat/issue-42-desc`).
5. Include `Closes #<N>` or `Fixes #<N>` in commit/PR bodies so the issue auto-closes on merge.

See `AGENTS.md` → "Issue-First Workflow" for the canonical policy.

## Checking the issue tracker

We use GitHub issues to track tasks, bugs, and discussions. All changes, except
trivial ones, should start with a GitHub issue. This process gives everyone a
chance to validate the design, helps prevent duplication of effort, and ensures
that the idea fits inside the project's goals. It also checks
that the design is sound before code is written; the code review tool is not the
place for high-level discussions.

Always include a clear description in the body of the issue. The description
should provide enough context for any team member to understand the problem or
request without needing to contact you directly for clarification.

## Sending a pull request

All code changes must go through a pull request. First-time contributors should
review
[GitHub flow](https://docs.github.com/en/get-started/using-github/github-flow).

Before sending a pull request, it should include tests if there are logic
changes and a commit message following the
[Commit Message Structure](#commit-message-structure) conventions described above.

A pull request can be opened from a branch within the repository or from a fork.
External contributors are only able to open pull requests from forks, but team
members with write access can choose to open a pull request from a repository
branch.

If you open a pull request from a personal fork, you should allow repository
maintainers to make edits to your fork by turning on "Allow edits from
maintainers". Please see
[creating a pull request from a fork](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/creating-a-pull-request-from-a-fork)
in the official GitHub documentation for details.

## Personal Access Tokens (PATs)

To push changes to the repository, you must authenticate using a Personal Access
Token (PAT) instead of a password. PATs are more secure and are required for
command-line access to GitHub.

### Creating a PAT

1. Go to your GitHub **Settings** > **Developer settings** > **Personal access
   tokens**.
2. Click **Generate new token**.
3. Give your token a descriptive name (e.g., "mockCMMS-dev").
4. Select the desired scopes. For repository access, the `repo` scope is
   typically sufficient.
5. Click **Generate token** and copy the token. **You will not be able to see
   it again.**
6. Store the token securely in a password manager.

### Using a PAT

When prompted for a password while using Git on the command line, paste your
PAT.

## The review process

This section explains the review process in detail and how to approach reviews
after a pull request has been sent for review.

### Getting a code review

Before creating a pull request, make sure that your commit message follows the
suggested format. Otherwise, it can be common for the pull request to be sent
back with that request without review.

After creating a pull request, request a specific reviewer if relevant, or leave
it for the default group.

### Merging a pull request

Pull request titles and descriptions must follow the
[Commit Message Structure](#commit-message-structure) conventions. This is **strictly enforced** by CI actions (Validate PR Title). **Do not use the branch name as the PR title.** Always use a Conventional Commit format (e.g., `feat(api): add endpoint`) for the PR title itself. This enables approvers to review the final commit message correctly.

Once the pull request has been approved and all checks have passed, click the
[Squash and Merge](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/about-pull-request-merges#squash-and-merge-your-commits)
button. The resulting commit message will be based on the pull request's title
and description.

### Reverting a pull request

If a merged pull request needs to be undone, for reasons such as breaking the
build, the standard process is to
[revert it through the GitHub interface](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/incorporating-changes-from-a-pull-request/reverting-a-pull-request).
To revert a pull request:

1. Navigate to the merged pull request on GitHub.
2. Click the **Revert** button. This action automatically creates a new branch
   and a pull request containing the revert commit.
3. Edit the pull request title and description to comply with the
   [Commit Message Structure](#commit-message-structure) conventions.
4. The newly created revert pull request should be reviewed and merged
   following the same process as any other pull request.

Using the GitHub "Revert" button is the preferred method over manually creating
a revert commit using `git revert`.

### Keeping the pull request dashboard clean

We aim to keep https://github.com/KirilMT/mockCMMS/pulls clean so that we can
quickly notice and review incoming changes that require attention. Given that
goal, please do not open a pull request unless you are ready for a code review.
Draft pull requests and ones without author activity for more than one business
day may be closed (they can always be reopened later). If you're still working
on something, continue iterating on your branch without creating a pull request
until it's ready for review.

### Addressing code review comments

Creating additional commits to address reviewer feedback is generally preferred
over amending and force-pushing. This makes it easier for reviewers to see what
has changed since their last review. Pull requests are always squashed and
merged. Before merging, please review and edit the resulting commit message to
ensure it clearly describes the change.

After pushing,
[click the button](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/requesting-a-pull-request-review#requesting-reviews-from-collaborators-and-organization-members)
to ask a reviewer to re-request your review.

## Leaving a TODO

When adding a TODO to the codebase, always include a link to an issue, no matter
how small the task. Use the format:

```
// TODO(https://github.com/KirilMT/mockCMMS/issues/<issue-number>): explain what needs to be done
```

This helps provide context for future readers and keeps the TODO relevant and
actionable as the project evolves.

_Updated June 14, 2026_
