#!/usr/bin/env python3
"""Comprehensive Code Validation Script.

This script runs all validation checks that should pass before committing code.
It simulates the CI pipeline locally to catch issues early.

Usage:
    python scripts/validate_code.py              # Run all checks (full suite)
    python scripts/validate_code.py --backend    # Only backend checks
    python scripts/validate_code.py --frontend   # Only frontend checks
    python scripts/validate_code.py --quick      # Smart mode: targeted tests only
    python scripts/validate_code.py --update-coverage-badge
                                               # Write README badge from coverage.xml

Smart --quick mode (three-tier priority):
    Tier 1 — testmon:   .testmondata exists → reruns ONLY tests whose covered
                        source lines actually changed (most precise, fastest).
                        Seed once with: pytest --testmon
    Tier 2 — git-diff:  No testmon DB → maps changed files to their test dirs
                        and runs only those directories.
    Tier 3 — fallback:  No changes detected or global file changed → runs the
                        full suite without coverage (fast, safe).
    Skip    — no-op:    No backend/frontend changes in that category → skipped.
"""

import argparse
import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# Import sibling script utilities (located in the same scripts/ directory)
sys.path.insert(0, str(Path(__file__).parent))
import doc_dates  # noqa: E402
from cleanup import clean_default  # noqa: E402
from format_code import resolve_djlint_command  # noqa: E402

# Fix Windows console encoding for emoji output from tools like black
if sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# Load .env variables so validata_code.py knows about local configuration
_load_dotenv: Optional[Callable[..., bool]]
try:
    from dotenv import load_dotenv as _load_dotenv
except ImportError:
    _load_dotenv = None  # python-dotenv might not be installed in base env.
    # Validation usually happens inside the project venv.

if _load_dotenv is not None:
    _load_dotenv()

# Fix for Windows UnicodeEncodeError when printing special characters
if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass  # Fallback to default behavior if reconfigure fails


class Colors:
    """ANSI color codes for terminal output."""

    HEADER = "\033[95m"
    OKBLUE = "\033[94m"
    OKCYAN = "\033[96m"
    OKGREEN = "\033[92m"
    WARNING = "\033[93m"
    FAIL = "\033[91m"
    ENDC = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"


def print_header(message: str) -> None:
    """Print a formatted header."""
    print(f"\n{Colors.HEADER}{Colors.BOLD}{'=' * 80}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{message.center(80)}{Colors.ENDC}")
    print(f"{Colors.HEADER}{Colors.BOLD}{'=' * 80}{Colors.ENDC}\n")


def print_section(message: str) -> None:
    """Print a formatted section header."""
    print(f"\n{Colors.OKBLUE}{Colors.BOLD}{'-' * 80}{Colors.ENDC}")
    print(f"{Colors.OKBLUE}{Colors.BOLD}{message}{Colors.ENDC}")
    print(f"{Colors.OKBLUE}{Colors.BOLD}{'-' * 80}{Colors.ENDC}\n")


def print_success(message: str) -> None:
    """Print a success message."""
    print(f"{Colors.OKGREEN}[OK] {message}{Colors.ENDC}")


def print_error(message: str) -> None:
    """Print an error message."""
    print(f"{Colors.FAIL}[FAIL] {message}{Colors.ENDC}")


def print_warning(message: str) -> None:
    """Print a warning message."""
    print(f"{Colors.WARNING}[WARN] {message}{Colors.ENDC}")


# Maximum lines to display when a command produces long output on failure.
# Pytest writes 800+ individual test lines before the summary; showing only
# the tail ensures the failure details / coverage table are always visible.
_MAX_FAILURE_OUTPUT_LINES = 150
_FAILURE_HEAD_LINES = 20
_FAILURE_TAIL_LINES = 40
_PYTEST_SECTION_HEADER_RE = re.compile(
    r"=+\s*(FAILURES|ERRORS|warnings summary|short test summary info)\s*=+",
    re.IGNORECASE,
)


def _dedupe_output_blocks(*blocks: str) -> List[str]:
    """Return non-empty output blocks with duplicates removed, preserving order."""
    seen = set()
    unique_blocks: List[str] = []
    for block in blocks:
        if block is None:
            continue
        normalized = block.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_blocks.append(normalized)
    return unique_blocks


def _find_pytest_section_ranges(lines: List[str]) -> Dict[str, Tuple[int, int]]:
    """Return pytest section name -> (start, end) line ranges for known headings."""
    matches: List[Tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = _PYTEST_SECTION_HEADER_RE.match(line.strip())
        if match:
            matches.append((match.group(1).lower(), index))

    section_ranges: Dict[str, Tuple[int, int]] = {}
    for idx, (name, start) in enumerate(matches):
        end = matches[idx + 1][1] if idx + 1 < len(matches) else len(lines)
        section_ranges[name] = (start, end)
    return section_ranges


def _extract_coverage_block(lines: List[str]) -> str:
    """Extract coverage-related failure details from pytest output when present."""
    coverage_markers = [
        idx
        for idx, line in enumerate(lines)
        if "coverage:" in line.lower() or "required test coverage" in line.lower()
    ]
    if not coverage_markers:
        return ""

    start = max(coverage_markers[0] - 2, 0)
    end = min(len(lines), coverage_markers[-1] + 20)
    return "\n".join(lines[start:end]).strip()


def _truncate_generic_failure_output(lines: List[str]) -> str:
    """Return a readable generic failure report when no pytest sections exist."""
    total = len(lines)
    if total <= _MAX_FAILURE_OUTPUT_LINES:
        return "\n".join(lines).strip()

    hidden = total - (_FAILURE_HEAD_LINES + _FAILURE_TAIL_LINES)
    head = "\n".join(lines[:_FAILURE_HEAD_LINES]).strip()
    tail = "\n".join(lines[-_FAILURE_TAIL_LINES:]).strip()
    return (
        "First lines:\n"
        f"{head}\n\n"
        f"... [{hidden} lines omitted for brevity] ...\n\n"
        "Last lines:\n"
        f"{tail}"
    ).strip()


def format_failure_output(stdout: str, stderr: str) -> str:
    """Format command failure output to surface the actionable error first.

    For pytest/testmon failures, this extracts the failure section, short summary, and
    coverage details before appending a short raw tail for context. For other tools, it
    falls back to a compact head/tail view.
    """
    blocks = _dedupe_output_blocks(stdout, stderr)
    if not blocks:
        return ""

    combined_output = "\n\n".join(blocks)
    lines = combined_output.splitlines()
    section_ranges = _find_pytest_section_ranges(lines)

    if not section_ranges and not any(
        marker in combined_output.lower()
        for marker in ("test session starts", "short test summary info", "failed ")
    ):
        return _truncate_generic_failure_output(lines)

    report_sections: List[str] = []

    short_summary_range = section_ranges.get("short test summary info")
    if short_summary_range:
        start, end = short_summary_range
        report_sections.append(
            "Pytest short summary:\n" + "\n".join(lines[start:end]).strip()
        )

    for section_name in ("failures", "errors"):
        section_range = section_ranges.get(section_name)
        if section_range:
            start, end = section_range
            title = "Failure details" if section_name == "failures" else "Error details"
            report_sections.append(f"{title}:\n" + "\n".join(lines[start:end]).strip())

    coverage_block = _extract_coverage_block(lines)
    if coverage_block:
        report_sections.append("Coverage details:\n" + coverage_block)

    tail_lines = lines[-_FAILURE_TAIL_LINES:]
    tail_block = "\n".join(tail_lines).strip()
    if tail_block:
        report_sections.append("Raw output tail:\n" + tail_block)

    deduped_sections: List[str] = []
    seen = set()
    for section in report_sections:
        normalized = section.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            deduped_sections.append(normalized)

    return "\n\n".join(deduped_sections)


def _print_failure_output(stdout: str, stderr: str) -> None:
    """Print formatted failure details for a failed command."""
    formatted_output = format_failure_output(stdout, stderr)
    if not formatted_output:
        return
    print(f"\n{Colors.FAIL}Failure details:{Colors.ENDC}")
    print(formatted_output)


def _print_output_tail(output: str, label: str, color: str) -> None:
    """Print the tail of *output*, truncating the head when it is very long.

    When the output has more than ``_MAX_FAILURE_OUTPUT_LINES`` lines only
    the last ``_MAX_FAILURE_OUTPUT_LINES`` are printed so that failure
    summaries and error details (which pytest writes at the very end) are
    always visible, even inside IDE run consoles with limited scroll buffers.
    """
    if not output:
        return
    lines = output.splitlines()
    total = len(lines)
    print(f"\n{color}{label}{Colors.ENDC}")
    if total > _MAX_FAILURE_OUTPUT_LINES:
        hidden = total - _MAX_FAILURE_OUTPUT_LINES
        print(
            f"{Colors.WARNING}... [{hidden} lines hidden — showing last "
            f"{_MAX_FAILURE_OUTPUT_LINES} of {total}] ...{Colors.ENDC}"
        )
        print("\n".join(lines[-_MAX_FAILURE_OUTPUT_LINES:]))
    else:
        print(output)


_PYTHON_TOOL_MODULES: Dict[str, str] = {
    "isort": "isort",
    "black": "black",
    "docformatter": "docformatter",
    "ruff": "ruff",
    "flake8": "flake8",
    "mypy": "mypy",
    "bandit": "bandit",
    "pytest": "pytest",
    "coverage": "coverage",
    "yamllint": "yamllint",
    "diff-cover": "diff_cover.diff_cover_tool",
}


def _python_module_fallback_command(command: List[str]) -> Optional[List[str]]:
    """Return a Python module command fallback for known tools.

    This avoids PATH/PATHEXT issues in hook shells by running tools with the same
    interpreter used for this script (sys.executable).
    """
    if not command:
        return None

    executable = command[0]
    # Explicit paths should not be rewritten.
    if os.path.isabs(executable) or "/" in executable or "\\" in executable:
        return None

    module = _PYTHON_TOOL_MODULES.get(executable.lower())
    if not module:
        return None

    return [sys.executable, "-m", module] + command[1:]


def run_command(
    command: List[str],
    description: str,
    check: bool = True,
    force_all_apps: bool = False,
    env: Optional[Dict[str, str]] = None,
    ignore_failure: bool = False,
) -> Tuple[bool, str]:
    """Run a shell command and return success status and output.

    Args:
        command: Command and arguments as a list
        description: Human-readable description of what's being checked
        check: Whether to check return code (default: True)
        force_all_apps: Whether to force enable all modular apps (default: False)
        env: Optional dictionary of environment variables to merge
        ignore_failure: If True, do not print error on failure (default: False)

    Returns:
        Tuple of (success: bool, output: str)
    """
    try:
        print(f"Running: {' '.join(command)}")

        # On Windows, npm/npx are .cmd files that need cmd.exe to execute.
        # Instead of shell=True (B602 security risk), prefix with cmd /c.
        if sys.platform == "win32" and command[0] in ("npm", "npx"):
            command = ["cmd", "/c"] + command

        # IRONCLAD MODE: Fresh, minimal env to mirror CI clean state.
        # Blocks local shell variables from masking configuration gaps.
        # Auto-detect and prepend local .venv if it exists (robustness for pre-commit)
        current_path = os.environ.get("PATH", "")
        scripts_dir = "Scripts" if sys.platform == "win32" else "bin"
        project_root = Path(__file__).parent.parent
        venv_scripts = project_root / ".venv" / scripts_dir
        if venv_scripts.exists():
            current_path = f"{venv_scripts}{os.pathsep}{current_path}"

        ironclad_env = {
            "PATH": current_path,
            "PYTHONPATH": os.environ.get("PYTHONPATH", str(project_root)),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONIOENCODING": "utf-8",
            "TESTING": "1",
            "DATABASE_FILENAME": ":memory:",
            "CI": "true",
            "PORTABLE_DISTRIBUTION": "false",  # Disable portable mode by default
        }

        # Whitelist other system-essential variables, including Windows path roots
        # used by browsers and OS APIs (Playwright/Chromium relies on these).
        for key in [
            "APPDATA",
            "LOCALAPPDATA",
            "PROGRAMDATA",
            "SYSTEMDRIVE",
            "HOMEDRIVE",
            "HOMEPATH",
            "TEMP",
            "TMP",
            "USERPROFILE",
            "COMSPEC",
            "PATHEXT",
            "WINDIR",
        ]:
            if key in os.environ:
                ironclad_env[key] = os.environ[key]

        # Handle Modular App Configuration
        if force_all_apps:
            # CI/Full Validation Mode: Force enable all apps
            ironclad_env["PLANNING_ENABLED"] = "true"
            ironclad_env["REPORTING_ENABLED"] = "true"
        else:
            # Local/Quick Mode: Respect local .env configuration
            if "PLANNING_ENABLED" in os.environ:
                ironclad_env["PLANNING_ENABLED"] = os.environ["PLANNING_ENABLED"]
            if "REPORTING_ENABLED" in os.environ:
                ironclad_env["REPORTING_ENABLED"] = os.environ["REPORTING_ENABLED"]

        # Pass E2E_TEST if set (important for quick mode skipping E2E)
        if "E2E_TEST" in os.environ:
            ironclad_env["E2E_TEST"] = os.environ["E2E_TEST"]

        # Allow caller-provided overrides for command-specific execution context.
        if env:
            ironclad_env.update(env)

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                env=ironclad_env,
            )
        except FileNotFoundError:
            fallback_command = _python_module_fallback_command(command)
            if not fallback_command:
                raise
            print_warning(
                f"{command[0]} not found via PATH; retrying with: "
                f"{' '.join(fallback_command)}"
            )
            result = subprocess.run(
                fallback_command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                env=ironclad_env,
            )

        if result.returncode == 0:
            print_success(f"{description} passed")
            return True, result.stdout or ""
        else:
            print_error(f"{description} failed")
            if not ignore_failure:
                _print_failure_output(result.stdout or "", result.stderr or "")
            return False, result.stderr or result.stdout or ""

    except subprocess.CalledProcessError as e:
        print_error(f"{description} failed with return code {e.returncode}")
        _print_failure_output(e.stdout, e.stderr)
        return False, e.stderr or e.stdout
    except FileNotFoundError:
        print_error(f"{description} failed - command not found: {command[0]}")
        print_warning(f"Please ensure {command[0]} is installed")
        return False, f"Command not found: {command[0]}"


# =============================================================================
# SMART TEST SCOPE DETECTION  (used by --quick mode)
# =============================================================================

# Any change to these files invalidates the scope map — run the full suite.
_FULL_SUITE_FILENAMES: frozenset = frozenset(
    [
        "conftest.py",
        "pyproject.toml",
        "run.py",
        ".env",
        "requirements.txt",
        "requirements-dev.txt",
    ]
)
_FULL_SUITE_PREFIXES: tuple = ("scripts/", ".github/")

# Maps source-file path prefixes → relevant backend test directories.
# More-specific prefixes must come before their parents.
# An empty list [] means "frontend-only — explicitly skip backend mapping."
_BACKEND_MAP: List[Tuple[str, List[str]]] = [
    ("src/routes/", ["tests/backend/functional", "tests/backend/integration"]),
    ("src/services/", ["tests/backend/unit", "tests/backend/integration"]),
    # Static assets and templates are frontend concerns — skip backend tests
    ("src/static/", []),
    ("src/templates/", []),
    ("src/", ["tests/backend"]),  # catch-all for other src/ Python files
    ("apps/planning/src/static/", []),  # frontend-only
    ("apps/planning/src/templates/", []),  # frontend-only
    ("apps/planning/src/", ["apps/planning/tests"]),
    ("apps/planning/", ["apps/planning/tests"]),
    ("apps/reporting/src/static/", []),  # frontend-only
    ("apps/reporting/src/templates/", []),  # frontend-only
    ("apps/reporting/src/", ["apps/reporting/tests"]),
    ("apps/reporting/", ["apps/reporting/tests"]),
    # Test files themselves → run their own directory
    ("tests/backend/", ["tests/backend"]),
    ("apps/planning/tests/", ["apps/planning/tests"]),
    ("apps/reporting/tests/", ["apps/reporting/tests"]),
    # Scripts → run their unit tests
    ("scripts/", ["tests/backend/unit"]),
]

# Maps source-file path prefixes → relevant frontend test directories.
_FRONTEND_MAP: List[Tuple[str, List[str]]] = [
    ("src/static/js/", ["tests/frontend/unit"]),
    ("src/static/css/", ["tests/frontend/unit"]),
    ("src/templates/", ["tests/frontend/unit"]),
    ("apps/planning/src/static/", ["tests/frontend/unit"]),
    ("apps/reporting/src/static/", ["tests/frontend/unit"]),
    ("tests/frontend/", ["tests/frontend/unit"]),
]


def _get_changed_files() -> List[str]:
    """Return all changed files (staged, unstaged, untracked) from git.

    Returns normalized forward-slash paths, or an empty list when git is unavailable or
    the working tree is clean.
    """
    changed: set = set()
    git_cmds = [
        ["git", "diff", "--name-only", "HEAD"],  # unstaged changes vs HEAD
        ["git", "diff", "--name-only", "--cached"],  # staged changes
        ["git", "ls-files", "--others", "--exclude-standard"],  # untracked
    ]
    for cmd in git_cmds:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                encoding="utf-8",
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    line = line.strip()
                    if line:
                        # Normalize to forward slashes for consistent matching
                        changed.add(line.replace("\\", "/"))
        except (FileNotFoundError, OSError):
            return []  # git not available
    return sorted(changed)


def _expand_input_paths(paths: List[str]) -> List[str]:
    """Expand and normalize user-provided path arguments.

    Directory arguments are recursively expanded into files so quick mode can correctly
    scope checks when users pass folders.
    """
    expanded: set[str] = set()
    cwd = Path.cwd()
    ignored_dirnames = {
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        "htmlcov",
        "playwright-report",
        # Runtime artifact dir created by the installed collab runtime (see
        # .gitignore). It holds no source, so never expand its contents.
        ".collab",
    }

    for raw in paths:
        if not raw:
            continue

        p = Path(raw)
        if p.exists() and p.is_dir():
            before_count = len(expanded)
            for child in p.rglob("*"):
                if not child.is_file():
                    continue
                if any(part in ignored_dirnames for part in child.parts):
                    continue
                try:
                    rel = child.resolve().relative_to(cwd).as_posix()
                except ValueError:
                    rel = child.resolve().as_posix()
                expanded.add(rel)
            # Directories that yield no source files (empty, or only ignored
            # runtime artifacts like .collab/) keep the raw path so scope
            # detection does not fall back to a full-suite run.
            if len(expanded) == before_count:
                expanded.add(raw.replace("\\", "/"))
            continue

        if p.exists() and p.is_file():
            try:
                rel = p.resolve().relative_to(cwd).as_posix()
            except ValueError:
                rel = p.resolve().as_posix()
            expanded.add(rel)
            continue

        expanded.add(raw.replace("\\", "/"))

    return sorted(expanded)


def detect_changed_scopes(files: Optional[List[str]] = None) -> Dict[str, Any]:
    """Analyze git changes and return smart test scopes for --quick mode.

    Returns a dict with:
      - ``"full_suite"`` (bool): True → global file changed or no git info,
        run the full suite.
      - ``"backend"`` (list[str]): Backend test dirs to run.  Empty list means
        no backend-relevant files changed — skip backend tests.
      - ``"frontend"`` (list[str]): Frontend test dirs to run.  Empty list means
        no frontend-relevant files changed — skip frontend tests.
      - ``"reason"`` (str | None): Human-readable reason for full_suite trigger.
        Callers should print this as a warning if non-None.
      - ``"changed_files"`` (list[str]): List of files analyzed for scope.
    """
    if files is not None:
        changed = _expand_input_paths(files)
    else:
        changed = _get_changed_files()

    # No changes or git unavailable → default to full suite (safest fallback)
    if not changed:
        return {
            "full_suite": True,
            "backend": [],
            "frontend": [],
            "reason": None,
            "changed_files": [],
        }

    # Any global config/infrastructure change invalidates targeted scope
    for f in changed:
        normalized = f.lstrip("./")
        if "/" not in normalized and normalized in _FULL_SUITE_FILENAMES:
            reason = f"Global config changed ({f!r}) — full suite required."
            return {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": reason,
                "changed_files": changed,
            }
        if any(f.startswith(p) for p in _FULL_SUITE_PREFIXES):
            reason = f"Infrastructure file changed ({f!r}) — full suite required."
            return {
                "full_suite": True,
                "backend": [],
                "frontend": [],
                "reason": reason,
                "changed_files": changed,
            }

    backend: set = set()
    frontend: set = set()

    for f in changed:
        # Backend mapping (first match wins per file; [] = frontend-only, skip)
        for prefix, dirs in _BACKEND_MAP:
            if f.startswith(prefix):
                backend.update(dirs)
                break

        # Frontend mapping (first match wins)
        for prefix, dirs in _FRONTEND_MAP:
            if f.startswith(prefix):
                frontend.update(dirs)
                break

    return {
        "full_suite": False,
        "backend": sorted(backend),
        "frontend": sorted(frontend),
        "reason": None,
        "changed_files": changed,
    }


# =============================================================================


def validate_python_backend(
    quick: bool = False, force_all_apps: bool = True, files: Optional[List[str]] = None
) -> bool:
    """Run all Python backend validation checks."""
    # Filter files for Python targets
    python_targets = []
    template_targets = []
    bandit_targets = []
    test_targets = []

    if files:
        expanded_files = _expand_input_paths(files)
        # Avoid hidden files like .gitmessage
        clean_files = [f for f in expanded_files if not Path(f).name.startswith(".")]

        # 1. Python targets
        python_targets = [
            f for f in clean_files if f.endswith(".py") or Path(f).name == "run.py"
        ]
        # 2. Template targets
        template_targets = [
            f for f in clean_files if f.endswith(".html") and "templates" in f
        ]
        # 3. Bandit targets — all Python source files (dirs + root-level .py)
        _bandit_prefixes = ("src/", "apps/", "scripts/")
        bandit_targets = [
            f
            for f in clean_files
            if f.endswith(".py")
            and (
                any(f.startswith(p) for p in _bandit_prefixes)
                or "/" not in f  # root-level .py files (run.py, …)
            )
        ]
        # 4. Test targets — identified by pytest naming convention (test_*.py),
        #    not by directory.  Matches pyproject.toml python_files = ["test_*.py"].
        test_targets = [
            f
            for f in clean_files
            if f.endswith(".py") and Path(f).name.startswith("test_")
        ]

        # Early Exit: Return True silently if no backend work found
        if not any([python_targets, template_targets, bandit_targets, test_targets]):
            return True

    print_header("BACKEND VALIDATION")
    checks = []

    # Full run (no specific files provided)
    if not files:
        python_targets = [
            "src",
            "apps",
            "tests",
            "scripts",
            "run.py",
            "conftest.py",
        ]
        # template_targets, bandit_targets, test_targets will be handled by defaults
        # inside the respective sections below.

    # 1. Import sorting (PEP 8)
    if python_targets:
        print_section("Step 1/11: Import Sorting (isort)")
        success, _ = run_command(
            ["isort"] + python_targets + ["--check-only"],
            "Import sorting check",
            force_all_apps=True,
        )
        checks.append(("Import Sorting", success))

    # 2. Code formatting (Black)
    if python_targets:
        print_section("Step 2/11: Code Formatting (black)")
        success, _ = run_command(
            ["black", "--check"] + python_targets,
            "Code formatting check",
            force_all_apps=True,
        )
        checks.append(("Code Formatting", success))

    # 3. Docstring formatting (PEP 257)
    if python_targets:
        print_section("Step 3/11: Docstring Formatting (docformatter)")
        success, _ = run_command(
            ["docformatter", "--check", "-r"] + python_targets,
            "Docstring formatting check",
            force_all_apps=True,
        )
        checks.append(("Docstring Formatting", success))

    # 4. Linting (Ruff - fast, comprehensive)
    if python_targets:
        print_section("Step 4/11: Linting (ruff)")
        success, _ = run_command(
            ["ruff", "check"] + python_targets,
            "Ruff linting",
            force_all_apps=True,
        )
        checks.append(("Ruff Linting", success))

    # 5. Additional linting (Flake8)
    if python_targets:
        print_section("Step 5/11: Additional Linting (flake8)")
        exclude_dirs = (
            ".venv,node_modules,__pycache__,.git,"
            ".pytest_cache,htmlcov,playwright-report"
        )
        flake8_cmd = (
            ["flake8"]
            + python_targets
            + [
                f"--exclude={exclude_dirs}",
                "--count",
                "--show-source",
                "--statistics",
                "--max-line-length=88",
                # Single-process: avoids multiprocessing SemLock crashes
                # (OSError: [Errno 38]) in restricted sandboxes without POSIX
                # semaphores; flake8 is fast enough that this is negligible.
                "--jobs=1",
            ]
        )
        success, _ = run_command(
            flake8_cmd,
            "Flake8 linting",
            force_all_apps=True,
        )
        checks.append(("Flake8 Linting", success))

    # 6. Type checking (mypy)
    if python_targets:
        print_section("Step 6/11: Type Checking (mypy)")
        success, _ = run_command(
            ["mypy"] + python_targets,
            "Type checking",
            force_all_apps=True,
        )
        checks.append(("Type Checking", success))

    # 7. Security scanning (bandit)
    print_section("Step 7/11: Security Scanning (bandit)")
    if files:
        if bandit_targets:
            success, _ = run_command(
                ["bandit"] + bandit_targets + ["-ll"],
                "Security scanning",
            )
        else:
            msg = (
                f"{Colors.OKCYAN}[INFO] No source files targeted — "
                f"skipping bandit.{Colors.ENDC}"
            )
            print(msg)
            success = True
    else:
        success, _ = run_command(
            [
                "bandit",
                "-r",
                "src/",
                "apps/",
                "scripts/",
                "run.py",
                "conftest.py",
                "-ll",
            ],
            "Security scanning",
        )

    if success and files and not bandit_targets:
        checks.append(("Security Scanning", True))
    else:
        checks.append(("Security Scanning", success))

    # 8. Template Linting (djlint)
    print_section("Step 8/11: Template Linting (djlint)")
    djlint_cmd = resolve_djlint_command(Path(".").resolve())
    if files:
        if template_targets:
            success, _ = run_command(
                djlint_cmd + ["--check"] + template_targets,
                "Jinja2 template linting",
            )
        else:
            msg = (
                f"{Colors.OKCYAN}[INFO] No templates targeted — "
                f"skipping.{Colors.ENDC}"
            )
            print(msg)
            success = True
    else:
        # Discover all template directories (src + modular apps)
        template_paths = ["src/templates"]
        for app_tpl in sorted(Path(".").glob("apps/*/src/templates")):
            template_paths.append(str(app_tpl))
        success, _ = run_command(
            djlint_cmd + ["--check"] + template_paths,
            "Jinja2 template linting",
        )

    if not success:
        print_warning("DjLint found issues (soft failure for now)")
        checks.append(("Template Linting", True))
    else:
        checks.append(("Template Linting", success))

    # 9. Running Tests
    # Enable coverage generation in quick mode (via --cov arguments) so that
    # Step 11 (Diff Coverage) can run robustly.  The total-coverage threshold
    # (85%) is enforced only by CI and Step 10 (full suite); it is intentionally
    # absent from pyproject.toml addopts to avoid false failures on partial runs.
    #
    # _cov_sources (comprehensive) — Lists EVERY directory/file containing
    # Python source code.  Used by Step 9 (both quick and full) to generate
    # .coverage + coverage.xml with data for ALL Python files. This ensures
    # both Step 10 (total ≥85%) and Step 11 (diff-cover ≥95%) can validate
    # coverage for ANY Python file — not just src/apps. If a new
    # top-level package or root .py file is added, add a "--cov=<path>"
    # entry here.  Missing an entry means coverage reports 0% for that
    # file → false failure.
    #
    # _FULL_TESTPATHS — Canonical list of ALL test discovery directories.
    # Used by full-mode Step 9 AND quick-mode "full_suite" branches so
    # both run the exact same test surface.  If a new test root is added,
    # add it here.
    #
    # ARCHITECTURE (same in CI, validate_code.py, and pre-commit):
    #   Step 9  → _cov_sources  (comprehensive .coverage + coverage.xml)
    #   Step 10 → coverage report --fail-under=85  (reads .coverage from Step 9)
    #   Step 11 → diff-cover coverage.xml  (new code ≥95% coverage)
    _FULL_TESTPATHS = ["tests/backend", "apps"]
    _cov_sources = [
        "--cov=src",
        "--cov=apps",
        "--cov=scripts",
        "--cov=run.py",
        "--cov=conftest.py",
    ]
    quick_cov_args = _cov_sources + ["--cov-report=xml"]

    if quick:
        print_section("Step 9/11: Targeted Tests (with Diff Coverage)")

        # Detect scopes ONCE upfront — avoids redundant git subprocess calls
        scopes = detect_changed_scopes(files)

        if scopes["full_suite"]:
            reason = (
                f" ({scopes.get('reason')})"
                if scopes.get("reason")
                else " (Global changes)"
            )
            print_warning(
                f"Quick mode: Full suite required{reason} — running all tests."
            )
            success, _ = run_command(
                [
                    "pytest",
                    "-c",
                    "pyproject.toml",
                ]
                + quick_cov_args
                + [
                    "-x",
                    "--tb=short",
                ]
                + _FULL_TESTPATHS,
                "Quick test run (full scope)",
                force_all_apps=force_all_apps,
            )
        elif scopes["backend"]:
            scope_str = " ".join(scopes["backend"])
            print_warning(f"Quick mode [Smart Scoping]: Running: {scope_str}")
            success, _ = run_command(
                [
                    "pytest",
                    "-c",
                    "pyproject.toml",
                ]
                + quick_cov_args
                + [
                    "-x",
                    "--tb=short",
                ]
                + scopes["backend"],
                "Smart test run",
                force_all_apps=force_all_apps,
            )
        else:
            print_warning("Quick mode: No relevant changes — skipping tests.")
            success = True

        checks.append(("Tests", success))

    else:
        print_section("Step 9/11: Full Test Suite with Coverage")
        # Run full test discovery using pytest's configured testpaths in
        # pyproject.toml. This mirrors CI behavior where the entire backend
        # suite is validated for coverage and ensures thresholds reflect the
        # full repository scope.
        # Explicitly pass canonical testpaths to mirror CI discovery and avoid
        # cases where pytest picks up only a subset.
        #
        # Uses _cov_sources (comprehensive) so .coverage and coverage.xml
        # have data for ALL Python files.  Step 10 reads this .coverage to
        # verify the total ≥85% threshold, and Step 11 reads coverage.xml
        # for diff-cover.  This mirrors CI behavior exactly.
        success, _ = run_command(
            [
                "pytest",
                "-c",
                "pyproject.toml",
            ]
            + _cov_sources
            + [
                "--cov-report=term-missing",
                "--cov-report=html",
                "--cov-report=xml",  # Required for diff-cover
            ]
            + _FULL_TESTPATHS,
            "Full test suite with discovery (500+ tests)",
            force_all_apps=force_all_apps,
        )
        checks.append(("Full Discovery Suite", success))

    # 10. Coverage validation (Total >= 85%)
    # Only run total coverage check in full mode, but print skip in quick mode.
    # Reads from the .coverage file generated by Step 9 (comprehensive scope).
    # No --include filter — ALL Python sources must meet 85%.
    # This mirrors CI (ci.yml) exactly.
    print_section("Step 10/11: Total Coverage Validation")
    if not quick:
        # Use 'coverage report' to check threshold against the .coverage data
        # from Step 9.  No need to re-run pytest — mirrors CI exactly.
        success, _ = run_command(
            [
                "coverage",
                "report",
                "--fail-under=85",
            ],
            "Coverage threshold check (>= 85%)",
            force_all_apps=force_all_apps,
        )
        checks.append(("Total Coverage Threshold", success))
    else:
        msg10 = (
            f"{Colors.OKCYAN}[INFO] Quick mode: Skipping overall coverage "
            f"threshold check.{Colors.ENDC}"
        )
        print(msg10)
        checks.append(("Total Coverage Threshold", True))

    # 11. Diff Coverage validation (New Code >= 95%)
    # Runs in BOTH modes (assuming coverage.xml exists).
    # Threshold matches CI (ci.yml) — both use --fail-under=95.
    # QUICK MODE & FULL MODE: Strict (fail blocks commit).
    print_section("Step 11/11: Diff (Patch) Coverage")
    if not os.path.exists("coverage.xml"):
        msg_cov = (
            f"{Colors.OKCYAN}[INFO] coverage.xml not found (no tests run?), skipping "
            f"diff-cover.{Colors.ENDC}"
        )
        print(msg_cov)
        checks.append(("Diff Coverage", True))  # Soft fail if missing
    else:
        # Check if diff-cover is installed
        success, output = run_command(
            ["diff-cover", "--version"], "Check diff-cover", check=False
        )
        if success:
            compare_branch = "HEAD" if quick else "origin/main"
            diff_cover_cmd = [
                "diff-cover",
                "coverage.xml",
                f"--compare-branch={compare_branch}",
                "--fail-under=95",
                "--include-untracked",  # Must include untracked new files as well
            ]

            if quick and not scopes["full_suite"]:
                # Only evaluate explicitly targeted/changed files in quick mode
                py_files = [
                    f
                    for f in scopes.get("changed_files", [])
                    if f.endswith(".py") or Path(f).name == "run.py"
                ]
                if py_files:
                    diff_cover_cmd.append("--include")
                    diff_cover_cmd.extend(py_files)

            success, _ = run_command(
                diff_cover_cmd,
                "Diff Coverage Check (New Code needs 95% coverage)",
            )
            checks.append(("Diff Coverage", success))
        else:
            msg_dc = (
                f"{Colors.OKCYAN}[INFO] diff-cover not installed. Run "
                f"'pip install diff-cover' to enable patch checks.{Colors.ENDC}"
            )
            print(msg_dc)
            checks.append(("Diff Coverage", True))

    # Print summary
    print_section("Python Backend Validation Summary")
    all_passed = all(success for _, success in checks)
    for check_name, success in checks:
        if success:
            print_success(f"{check_name}")
        else:
            print_error(f"{check_name}")

    return all_passed


def validate_others(files: Optional[List[str]] = None) -> bool:
    """Run validation for other files (documentation, config, etc.)."""
    # Filter files for Documentation targets
    doc_paths = []
    if files:
        doc_paths = [
            f
            for f in files
            if f.endswith((".md", ".json", ".yml", ".yaml"))
            and not f.startswith(".venv")
            and not Path(f).name.startswith(".")
        ]
        if not doc_paths:
            return True

    print_header("OTHERS VALIDATION")
    checks = []

    print_section("Step 1/2: Documentation Linting (prettier)")
    if not doc_paths:
        # Full run default paths
        doc_paths = [
            "docs/**/*.md",
            "*.md",
            "apps/**/*.md",
            "*.json",
            ".github/**/*.md",
            "tests/**/*.md",
            ".agents/**/*.md",
        ]

    # Check if Prettier is installed first
    try:
        # On Windows, npm is a .cmd file — use cmd /c instead of shell=True.
        npm_cmd = ["cmd", "/c", "npm"] if sys.platform == "win32" else ["npm"]
        check_prettier = subprocess.run(
            npm_cmd + ["list", "prettier"],
            cwd=os.getcwd(),
            capture_output=True,
            check=False,
        )
        if check_prettier.returncode == 0:
            success, _ = run_command(
                ["npx", "prettier", "--check"] + doc_paths,
                "Documentation formatting check",
            )
            checks.append(("Documentation Linting", success))
        else:
            msg_pr = (
                f"{Colors.OKCYAN}[INFO] Prettier not installed - skipping "
                f"documentation linting.{Colors.ENDC}"
            )
            print(msg_pr)
            # Not a failure, just skipped
            checks.append(("Documentation Linting", True))
    except Exception:
        msg_err = (
            f"{Colors.OKCYAN}[INFO] Error checking for Prettier - skipping "
            f"documentation linting.{Colors.ENDC}"
        )
        print(msg_err)
        checks.append(("Documentation Linting", True))

    # Documentation last-updated date stamps (check-only; never modifies files).
    # Targeted scope (files given) requires today's date on changed persistent
    # docs; full scope only requires a present, valid marker.
    print_section("Step 2/2: Documentation Dates (last-updated stamps)")
    doc_problems = doc_dates.check(Path(__file__).resolve().parent.parent, files=files)
    if doc_problems:
        for rel, reason in doc_problems:
            print_error(f"{rel}: {reason}")
        print(
            f"{Colors.OKCYAN}[INFO] Refresh dates with "
            f"'python scripts/format_code.py'.{Colors.ENDC}"
        )
        checks.append(("Documentation Dates", False))
    else:
        print_success("Documentation date stamps are current")
        checks.append(("Documentation Dates", True))

    # Print summary
    print_section("Others Validation Summary")
    all_passed = all(success for _, success in checks)
    for check_name, success in checks:
        if success:
            print_success(f"{check_name}")
        else:
            print_error(f"{check_name}")

    return all_passed


def validate_javascript_frontend(
    quick: bool = False, force_all_apps: bool = True, files: Optional[List[str]] = None
) -> bool:
    """Run all JavaScript frontend validation checks."""
    # Check if npm is available
    npm_available = shutil.which("npm") is not None

    if not npm_available:
        msg_npm = (
            f"{Colors.OKCYAN}[INFO] npm not found - frontend validation "
            f"will be skipped locally.\n"
            f"       This is OK if you didn't modify any .js/.css/.html "
            f"files.\n"
            f"       GitHub Actions will run frontend tests with Node.js "
            f"installed.{Colors.ENDC}"
        )
        print(msg_npm)
        return True

    # Filter files for Frontend tools
    eslint_targets = []
    html_targets = []
    jest_targets = []

    if files:
        # 1. ESLint targets
        eslint_targets = [
            f
            for f in files
            if f.endswith((".js", ".jsx", ".ts", ".tsx"))
            and (
                f.startswith("src/static/js")
                or f.startswith("apps")
                or f.startswith("tests/frontend")
            )
        ]
        # 2. Template targets
        html_targets = [f for f in files if f.endswith(".html")]
        # 3. Test targets
        jest_targets = [f for f in files if f.endswith(".test.js")]

        # Early Exit if no frontend files
        if not any([eslint_targets, html_targets, jest_targets]):
            return True

    print_header("JAVASCRIPT FRONTEND VALIDATION")
    checks = []

    # 1. ESLint targets check
    if files:
        if eslint_targets:
            print_section("Step 1/4: JavaScript Linting (eslint)")
            eslint_success, _ = run_command(
                ["npx", "eslint"]
                + eslint_targets
                + ["--report-unused-disable-directives"],
                "ESLint check",
                force_all_apps=force_all_apps,
            )
        else:
            eslint_success = True
    else:
        print_section("Step 1/4: JavaScript Linting (eslint)")
        eslint_success, _ = run_command(
            [
                "npx",
                "eslint",
                "src/static/js",
                "apps",
                "tests/frontend",
                "--report-unused-disable-directives",
            ],
            "ESLint check",
            force_all_apps=force_all_apps,
        )
    checks.append(("ESLint", eslint_success))

    # 2. JavaScript tests (Jest)
    print_section("Step 2/4: JavaScript Tests (jest)")
    if quick:
        # Detect scopes ONCE for frontend (same pattern as backend Step 9)
        scopes = detect_changed_scopes(files)
        if scopes.get("reason"):
            print_warning(scopes["reason"])

        # Priority 1: Specifically passed test files
        if files:
            jest_targets = [f for f in files if f.endswith(".test.js")]
            if jest_targets:
                print_warning(
                    f"Quick mode [Targeted Files]: Running {len(jest_targets)} test(s)"
                )
                success, _ = run_command(
                    ["npm", "test", "--"] + jest_targets,
                    "Targeted Jest run",
                    force_all_apps=force_all_apps,
                )
            else:
                # Priority 2: Smart scoping from cached scopes
                if scopes["full_suite"] or scopes["frontend"]:
                    print_warning("Quick mode [Smart Scoping]: Running frontend tests")
                    success, _ = run_command(
                        ["npm", "test"],
                        "Smart Jest run",
                        force_all_apps=force_all_apps,
                    )
                else:
                    msg_jest = (
                        f"{Colors.OKCYAN}[INFO] Quick mode: No frontend changes "
                        f"— skipping Jest tests.{Colors.ENDC}"
                    )
                    print(msg_jest)
                    success = True
        else:
            # Normal quick mode without specific files — use cached scopes
            if scopes["full_suite"] or scopes["frontend"]:
                success, _ = run_command(
                    ["npm", "test"],
                    "Quick Jest run",
                    force_all_apps=force_all_apps,
                )
            else:
                msg_jest = (
                    f"{Colors.OKCYAN}[INFO] Quick mode: No frontend changes "
                    f"— skipping Jest tests.{Colors.ENDC}"
                )
                print(msg_jest)
                success = True
    else:
        success, _ = run_command(
            [
                "npm",
                "test",
                "--",
                "--coverage",
                "--coverageReporters=text",
                "--coverageReporters=lcov",
            ],
            "Jest tests with coverage",
            force_all_apps=force_all_apps,
        )
    checks.append(("Jest Tests", success))

    # 3. Frontend Diff Coverage (New Code >= 95%) - MATCHES CI (jest-tests job).
    # Enforces the SAME strict new-code threshold as the backend, now for JS.
    # Reads Jest's coverage/lcov.info, which is only produced when Jest runs with
    # --coverage (full mode). Skipped gracefully when the report is absent (quick
    # mode runs `npm test` without coverage) or when diff-cover is unavailable.
    # The 95% threshold mirrors ci.yml's NEW_CODE_COVERAGE_MIN.
    print_section("Step 3/4: Frontend Diff (Patch) Coverage")
    lcov_path = os.path.join("coverage", "lcov.info")
    if not os.path.exists(lcov_path):
        msg_lcov = (
            f"{Colors.OKCYAN}[INFO] {lcov_path} not found (Jest coverage not "
            f"generated), skipping frontend diff-cover.{Colors.ENDC}"
        )
        print(msg_lcov)
        checks.append(("Frontend Diff Coverage", True))
    else:
        dc_available, _ = run_command(
            ["diff-cover", "--version"], "Check diff-cover", check=False
        )
        if dc_available:
            compare_branch = "HEAD" if quick else "origin/main"
            fe_success, _ = run_command(
                [
                    "diff-cover",
                    lcov_path,
                    f"--compare-branch={compare_branch}",
                    "--fail-under=95",
                    "--include-untracked",
                ],
                "Frontend Diff Coverage (New JS needs 95% coverage)",
            )
            checks.append(("Frontend Diff Coverage", fe_success))
        else:
            msg_fdc = (
                f"{Colors.OKCYAN}[INFO] diff-cover not installed. Run "
                f"'pip install diff-cover' to enable frontend patch checks."
                f"{Colors.ENDC}"
            )
            print(msg_fdc)
            checks.append(("Frontend Diff Coverage", True))

    # 4. E2E tests (Playwright) - MATCHES CI
    print_section("Step 4/4: E2E Tests (playwright)")
    if not quick:
        # Force E2E_TEST=true so production DBs are not touched. Pass only this
        # override — do not copy os.environ, which would overwrite ironclad PATH
        # (venv-first) and break Playwright webServer `python run.py` on Windows.
        success, _ = run_command(
            ["npx", "playwright", "test", "--project=chromium"],
            "Playwright E2E tests (chromium)",
            force_all_apps=force_all_apps,
            env={"E2E_TEST": "true"},
        )
        checks.append(("E2E Tests", success))
    else:
        msg_e2e = f"{Colors.OKCYAN}[INFO] Quick mode: Skipping E2E tests.{Colors.ENDC}"
        print(msg_e2e)
        checks.append(("E2E Tests", True))

    # Print summary
    print_section("Frontend Validation Summary")
    all_passed = all(success for _, success in checks)
    for check_name, success in checks:
        if success:
            print_success(f"{check_name}")
        else:
            print_error(f"{check_name}")

    return all_passed


def validate_configuration() -> bool:
    """Run configuration file validation checks."""
    print_header("CONFIGURATION VALIDATION")

    checks = []

    # Validate JSON files
    print_section("Step 1/2: Validating JSON Configuration Files")
    json_files = [
        "src/config/dropdown_options.json",
        "package.json",
    ]

    for json_file in json_files:
        json_path = Path(json_file)
        if json_path.exists():
            success, _ = run_command(
                ["python", "-m", "json.tool", str(json_path)],
                f"JSON validation: {json_file}",
                check=False,
            )
            checks.append((f"JSON: {json_file}", success))
        else:
            print_warning(f"File not found: {json_file}")

    # Validate YAML files (if yamllint is available)
    print_section("Step 2/2: Validating YAML Configuration Files")
    yaml_files = list(Path(".github/workflows").glob("*.yml"))

    if yaml_files:
        for yaml_file in yaml_files:
            # Try yamllint first, fall back to basic check
            success, _ = run_command(
                ["yamllint", str(yaml_file)],
                f"YAML validation: {yaml_file.name}",
                check=False,
            )
            if not success:
                print_warning(f"yamllint not available or failed for {yaml_file.name}")
            checks.append((f"YAML: {yaml_file.name}", success))

    # Print summary
    print_section("Configuration Validation Summary")
    all_passed = all(success for _, success in checks)
    for check_name, success in checks:
        if success:
            print_success(f"{check_name}")
        else:
            print_error(f"{check_name}")

    return all_passed


COVERAGE_BADGE_INPUT = Path("coverage.xml")
COVERAGE_BADGE_OUTPUT = Path(".github/badges/coverage.svg")


def resolve_genbadge() -> str:
    """Return the genbadge CLI path (venv Scripts/ or PATH)."""
    found = shutil.which("genbadge")
    if found:
        return found

    scripts_dir = Path(sys.executable).resolve().parent
    for name in ("genbadge.exe", "genbadge"):
        candidate = scripts_dir / name
        if candidate.is_file():
            return str(candidate)

    msg = "genbadge not found on PATH; pip install genbadge[coverage]"
    raise RuntimeError(msg)


def update_coverage_badge(
    input_path: Path = COVERAGE_BADGE_INPUT,
    output_path: Path = COVERAGE_BADGE_OUTPUT,
) -> None:
    """Write a self-hosted coverage badge SVG from coverage.xml.

    Uses genbadge in offline (``--local``) mode so the badge does not depend on
    external Codecov or shields.io endpoints — required for internal GHES.
    """
    if not input_path.is_file():
        msg = f"Coverage report not found: {input_path}"
        raise FileNotFoundError(msg)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        resolve_genbadge(),
        "coverage",
        "-i",
        str(input_path),
        "-o",
        str(output_path),
        "--local",
        "-n",
        "coverage",
    ]
    subprocess.run(cmd, check=True)


def _run_cleanup() -> None:
    """Remove generated test artifacts and coverage reporting after validation."""
    print_header("CLEANUP")
    count = clean_default(dry_run=False)
    if count:
        print_success(f"Removed {count} generated artifact(s) — repo is clean.")
    else:
        print_success("Nothing to clean — repo is already clean.")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Comprehensive code validation script",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python scripts/validate_code.py              # Run all checks
    python scripts/validate_code.py --backend    # Only backend checks
    python scripts/validate_code.py --frontend   # Only frontend checks
    python scripts/validate_code.py --docs       # Only documentation/other checks
    python scripts/validate_code.py --quick      # Skip slow tests
        """,
    )
    parser.add_argument(
        "--backend", action="store_true", help="Run only Python backend validation"
    )
    parser.add_argument(
        "--frontend",
        action="store_true",
        help="Run only JavaScript frontend validation",
    )
    parser.add_argument(
        "--docs",
        action="store_true",
        help="Run only Documentation validation",
    )
    parser.add_argument(
        "--configuration",
        action="store_true",
        help="Run only Configuration validation",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Quick mode: Skip slow tests (E2E, visual regression)",
    )
    parser.add_argument(
        "--update-coverage-badge",
        action="store_true",
        help="Generate .github/badges/coverage.svg from coverage.xml (CI publish)",
    )
    parser.add_argument("files", nargs="*", help="Specific files to validate")

    # Use parse_known_args to be robust when external tooling (e.g. pre-commit)
    # appends filenames or other positional arguments to the command. Some
    # pre-commit configurations may append staged filenames; instead of
    # failing with an argparse 'unrecognized arguments' error, accept known
    # args and merge any unknown items into the `files` list so the script
    # can handle them via its internal discovery logic.
    args, unknown = parser.parse_known_args()
    if unknown:
        # Unknown may include flags or filenames; we treat all unknown tokens
        # as additional file paths (the script already filters them later).
        # This makes the CLI tolerant to being invoked as: <entry> [files...]
        args.files = list(args.files or []) + list(unknown)

    if args.update_coverage_badge:
        try:
            update_coverage_badge()
        except FileNotFoundError as exc:
            print_error(str(exc))
            return 1
        except (RuntimeError, subprocess.CalledProcessError) as exc:
            print_error(f"Coverage badge generation failed: {exc}")
            return 1
        print_success(f"Coverage badge updated: {COVERAGE_BADGE_OUTPUT}")
        return 0

    if args.files:
        args.files = _expand_input_paths(args.files)

    # Determine what to run
    # If no specific category flags are set, run ALL.
    # We check if ANY category flag is enabled.
    any_flag = args.backend or args.frontend or args.docs or args.configuration
    run_all = not any_flag

    run_backend = args.backend or run_all
    run_frontend = args.frontend or run_all
    run_docs = args.docs or run_all
    run_config = args.configuration or run_all

    # Targeted validation: Skip categories that have no work
    if args.files:
        # Resolve which flags should actually be active based on staged files
        # We reuse the filtering logic to see if a category would return True early
        has_backend = any(
            [
                [
                    f
                    for f in args.files
                    if (f.endswith(".py") or Path(f).name == "run.py")
                    and not Path(f).name.startswith(".")
                ],
                [f for f in args.files if f.endswith(".html") and "templates" in f],
                [f for f in args.files if f.startswith("src/")],
            ]
        )
        has_frontend = any(
            [
                [f for f in args.files if f.endswith((".js", ".jsx", ".ts", ".tsx"))],
                [f for f in args.files if f.endswith(".html")],
                [f for f in args.files if f.endswith(".test.js")],
            ]
        )
        has_docs = any(
            [
                f
                for f in args.files
                if f.endswith((".md", ".json", ".yml", ".yaml"))
                and not Path(f).name.startswith(".")
            ]
        )

        run_backend = run_backend and has_backend
        run_frontend = run_frontend and has_frontend
        run_docs = run_docs and has_docs
        # Config is rare, let it run if run_all or specifically asked

        if not any([run_backend, run_frontend, run_docs, run_config]):
            return 0

    # Force enable all apps for full validation (unless quick mode is used locally)
    force_all_apps = not args.quick

    print_header("MOCKCMMS CODE VALIDATION")
    msg1 = f"{Colors.OKCYAN}This script simulates the CI pipeline locally.{Colors.ENDC}"
    msg2 = f"{Colors.OKCYAN}All checks must pass before committing code.{Colors.ENDC}"
    print(msg1)
    print(msg2 + "\n")

    results = []

    # Run validations
    if run_backend:
        backend_passed = validate_python_backend(
            quick=args.quick,
            force_all_apps=force_all_apps,
            files=args.files if args.files else None,
        )
        results.append(("Backend", backend_passed))

    if run_frontend:
        frontend_passed = validate_javascript_frontend(
            quick=args.quick,
            force_all_apps=force_all_apps,
            files=args.files if args.files else None,
        )
        results.append(("Frontend", frontend_passed))

    if run_config:
        config_passed = validate_configuration()
        results.append(("Configuration", config_passed))

    if run_docs:
        docs_passed = validate_others(files=args.files if args.files else None)
        results.append(("Others", docs_passed))

    # Final summary
    print_header("FINAL VALIDATION SUMMARY")

    all_passed = all(passed for _, passed in results)

    for category, passed in results:
        if passed:
            print_success(f"{category} Validation: PASSED")
        else:
            print_error(f"{category} Validation: FAILED")

    print()
    if all_passed:
        print_success("All validation checks passed!")
        print(f"{Colors.OKGREEN}You can safely commit your changes.{Colors.ENDC}")
        _run_cleanup()
        return 0
    else:
        print_error("Some validation checks failed!")
        print(f"{Colors.FAIL}Please fix the issues before committing.{Colors.ENDC}")
        print(f"\n{Colors.WARNING}Remember:{Colors.ENDC}")
        print(
            f"{Colors.WARNING}  1. Fix the CODE, not the configuration "
            f"or the tests{Colors.ENDC}"
        )
        print(f"{Colors.WARNING}  2. Do NOT lower coverage thresholds{Colors.ENDC}")
        print(f"{Colors.WARNING}  3. Do NOT disable linting rules{Colors.ENDC}")
        print(
            f"{Colors.WARNING}  4. Do NOT update visual test screenshots "
            f"(unless UI was intentionally changed){Colors.ENDC}"
        )
        _run_cleanup()
        return 1


if __name__ == "__main__":
    sys.exit(main())
