#!/usr/bin/env bash
# setup.sh - mockCMMS Installation Script (Linux/macOS)
#
# POSIX mirror of scripts/setup.ps1. Same five steps, same idempotent,
# pin-enforcing behavior; only the platform specifics differ (.venv/bin instead
# of .venv\Scripts, apt/dnf/brew instead of winget). Run with:
#     bash scripts/setup.sh
#
# Pass --called-from-dev to suppress the header/footer (used by setup-dev.sh).

set -uo pipefail

CALLED_FROM_DEV=0
[ "${1:-}" = "--called-from-dev" ] && CALLED_FROM_DEV=1

# --- Move to project root (parent of this script's dir) ---------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

# --- Colors (respect non-TTY / NO_COLOR) ------------------------------------
if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    C_CYAN=$'\033[36m'; C_MAGENTA=$'\033[35m'; C_GREEN=$'\033[32m'
    C_YELLOW=$'\033[33m'; C_RED=$'\033[31m'; C_GRAY=$'\033[90m'; C_RESET=$'\033[0m'
else
    C_CYAN=""; C_MAGENTA=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_GRAY=""; C_RESET=""
fi
say()  { printf '%s\n' "$*"; }
ok()   { printf '   %s%s%s\n' "$C_GREEN" "$*" "$C_RESET"; }
warn() { printf '   %sWARNING:%s %s\n' "$C_YELLOW" "$C_RESET" "$*" >&2; }
err()  { printf '   %sERROR:%s %s\n' "$C_RED" "$C_RESET" "$*" >&2; }
step() { printf '\n%s%s%s\n' "$C_YELLOW" "$*" "$C_RESET"; }

ERROR_COUNT=0

if [ "$CALLED_FROM_DEV" -eq 0 ]; then
    printf '\n%s========================================%s\n' "$C_CYAN" "$C_RESET"
    printf '%s   mockCMMS Installation Script%s\n' "$C_CYAN" "$C_RESET"
    printf '%s========================================%s\n' "$C_CYAN" "$C_RESET"
fi

# --- Helper: detect a usable system package manager (best-effort installs) ---
detect_pkg_mgr() {
    if command -v apt-get >/dev/null 2>&1; then echo "apt"; return; fi
    if command -v dnf     >/dev/null 2>&1; then echo "dnf"; return; fi
    if command -v yum     >/dev/null 2>&1; then echo "yum"; return; fi
    if command -v pacman  >/dev/null 2>&1; then echo "pacman"; return; fi
    if command -v zypper  >/dev/null 2>&1; then echo "zypper"; return; fi
    if command -v brew    >/dev/null 2>&1; then echo "brew"; return; fi
    echo ""
}
# Run a privileged command (sudo when available and not already root).
as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"; else
        if command -v sudo >/dev/null 2>&1; then sudo "$@"; else return 127; fi
    fi
}
pkg_install() {
    # pkg_install <pkg...> — best-effort; returns non-zero if it cannot install.
    local mgr; mgr="$(detect_pkg_mgr)"
    case "$mgr" in
        apt)    as_root apt-get update -y >/dev/null 2>&1; as_root apt-get install -y "$@" ;;
        dnf)    as_root dnf install -y "$@" ;;
        yum)    as_root yum install -y "$@" ;;
        pacman) as_root pacman -Sy --noconfirm "$@" ;;
        zypper) as_root zypper install -y "$@" ;;
        brew)   brew install "$@" ;;
        *)      return 127 ;;
    esac
}

# ============================================================================
# STEP 1: Prerequisites (Python, Git)
# ============================================================================
step "[Step 1/5] Checking prerequisites..."

# Resolve a Python interpreter (prefer python3, require >= 3.10, recommend 3.12).
PYTHON_BIN=""
resolve_python() {
    local cand v major minor
    for cand in python3 python; do
        if command -v "$cand" >/dev/null 2>&1; then
            v="$("$cand" --version 2>&1)"
            if printf '%s' "$v" | grep -qE 'Python [0-9]+\.[0-9]+'; then
                major="$(printf '%s' "$v" | sed -E 's/.*Python ([0-9]+)\.([0-9]+).*/\1/')"
                minor="$(printf '%s' "$v" | sed -E 's/.*Python ([0-9]+)\.([0-9]+).*/\2/')"
                if [ "$major" -ge 3 ] && [ "$minor" -ge 12 ]; then
                    PYTHON_BIN="$cand"
                    printf '   Found: %s OK\n' "$v"
                    return 0
                elif [ "$major" -ge 3 ] && [ "$minor" -ge 10 ]; then
                    PYTHON_BIN="$cand"
                    warn "Found: $v (Python 3.12+ recommended)"
                    return 0
                else
                    # Below 3.10 is unsupported: skip this candidate and keep
                    # looking instead of accepting an interpreter that will fail later.
                    warn "Ignoring unsupported $v (Python 3.10+ required)"
                fi
            fi
        fi
    done
    return 1
}

if ! resolve_python; then
    warn "Python not found. Attempting automatic installation..."
    if pkg_install python3 python3-venv python3-pip 2>/dev/null && resolve_python; then
        ok "Python installed OK"
    else
        err "Python not found and could not be installed automatically."
        say "   Install Python 3.12+ manually:"
        say "     - Debian/Ubuntu: sudo apt-get install python3 python3-venv python3-pip"
        say "     - Fedora:        sudo dnf install python3 python3-virtualenv"
        say "     - macOS:         brew install python@3.12"
        exit 1
    fi
fi

# Git
if command -v git >/dev/null 2>&1; then
    printf '   Found: %s OK\n' "$(git --version)"
else
    warn "Git not found. Attempting automatic installation..."
    if pkg_install git 2>/dev/null && command -v git >/dev/null 2>&1; then
        ok "Git installed OK"
    else
        err "Git not found and could not be installed automatically."
        say "   Install Git manually from https://git-scm.com/downloads"
        exit 1
    fi
fi

# ============================================================================
# STEP 2: Virtual environment
# ============================================================================
step "[Step 2/5] Setting up virtual environment..."
if [ ! -d ".venv" ]; then
    printf '   Creating %s.venv%s...\n' "$C_MAGENTA" "$C_RESET"
    if "$PYTHON_BIN" -m venv .venv; then
        ok "OK"
    else
        err "Failed to create virtual environment."
        exit 1
    fi
else
    ok "Virtual environment already exists OK"
fi

PIP=".venv/bin/pip"
PYTHON=".venv/bin/python"
if [ ! -x "$PIP" ]; then
    err "pip not found at $PIP"
    err "Virtual environment may be corrupted. Delete .venv and run again."
    exit 1
fi

# ============================================================================
# STEP 3: Core dependencies
# ============================================================================
step "[Step 3/5] Installing core dependencies..."

printf '   Checking %spip%s...\n' "$C_MAGENTA" "$C_RESET"
if pip_out="$("$PYTHON" -m pip install --upgrade pip 2>&1)"; then
    pip_ver="$("$PYTHON" -m pip --version 2>&1 | sed -E 's/^pip ([0-9.]+).*/\1/')"
    if printf '%s' "$pip_out" | grep -q "Requirement already satisfied"; then
        ok "pip up to date (v$pip_ver)"
    else
        ok "pip upgraded (v$pip_ver)"
    fi
else
    warn "Could not upgrade pip, continuing with existing version..."
fi

# ALWAYS run the pinned install (idempotent). Never short-circuit on a proxy
# package — that leaves other deps unverified and lets versions drift.
if [ -f "requirements.txt" ]; then
    printf '   Installing/enforcing pinned core dependencies from %srequirements.txt%s...\n' "$C_MAGENTA" "$C_RESET"
    if ! "$PIP" install -r requirements.txt; then
        err "pip install -r requirements.txt failed. Check the output above."
        exit 1
    fi
    ok "Core dependencies installed OK"
    if ! pip_check_out="$("$PIP" check 2>&1)"; then
        warn "pip detected dependency conflicts:"
        printf '%s%s%s\n' "$C_GRAY" "$pip_check_out" "$C_RESET"
    fi
else
    warn "requirements.txt not found. Skipping core dependencies."
    ERROR_COUNT=$((ERROR_COUNT + 1))
fi

# ============================================================================
# STEP 4: Modular apps (editable installs)
# ============================================================================
step "[Step 4/5] Installing modular apps..."

install_editable_app() {
    # install_editable_app <name> <path>
    local name="$1" path="$2"
    if [ ! -f "$path/setup.py" ]; then
        printf '   %s app not found (skipping)\n' "$name"
        return 0
    fi
    if "$PIP" show "$name" 2>/dev/null | grep -qi "^Name: $name"; then
        printf '   %s%s app%s (re-linking)...\n' "$C_MAGENTA" "$name" "$C_RESET"
        if "$PIP" install -e "$path" --quiet >/dev/null 2>&1; then ok "OK"; else err "$name re-link FAILED"; ERROR_COUNT=$((ERROR_COUNT + 1)); fi
    else
        printf '   Installing %s%s app%s...\n' "$C_MAGENTA" "$name" "$C_RESET"
        if "$PIP" install -e "$path"; then ok "$name app installed OK"; else err "$name app installation FAILED"; ERROR_COUNT=$((ERROR_COUNT + 1)); fi
    fi
}
install_editable_app "planning"  "apps/planning"
install_editable_app "reporting" "apps/reporting"

# ============================================================================
# STEP 5: Environment configuration
# ============================================================================
step "[Step 5/5] Configuring environment..."
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp ".env.example" ".env"
        ok "Created .env from .env.example OK"
    else
        warn ".env.example not found. You will need to create .env manually."
        ERROR_COUNT=$((ERROR_COUNT + 1))
    fi
else
    ok ".env already exists OK"
fi

# --- Summary / next steps (only when run directly) --------------------------
if [ "$CALLED_FROM_DEV" -eq 0 ]; then
    printf '\n%s========================================%s\n' "$C_CYAN" "$C_RESET"
    if [ "$ERROR_COUNT" -eq 0 ]; then
        printf '%s   Installation Complete!%s\n' "$C_GREEN" "$C_RESET"
    else
        printf '%s   Installation completed with %s warning(s)%s\n' "$C_YELLOW" "$ERROR_COUNT" "$C_RESET"
    fi
    printf '%s========================================%s\n\n' "$C_CYAN" "$C_RESET"

    say "================================================================"
    printf '%s                        NEXT STEPS%s\n' "$C_YELLOW" "$C_RESET"
    say "================================================================"
    say ""
    say "  1. Activate the virtual environment:"
    printf '     %s. .venv/bin/activate%s\n' "$C_MAGENTA" "$C_RESET"
    say ""
    say "  2. Run the application:"
    printf '     %spython run.py%s\n' "$C_MAGENTA" "$C_RESET"
    say ""
    say "  3. (Optional) Setup development environment:"
    printf '     %sbash scripts/setup-dev.sh%s\n' "$C_MAGENTA" "$C_RESET"
    say ""
    say "================================================================"
fi

exit 0
