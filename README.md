# mockCMMS (Mock Computerized Maintenance Management System)

[![CI Pipeline](https://github.tesla.com/mntc-biw/mockCMMS/actions/workflows/ci.yml/badge.svg)](https://github.tesla.com/mntc-biw/mockCMMS/actions/workflows/ci.yml)
[![coverage](.github/badges/coverage.svg)](https://github.tesla.com/mntc-biw/mockCMMS/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Linting: Ruff](https://img.shields.io/badge/linting-ruff-purple.svg)](https://github.com/astral-sh/ruff)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Security: Bandit](https://img.shields.io/badge/security-bandit-yellow.svg)](https://github.com/PyCQA/bandit)

A modular Flask-based maintenance management system with a monorepo architecture
that supports dynamic loading of specialized applications.

## 🚀 Features

- **Modular Architecture:** Main application with dynamically loadable apps
- **Advanced Table System:** Excel-like functionality with sorting, filtering,
  column management, and export
- **Enhanced Database Models:** Comprehensive asset tracking, maintenance order
  management, and spare parts inventory
- **Centralized Configuration:** Single `.env` file for all applications
- **Unified Environment:** One virtual environment and dependency management
- **Dynamic App Loading:** Enable/disable apps without code changes
- **Comprehensive Reporting:** PDF and Markdown export capabilities with
  advanced filtering
- **Consistent UI/UX:** Shared base templates with responsive design
- **Scalable Design:** Easy addition of new specialized modules

## 📦 Applications

mockCMMS supports a **main application** with dynamically loadable **modular apps**:

| App                                       | Purpose                                                                                                            | Status    |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------ | --------- |
| **[Planning](apps/planning/README.md)**   | Intelligent maintenance planning with custom Gantt charts, shift-based scheduling, and skill-based task assignment | Available |
| **[Reporting](apps/reporting/README.md)** | Comprehensive reporting and analytics with PDF/Markdown export capabilities                                        | Available |

For planned applications and the development roadmap, see the [Project board](https://github.tesla.com/orgs/mntc-biw/projects/1) (GitHub Issues labelled `roadmap`, grouped by milestone). For creating new apps, see [Contributing documentation](.github/CONTRIBUTING.md).

## ⚙️ Setup and Installation

### Prerequisites

- **Windows (Recommended):** The setup scripts can automatically install Python, Git, and Node.js via `winget`.
- **macOS/Linux:**
  - **Python:** 3.12 or higher
  - **pip:** Python package installer
  - **Git:** Version control

### Installation Steps

1. **Clone the repository:**

   ```bash
   git clone <repository-url>
   cd mockCMMS
   ```

   > **Note:** If you've already cloned the repository, open your terminal in
   > the `mockCMMS` project root directory (where `run.py` is located).

2. **Run the setup script:**

   ```powershell
   # Windows (PowerShell)
   .\scripts\setup.ps1
   ```

   ```bash
   # macOS / Linux
   bash scripts/setup.sh
   ```

   > **Note:** The setup script detects or installs Python 3.12+ and Git, creates
   > the virtual environment, and installs the pinned `requirements.txt`. The
   > PowerShell (`.ps1`) and POSIX (`.sh`) scripts are functional mirrors — pick
   > the one for your OS. Auto-install uses `winget` on Windows and
   > `apt`/`dnf`/`pacman`/`brew` on Linux/macOS (with a manual fallback).

3. **Run the application:**

   ```bash
   python run.py
   ```

   The application will start in development mode. Access it at <http://127.0.0.1:5000>.

### Development Setup

To install testing and development dependencies (Pytest, Jest, Playwright, linting tools, and optionally GitHub CLI):

```powershell
# Windows (PowerShell)
.\scripts\setup-dev.ps1
```

```bash
# macOS / Linux
bash scripts/setup-dev.sh
```

This script automates the installation of:

- **Tools:** Node.js, GitHub CLI (optional) — via `winget` (Windows) or
  `apt`/`dnf`/`pacman`/`brew` (Linux/macOS)
- **Python (venv):** `pytest`, `ruff`, `black`, `mypy`, `pylint`, `docformatter`
- **JavaScript (npm):** `jest`, `playwright`, `eslint`, `prettier`, `stylelint`

> The `.sh` script is a functional mirror of the `.ps1` and runs fully
> non-interactively under CI / AI agents (e.g. RoboDev) — it skips prompts and
> relies on tokens / pre-filled `.env` values instead of blocking.

### Collab runtime (file locking)

`collab-runtime` is a plain external dev dependency — exactly like `black` or
`flake8`. It is pinned in `requirements-dev.txt` and installed by
`pip install -r requirements-dev.txt` (and therefore by the dev setup scripts —
`setup-dev.ps1` on Windows, `setup-dev.sh` on Linux/macOS — which run that
install). The current pin is `collab-runtime==0.8.1`
(matches the [KirilMT/collab `v0.8.1` release](https://github.com/KirilMT/collab/releases/tag/v0.8.1),
which also ships the VS Code extension `.vsix`). **To change the version, edit
the pin in `requirements-dev.txt`** — there are no environment-variable
overrides and no editable/local-repo install path.

The dev setup scripts do **not** install collab from any other source. After the
requirements install they clear any conflicting public `collab` PyPI package,
**verify** the runtime via `importlib.metadata.version('collab-runtime')` +
`collab --help`, and install the collab extension `.vsix`.

**PR Overlap Guard (server-side):** `.github/workflows/pr-overlap-guard.yml` runs
`python -m collab.pr_overlap` on every PR (GHES-compatible in `collab-runtime`
≥ 0.8.1). After this workflow is on `main`, add the **PR Overlap Guard** status
check to branch protection as a required gate.

Run the dev setup script for your OS (`scripts/setup-dev.ps1` on Windows,
`scripts/setup-dev.sh` on Linux/macOS), or just `pip install -r requirements-dev.txt`, and
you get the pinned runtime plus an
auto-installed collab extension `.vsix` from the
GitHub release. On **Linux/macOS** (`setup-dev.sh`) the extension is installed via the
`cursor` or `code` CLI when one is on `PATH` (otherwise it is skipped with a manual-install
hint). On **Windows** (`setup-dev.ps1`) the script additionally **resolves editor launcher
paths** (PATH first, then default install locations such as
`%LocalAppData%\Programs\Microsoft VS Code\bin\code.cmd` and
`%LocalAppData%\Programs\cursor\resources\app\bin\cursor.cmd`) so you usually do **not** need
the Command Palette "install shell command" step. Under **Cursor**, it prefers `cursor.cmd`
from the Cursor install; if that is missing it may use Cursor's bundled `code.cmd` (still
targets Cursor, not Microsoft VS Code).

#### AI-agent attribution hooks (installed automatically)

The dev setup scripts (`setup-dev.ps1` / `setup-dev.sh`) also run `collab install-agent-hooks` near the end of setup, so
**AI-agent attribution works automatically with zero manual steps** beyond a
one-time IDE window reload. Without this, AI-agent edits are mis-attributed to the
human background watcher ("Auto-Watch Sync") instead of `origin=agent`.

The command idempotently writes/merges three files using **this repo's `.venv`
interpreter by absolute path** (never `PATH` / an activated venv):

| File                    | IDE / agent       | Tracked?                                  |
| ----------------------- | ----------------- | ----------------------------------------- |
| `.cursor/hooks.json`    | Cursor (+ forks)  | **git-ignored** (machine-specific path)   |
| `.claude/settings.json` | Claude Code       | **git-ignored** (machine-specific path)   |
| `.junie/guidelines.md`  | JetBrains / Junie | **committed** (portable, no machine path) |

Notes:

- The `.cursor` / `.claude` configs bake in an absolute, machine-specific
  interpreter path, so they are **git-ignored and regenerated per machine** by
  `setup-dev`. A single committed file cannot serve all machines/OSes.
- The IDE reads hooks only at startup, so a **one-time window reload is required**
  after the first install (Cursor: _Developer: Reload Window_).
- The step is **idempotent** (safe to re-run; re-running setup is a no-op for
  already-current hooks) and **non-fatal** (a failure warns but never aborts
  setup).
- Set `COLLAB_SKIP_AGENT_HOOKS=1` before running `setup-dev` to **disable** IDE
  hook wiring (teams who only want git-based locking). Git locking is unaffected.
- To repair an unparsable config, run
  `.\.venv\Scripts\python.exe -m collab install-agent-hooks --force`.

After a reload, an agent edit shows `(agent: cursor)` / `reason: AI agent edit`
in `collab active` — not `Auto-Watch Sync`.

Common commands:

```bash
collab --version                    # print installed collab-runtime version
collab active                       # list all currently held locks
collab active --mine                # list only your locks (developer + agent)
collab status path/to/file.py       # check lock state of one file
collab acquire path/to/file.py --reason "work item"
collab claim path/to/file.py --reason "AI agent edit"   # Copilot/Junie: after each edit
collab release path/to/file.py
collab info                         # daemon state, identity, lock count, config paths
collab ping                         # Supabase connectivity check with latency
collab logs                         # recent log lines (default 50)
collab logs --follow                # tail -f log output (Ctrl+C to stop)
collab daemon-start                 # background watcher
collab restart                      # stop and restart watcher (--interval, --timeout, --open-dashboard)
collab dashboard                    # open the live dashboard
```

Verify the runtime install:

```powershell
python -c "from importlib.metadata import version; print(version('collab-runtime'))"
python -c "import collab; import collab.lock_client; print('OK')"
collab --help
collab active
```

> **Never** install the bare `collab` package from PyPI — that resolves to an
> unrelated public package and ships no `collab` CLI. Always install
> `collab-runtime`. The hooks and CI smoke test fingerprint the install via
> `importlib.metadata.version('collab-runtime')` and will surface any name
> collision before it can break a workflow.

See [Development Cheat Sheet](#-development-cheat-sheet) for common commands.

## ⚙️ Configuration

| Variable            | Description                   | Default                      |
| ------------------- | ----------------------------- | ---------------------------- |
| `SECRET_KEY`        | Flask secret key for sessions | dev_key_fallback_for_testing |
| `FLASK_DEBUG`       | Enable debug mode             | 0                            |
| `PLANNING_ENABLED`  | Enable Planning app           | False                        |
| `REPORTING_ENABLED` | Enable Reporting app          | False                        |

Enable/disable apps via `.env` (changes apply on restart):

```dotenv
PLANNING_ENABLED=True
REPORTING_ENABLED=True
SECRET_KEY=your-secret-key-here
FLASK_DEBUG=0
```

For app-specific configuration, see the app's README.

## 🏃 Running the Application

```bash
# Activate virtual environment (if not already active)
.\.venv\Scripts\Activate.ps1  # Windows PowerShell
# source .venv/bin/activate     # macOS/Linux

# Run application
python run.py
```

**Default Access:**

- **URL:** <http://127.0.0.1:5000>
- **Demo Login:** `admin` / `admin123` (from `test_data/dummy_data.json`)

The application will start in development mode with auto-reload enabled when `FLASK_DEBUG=1`.

## 🛠️ Development Cheat Sheet

| Command                                   | Description                                                      |
| :---------------------------------------- | :--------------------------------------------------------------- |
| `python scripts/format_code.py`           | **Run first.** Auto-fix formatting: isort → black → docformatter |
| `python scripts/validate_code.py`         | Full validation: linting + unit tests + coverage checks          |
| `python scripts/validate_code.py --quick` | Fast validation: targeted tests, skips E2E                       |
| `pytest tests/backend`                    | Run backend tests                                                |
| `npm test`                                | Jest unit tests                                                  |
| `npm run test:e2e`                        | Playwright E2E tests                                             |

**Quick CI Simulation:**

```bash
python scripts/format_code.py && python scripts/validate_code.py
```

See [Tests documentation](tests/README.md) for detailed testing information.

## 🏗️ Architecture Overview

The application uses a **modular, layered architecture** supporting a main application with dynamically loadable specialized apps.

### Technology Stack

- **Backend:** Flask (Python 3.12+) with SQLAlchemy ORM
- **Frontend:** Vanilla JavaScript (ES6+) with modular component architecture
- **Database:** SQLite (dev) / PostgreSQL (production-ready)

### Project Layers

```
Frontend (src/static/)          → JavaScript modules + CSS
     ↓
API/Routes (src/routes/)        → REST API + Web routes
     ↓
Business Logic (src/services/)  → Database utilities, core logic
     ↓
Data Layer (instance/)          → SQLite/PostgreSQL databases
```

## 🤝 Contributing

Contributions are welcome! See [Contributing documentation](.github/CONTRIBUTING.md) for:

- Workflow and commit conventions
- Creating new modular apps
- Debugging tips and coverage requirements

_Updated June 14, 2026_
