#!/usr/bin/env bash
# setup-dev.sh - Development Environment Setup (Linux/macOS)
#
# POSIX mirror of scripts/setup-dev.ps1. Calls setup.sh for production setup,
# then adds dev tooling: Node, GitHub CLI (+auth), pinned Python dev tools with
# strict pin enforcement, npm devDependencies, Playwright, commit template,
# pre-commit + collab git hooks, Supabase locking config, and AI-agent
# attribution hooks. Run with:
#     bash scripts/setup-dev.sh
#
# Non-interactive safe: when no TTY is present (CI / AI agents such as RoboDev,
# detected via CI / GITHUB_ACTIONS / CURSOR_AGENT), every prompt is skipped and
# the script relies on tokens / pre-filled .env values instead of blocking.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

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
header() {
    printf '%s========================================%s\n' "$C_MAGENTA" "$C_RESET"
    printf '%s   %s%s\n' "$C_MAGENTA" "$*" "$C_RESET"
    printf '%s========================================%s\n' "$C_MAGENTA" "$C_RESET"
}

ERROR_COUNT=0

# True only when a human is driving the shell. AI agents (CURSOR_AGENT) and CI
# must never trigger blocking prompts/flows. Mirrors Test-SetupDevInteractive.
is_interactive() {
    { [ "${CI:-}" = "true" ] || [ "${CI:-}" = "1" ]; } && return 1
    [ "${GITHUB_ACTIONS:-}" = "true" ] && return 1
    [ -n "${CURSOR_AGENT:-}" ] && return 1
    [ -t 0 ] && [ -t 1 ]
}

detect_pkg_mgr() {
    if command -v apt-get >/dev/null 2>&1; then echo "apt"; return; fi
    if command -v dnf     >/dev/null 2>&1; then echo "dnf"; return; fi
    if command -v yum     >/dev/null 2>&1; then echo "yum"; return; fi
    if command -v pacman  >/dev/null 2>&1; then echo "pacman"; return; fi
    if command -v zypper  >/dev/null 2>&1; then echo "zypper"; return; fi
    if command -v brew    >/dev/null 2>&1; then echo "brew"; return; fi
    echo ""
}
as_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"; else
        if command -v sudo >/dev/null 2>&1; then sudo "$@"; else return 127; fi
    fi
}
pkg_install() {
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

printf '\n%s========================================%s\n' "$C_CYAN" "$C_RESET"
printf '%s   mockCMMS Development Setup%s\n' "$C_CYAN" "$C_RESET"
printf '%s========================================%s\n' "$C_CYAN" "$C_RESET"

# ============================================================================
# STEP 1: Run production setup
# ============================================================================
header "PRODUCTION SETUP"
SETUP_SCRIPT="$SCRIPT_DIR/setup.sh"
if [ ! -f "$SETUP_SCRIPT" ]; then
    err "setup.sh not found at: $SETUP_SCRIPT"
    exit 1
fi
say "Running production setup (setup.sh)..."
if ! bash "$SETUP_SCRIPT" --called-from-dev; then
    err "Production setup failed. Cannot continue with development setup."
    exit 1
fi
printf '\n%s========================================%s\n' "$C_GREEN" "$C_RESET"
printf '%s   Production Setup Complete%s\n' "$C_GREEN" "$C_RESET"
printf '%s========================================%s\n' "$C_GREEN" "$C_RESET"

PIP=".venv/bin/pip"
PYTHON=".venv/bin/python"

# ============================================================================
# STEP 2: Development tools
# ============================================================================
header "DEVELOPMENT TOOLS SETUP"

# --- Dev Step 1/6: Node.js -------------------------------------------------
step "[Dev Step 1/6] Checking Node.js..."
check_node() {
    if command -v npm >/dev/null 2>&1; then
        printf '   Found: npm %s OK\n' "$(npm --version 2>&1)"
        return 0
    fi
    return 1
}
if ! check_node; then
    warn "Node.js/npm not found. Attempting automatic installation..."
    case "$(detect_pkg_mgr)" in
        apt)    pkg_install nodejs npm ;;
        dnf|yum) pkg_install nodejs npm ;;
        pacman) pkg_install nodejs npm ;;
        zypper) pkg_install nodejs npm ;;
        brew)   pkg_install node ;;
        *)      : ;;
    esac
    if ! check_node; then
        err "Node.js not found and could not be installed automatically."
        say "   Install Node.js manually (https://nodejs.org/) or via nvm, then re-run."
        exit 1
    fi
fi

# --- Dev Step 2/6: GitHub CLI (install + auth) ------------------------------
step "[Dev Step 2/6] Setting up GitHub CLI (gh) - install + auth..."
install_gh() {
    case "$(detect_pkg_mgr)" in
        brew)   pkg_install gh ;;
        dnf|yum) pkg_install gh ;;
        pacman) pkg_install github-cli ;;
        zypper) pkg_install gh ;;
        apt)
            # Official GitHub apt repo (idempotent).
            if ! command -v gh >/dev/null 2>&1; then
                as_root mkdir -p /etc/apt/keyrings 2>/dev/null
                if command -v curl >/dev/null 2>&1; then
                    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
                        | as_root tee /etc/apt/keyrings/githubcli-archive-keyring.gpg >/dev/null 2>&1
                    as_root chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg 2>/dev/null
                    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
                        | as_root tee /etc/apt/sources.list.d/github-cli.list >/dev/null 2>&1
                    pkg_install gh
                fi
            fi
            ;;
        *) return 127 ;;
    esac
}
if command -v gh >/dev/null 2>&1; then
    printf '   Found: %s OK\n' "$(gh --version 2>&1 | head -n 1)"
else
    warn "GitHub CLI not found. Installing automatically..."
    install_gh 2>/dev/null || true
    if command -v gh >/dev/null 2>&1; then ok "gh installed OK"; else
        warn "GitHub CLI could not be installed automatically. Install from https://cli.github.com then re-run."
        ERROR_COUNT=$((ERROR_COUNT + 1))
    fi
fi

# Derive GitHub hosts from git remotes (mirrors Get-SetupDevGitHubHosts).
gh_hosts() {
    git remote -v 2>/dev/null | awk '
        { for (i=1;i<=NF;i++) {
            if ($i ~ /^https?:\/\//) { h=$i; sub(/^https?:\/\/([^@\/]*@)?/,"",h); sub(/[\/:].*/,"",h); print h }
            else if ($i ~ /@[^:\/]+:/) { h=$i; sub(/.*@/,"",h); sub(/[:\/].*/,"",h); print h } } }' \
        | sort -u
}
# Resolve a non-interactive token for a host from env then .env.
gh_token_for() {
    local h="$1" names name val
    if [ "$h" = "github.com" ]; then names="GH_TOKEN GITHUB_TOKEN"; else names="GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN"; fi
    for name in $names; do
        val="$(printenv "$name" 2>/dev/null || true)"
        [ -n "$val" ] && { printf '%s' "$val"; return 0; }
    done
    if [ -f ".env" ]; then
        for name in $names; do
            val="$(grep -E "^[[:space:]]*${name}[[:space:]]*=" .env 2>/dev/null | head -n1 | sed -E "s/^[[:space:]]*${name}[[:space:]]*=[[:space:]]*//; s/^[\"']//; s/[\"']\$//")"
            [ -n "$val" ] && { printf '%s' "$val"; return 0; }
        done
    fi
    return 1
}
gh_auth_host() {
    local h="$1" token
    if gh auth status --hostname "$h" >/dev/null 2>&1; then
        printf '   Already authenticated to %s OK\n' "$h"
        gh auth setup-git --hostname "$h" >/dev/null 2>&1 || true
        return 0
    fi
    if token="$(gh_token_for "$h")"; then
        if printf '%s' "$token" | gh auth login --hostname "$h" --git-protocol https --with-token >/dev/null 2>&1; then
            gh auth setup-git --hostname "$h" >/dev/null 2>&1 || true
            printf '   Authenticated to %s OK (token)\n' "$h"
            return 0
        fi
        warn "Token login failed for $h (token invalid or missing scopes)."
    fi
    if is_interactive; then
        say "   Launching browser login for $h (follow the prompts)..."
        gh auth login --hostname "$h" --git-protocol https --web --scopes "repo,read:org,workflow,gist,project" || true
        if gh auth status --hostname "$h" >/dev/null 2>&1; then
            gh auth setup-git --hostname "$h" >/dev/null 2>&1 || true
            printf '   Authenticated to %s OK\n' "$h"
            return 0
        fi
    fi
    warn "Not authenticated to $h (non-interactive, no token). Set GH_TOKEN / GH_ENTERPRISE_TOKEN or run 'gh auth login --hostname $h --web' later."
    return 1
}
if command -v gh >/dev/null 2>&1; then
    hosts="$(gh_hosts)"; [ -z "$hosts" ] && hosts="github.com"
    say "   Hosts to authenticate: $(printf '%s' "$hosts" | tr '\n' ' ')"
    for h in $hosts; do gh_auth_host "$h" || say "   (gh is installed; $h auth can be completed later.)"; done
fi

# --- Dev Step 3/6: Python development tools ---------------------------------
step "[Dev Step 3/6] Installing Python development tools..."
if [ ! -x "$PIP" ]; then
    err "pip not found at $PIP. Production setup may have failed. Run setup.sh manually."
    exit 1
fi
if [ -f "requirements-dev.txt" ]; then
    say "   Installing pinned dev dependencies (exact versions) from requirements-dev.txt..."
    # Enforce EXACT pins. Never use --upgrade here (that can leave a newer
    # version in place, silently violating the pin). Never silence output.
    if ! "$PIP" install -r requirements-dev.txt; then
        err "pip install -r requirements-dev.txt failed. Resolve the error above and re-run."
        exit 1
    fi

    # 1) Confirm every required dev console script is present in the venv.
    missing=""
    for tool in conventional-pre-commit pre-commit black isort docformatter flake8 \
                ruff pylint mypy pytest yamllint bandit coverage diff-cover djlint collab; do
        [ -x ".venv/bin/$tool" ] || missing="$missing $tool"
    done
    if [ -n "$missing" ]; then
        err "required dev tools missing after install:$missing"
        err "Dev toolchain incomplete. Re-run: .venv/bin/pip install -r requirements-dev.txt"
        exit 1
    fi

    # 2) Bulletproof pin enforcement: every '==' pin in BOTH requirements files
    #    must match the INSTALLED version EXACTLY (case/underscore-insensitive).
    #    Normalize names to lowercase + dashes to compare against pip freeze.
    norm() { tr 'A-Z_' 'a-z-'; }
    frozen_norm="$("$PIP" freeze 2>/dev/null | sed 's/[[:space:]]//g' | norm)"
    pin_mismatches=""
    for reqfile in requirements.txt requirements-dev.txt; do
        [ -f "$reqfile" ] || continue
        while IFS= read -r raw; do
            entry="${raw%%#*}"
            entry="$(printf '%s' "$entry" | sed 's/[[:space:]]//g')"
            [ -z "$entry" ] && continue
            case "$entry" in -*) continue ;; esac
            # Match name==ver (strip any environment markers after ';').
            case "$entry" in
                *==*)
                    pin="${entry%%;*}"
                    name="${pin%%==*}"; ver="${pin#*==}"
                    # Strip pip extras so 'genbadge[coverage]' compares as
                    # 'genbadge' — pip freeze never lists the extras marker, so
                    # leaving them in produced a false "NOT installed" failure
                    # that aborted setup before the git hooks were installed.
                    name="${name%%\[*}"
                    name_n="$(printf '%s' "$name" | norm)"
                    ver_n="$(printf '%s' "$ver" | norm)"
                    if ! printf '%s\n' "$frozen_norm" | grep -qx "${name_n}==${ver_n}"; then
                        if printf '%s\n' "$frozen_norm" | grep -q "^${name_n}=="; then
                            got="$(printf '%s\n' "$frozen_norm" | grep "^${name_n}==" | head -n1 | sed 's/.*==//')"
                            pin_mismatches="${pin_mismatches}\n     - ${name}: installed ${got} != pinned ${ver}"
                        else
                            pin_mismatches="${pin_mismatches}\n     - ${name}: pinned ${ver} but NOT installed"
                        fi
                    fi
                    ;;
            esac
        done < "$reqfile"
    done
    if [ -n "$pin_mismatches" ]; then
        err "PIN ENFORCEMENT FAILED — installed versions do not match the pins:"
        printf '%b\n' "$pin_mismatches" >&2
        err "Dependency pins not satisfied. Re-run: .venv/bin/pip install -r requirements-dev.txt"
        exit 1
    fi

    # 3) Surface (non-fatal) dependency conflicts.
    if ! pip_check_out="$("$PIP" check 2>&1)"; then
        warn "pip detected dependency conflicts:"
        printf '%s%s%s\n' "$C_GRAY" "$pip_check_out" "$C_RESET"
    fi
    ok "Python dev dependencies installed and pin-verified OK"
else
    warn "requirements-dev.txt not found."
    ERROR_COUNT=$((ERROR_COUNT + 1))
fi

# --- Dev Step 4/6: JavaScript development tools -----------------------------
step "[Dev Step 4/6] Setting up JavaScript development tools..."
if [ ! -f "package.json" ]; then
    printf '   Initializing %spackage.json%s...\n' "$C_MAGENTA" "$C_RESET"
    npm init -y >/dev/null 2>&1 && ok "OK" || { err "npm init FAILED"; ERROR_COUNT=$((ERROR_COUNT + 1)); }
fi
npm_core_ok=1
for marker in node_modules/eslint node_modules/prettier node_modules/jest node_modules/@playwright/test; do
    [ -d "$marker" ] || npm_core_ok=0
done
if [ "$npm_core_ok" -eq 1 ]; then
    ok "NPM dev packages already installed OK"
else
    printf '   Installing npm devDependencies from %spackage.json%s...\n' "$C_MAGENTA" "$C_RESET"
    # Prefer reproducible install from the lockfile; fall back to npm install.
    if { [ -f package-lock.json ] && npm ci; } || npm install; then
        ok "NPM packages installed OK"
    else
        err "NPM install FAILED"
        ERROR_COUNT=$((ERROR_COUNT + 1))
    fi
fi
say "   Ensuring Playwright Chromium is installed..."
if command -v npx >/dev/null 2>&1; then
    # --with-deps pulls the OS libraries Chromium needs on Linux CI/sandboxes.
    if npx playwright install --with-deps chromium >/dev/null 2>&1 || npx playwright install chromium >/dev/null 2>&1; then
        ok "Playwright Chromium OK"
    else
        warn "Playwright Chromium install failed (non-fatal). Run later: npx playwright install --with-deps chromium"
    fi
else
    warn "npx not found; skipping Playwright browser install."
fi

# --- Dev Step 5/6: Git commit template --------------------------------------
step "[Dev Step 5/6] Setting up Conventional Commit template..."
if [ -f ".gitmessage" ]; then
    git config --local commit.template .gitmessage && ok "[OK] .gitmessage set as commit template"
else
    warn ".gitmessage not found, skipping commit template setup"
fi

# --- Dev Step 6/6: Pre-commit + collab hooks --------------------------------
header "PRE-COMMIT HOOKS SETUP"
step "[Dev Step 6/6] Setting up pre-commit hooks..."

# Hooks live in the shared common dir and are owned by the MAIN checkout. A
# linked worktree must NOT (re)install them: 'pre-commit install' bakes the
# installing venv's python into the framework hooks, so doing it from a worktree
# would repoint the shared hooks at that worktree's ephemeral venv and break
# every checkout (including `git worktree add`) once the worktree is removed.
if [ "$(git rev-parse --git-dir 2>/dev/null)" != "$(git rev-parse --git-common-dir 2>/dev/null)" ]; then
    warn "Linked worktree detected - git hooks are managed by the main checkout; skipping hook installation."
else
    PRE_COMMIT=".venv/bin/pre-commit"
    [ -x "$PRE_COMMIT" ] || PRE_COMMIT="$(command -v pre-commit 2>/dev/null || true)"
    if [ -n "$PRE_COMMIT" ] && [ -x "$PRE_COMMIT" ]; then
        printf '   Using: %s OK\n' "$("$PRE_COMMIT" --version 2>&1)"
        say "   Installing repository hooks (framework mode)..."
        for type in pre-commit post-commit post-checkout post-merge post-rewrite pre-push; do
            printf '     - Installing %s hook...\n' "$type"
            "$PRE_COMMIT" install --hook-type "$type" --overwrite >/dev/null 2>&1 || true
        done
        ok "Framework hooks installed OK"
        # Note: the Windows-only 'git safe-amend' aliases (pwsh + safe-amend.ps1) are
        # not wired here; that workflow is Windows-specific.
    else
        warn "Pre-commit not found SKIPPED (installed via requirements-dev.txt)."
    fi

    # Overlay collab locking hooks on top of whatever pre-commit installed. This is the
    # single source of truth for collab hooks; it runs AFTER 'pre-commit install' so our
    # hooks win (when pre-commit is absent there is simply nothing to chain to).
    say "   Overlaying collab locking hooks..."
    # Resolve hooks dir via git (correct for a normal checkout; worktrees are
    # handled by the skip branch above).
    HOOK_DIR="$(git rev-parse --git-path hooks 2>/dev/null || echo ".git/hooks")"
    mkdir -p "$HOOK_DIR"
    for hook in pre-commit post-commit pre-push commit-msg; do
        if [ -f "scripts/hooks/$hook" ]; then
            cp "scripts/hooks/$hook" "$HOOK_DIR/$hook"
            chmod +x "$HOOK_DIR/$hook" 2>/dev/null || true
            printf '     - Installed collab %s hook\n' "$hook"
        fi
    done
    ok "Collab hooks installed OK"
fi

# ============================================================================
# STEP 7: Supabase realtime locking config
# ============================================================================
header "SUPABASE LOCKING SETUP"
step "[Dev Step 7/7] Configuring Supabase Realtime for live locks..."
ENV_FILE=".env"

is_placeholder() {
    local v; v="$(printf '%s' "${1:-}" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    [ -z "$v" ] && return 0
    printf '%s' "$v" | grep -qiE '^(your[_-]|example|change_me|<team-|replace_me|todo)' && return 0
    printf '%s' "$v" | grep -qi 'your-project' && return 0
    return 1
}
get_env_value() {
    local key="$1"
    [ -f "$ENV_FILE" ] || return 1
    grep -E "^[[:space:]]*${key}[[:space:]]*=" "$ENV_FILE" 2>/dev/null | head -n1 \
        | sed -E "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*//; s/^[\"']//; s/[\"']\$//"
}
SUPABASE_URL_VAL="$(get_env_value SUPABASE_URL || true)"
SUPABASE_ANON_VAL="$(get_env_value SUPABASE_ANON_KEY || true)"
SUPABASE_SERVICE_VAL="$(get_env_value SUPABASE_SERVICE_ROLE_KEY || true)"

if is_placeholder "$SUPABASE_URL_VAL"; then
    if is_interactive; then
        printf '   SUPABASE_URL (e.g. https://your-project.supabase.co) - REQUIRED: '
        read -r SUPABASE_URL_VAL
    else
        warn "SUPABASE_URL missing/placeholder and running non-interactively — leaving as-is."
        warn "Live locking will fail-open (warn & continue). Set SUPABASE_URL/ANON_KEY in .env to enable it."
    fi
else
    ok "SUPABASE_URL: using pre-configured value OK"
fi
if is_placeholder "$SUPABASE_ANON_VAL"; then
    if is_interactive; then
        printf '   SUPABASE_ANON_KEY - REQUIRED: '
        read -r SUPABASE_ANON_VAL
    else
        warn "SUPABASE_ANON_KEY missing/placeholder and running non-interactively — leaving as-is."
        warn "Live locking will fail-open (warn & continue). Set SUPABASE_ANON_KEY in .env to enable it."
    fi
else
    ok "SUPABASE_ANON_KEY: using pre-configured value OK"
fi

# Persist USE_SUPABASE + keys (only writes keys we actually have).
upsert_env() {
    # upsert_env KEY VALUE
    local key="$1" val="$2"
    [ -f "$ENV_FILE" ] || : > "$ENV_FILE"
    if grep -qE "^[[:space:]]*${key}[[:space:]]*=" "$ENV_FILE"; then
        # Portable in-place edit (no sed -i incompatibility between GNU/BSD).
        # Escape sed-special chars in val (& = backreference, | = delimiter, \ = escape)
        # so values containing them are written verbatim instead of being corrupted.
        local tmp val_escaped
        val_escaped="$(printf '%s' "$val" | sed 's/[&|\\]/\\&/g')"
        tmp="$(mktemp)"
        sed -E "s|^[[:space:]]*${key}[[:space:]]*=.*|${key}=${val_escaped}|" "$ENV_FILE" > "$tmp" && mv "$tmp" "$ENV_FILE"
    else
        printf '%s=%s\n' "$key" "$val" >> "$ENV_FILE"
    fi
}
upsert_env "USE_SUPABASE" "1"
[ -n "$SUPABASE_URL_VAL" ]     && upsert_env "SUPABASE_URL" "$SUPABASE_URL_VAL"
[ -n "$SUPABASE_ANON_VAL" ]    && upsert_env "SUPABASE_ANON_KEY" "$SUPABASE_ANON_VAL"
[ -n "$SUPABASE_SERVICE_VAL" ] && upsert_env "SUPABASE_SERVICE_ROLE_KEY" "$SUPABASE_SERVICE_VAL"
ok "Supabase configuration saved to .env"

# Auto-configure LOCK_STRICT from Supabase reachability. LOCK_STRICT=1 is
# fail-secure (block commits when the lock service is down); LOCK_STRICT=0 is
# fail-open (allow commits when unreachable — needed in sandboxes that block
# *.supabase.co until the egress allowlist is expanded).
configure_lock_strict() {
    local url="$1" strict="0" code="000"
    if [ -z "$url" ]; then
        warn "SUPABASE_URL is empty — cannot probe reachability; LOCK_STRICT=0 (fail-open)"
        upsert_env "LOCK_STRICT" "$strict"
        return
    fi
    if ! command -v curl >/dev/null 2>&1; then
        warn "curl not found — cannot probe Supabase reachability; LOCK_STRICT=0 (fail-open). Install curl and re-run setup."
        upsert_env "LOCK_STRICT" "$strict"
        return
    fi
    code="$(curl -sS -m 10 -o /dev/null -w '%{http_code}' "${url%/}/auth/v1/health" 2>/dev/null || echo "000")"
    case "$code" in
        200|204) strict="1" ;;
    esac
    if [ "$strict" = "1" ]; then
        ok "Supabase reachable (HTTP ${code}) — LOCK_STRICT=1 (fail-secure)"
    else
        warn "Supabase unreachable (HTTP ${code}) — LOCK_STRICT=0 (fail-open until *.supabase.co is reachable)"
    fi
    upsert_env "LOCK_STRICT" "$strict"
}
configure_lock_strict "$SUPABASE_URL_VAL"

# IDE integration (best-effort, non-fatal): install the collab-file-locks
# extension into VS Code / Cursor when their CLI is available, or write the
# JetBrains run configuration. Mirrors the .ps1 IDE auto-detection on POSIX.
say "   Detecting IDE environment..."
collab_vsix_release_tag() {
    local ver
    ver="$(grep -E '^[[:space:]]*collab-runtime==' requirements-dev.txt 2>/dev/null | head -n1 \
        | sed -E 's/^[[:space:]]*collab-runtime==([^[:space:]#]+).*/\1/')"
    [ -n "$ver" ] || return 1
    printf 'v%s' "$ver"
}
install_vsix() {
    local cli="$1" tag asset_url tmp
    command -v curl >/dev/null 2>&1 || { warn "curl not found; skipping extension install."; return; }
    # Derive tag from collab-runtime pin in requirements-dev.txt (mirrors setup-dev.ps1).
    tag="$(collab_vsix_release_tag)" || {
        warn "Could not derive collab VSIX tag from requirements-dev.txt; skipping extension install."
        return
    }
    asset_url="$(curl -fsSL "https://api.github.com/repos/KirilMT/collab/releases/tags/${tag}" 2>/dev/null \
        | grep -oE '"browser_download_url"[[:space:]]*:[[:space:]]*"[^"]+\.vsix"' | head -n1 | sed -E 's/.*"(https[^"]+)".*/\1/')"
    [ -z "$asset_url" ] && { warn "No .vsix asset found on collab ${tag}; skipping."; return; }
    tmp="$(mktemp --suffix=.vsix 2>/dev/null || mktemp)"
    if curl -fsSL "$asset_url" -o "$tmp" && "$cli" --install-extension "$tmp" --force >/dev/null 2>&1; then
        ok "Installed collab extension via $cli OK"
    else
        warn "Could not auto-install extension (non-fatal). Manual: https://github.com/KirilMT/collab/releases/tag/${tag}"
    fi
    rm -f "$tmp" 2>/dev/null || true
}
if command -v cursor >/dev/null 2>&1; then
    say "     - Cursor CLI detected"; install_vsix cursor
elif command -v code >/dev/null 2>&1; then
    say "     - VS Code CLI detected"; install_vsix code
elif [ -d ".idea" ]; then
    say "     - JetBrains project detected; writing Collab Lock Watcher run config"
    mkdir -p .idea/runConfigurations
    cat > .idea/runConfigurations/Collab_Lock_Watcher.xml <<'XML'
<component name="ProjectRunConfigurationManager">
    <configuration default="false" name="Collab Lock Watcher" type="PythonConfigurationType" factoryName="Python">
        <module name="" />
        <option name="INTERPRETER_OPTIONS" value="" />
        <option name="PARENT_ENVS" value="true" />
        <option name="SDK_HOME" value="$PROJECT_DIR$/.venv/bin/python" />
        <option name="WORKING_DIRECTORY" value="$PROJECT_DIR$" />
        <option name="IS_MODULE_SDK" value="false" />
        <option name="ADD_CONTENT_ROOTS" value="true" />
        <option name="ADD_SOURCE_ROOTS" value="true" />
        <option name="SCRIPT_NAME" value="collab" />
        <option name="PARAMETERS" value="watch --interval 5 --timeout 0" />
        <option name="SHOW_COMMAND_LINE" value="false" />
        <option name="EMULATE_TERMINAL" value="true" />
        <option name="MODULE_MODE" value="true" />
        <option name="REDIRECT_INPUT" value="false" />
        <option name="INPUT_FILE" value="" />
        <method v="2" />
    </configuration>
</component>
XML
    ok "Run config written: Collab Lock Watcher (python -m collab watch)"
else
    say "     - No IDE CLI detected (run manually: .venv/bin/collab daemon-start)"
fi

# Wire AI-agent attribution hooks (idempotent, non-fatal). Mirrors the .ps1.
step "   Wiring AI-agent attribution hooks (collab install-agent-hooks)..."
skip_agent_hooks=0
case "$(printf '%s' "${COLLAB_SKIP_AGENT_HOOKS:-}" | tr 'A-Z' 'a-z')" in
    1|true|yes) skip_agent_hooks=1 ;;
esac
if [ "$skip_agent_hooks" -eq 1 ]; then
    say "     - COLLAB_SKIP_AGENT_HOOKS is set; skipping IDE agent-hook wiring."
elif [ ! -x "$PYTHON" ]; then
    warn "venv python not found at $PYTHON; skipping agent-hook wiring."
else
    if "$PYTHON" -c "import collab" >/dev/null 2>&1 && "$PYTHON" -m collab install-agent-hooks --help >/dev/null 2>&1; then
        if "$PYTHON" -m collab install-agent-hooks; then
            ok "AI-agent attribution hooks installed OK"
        else
            warn "AI-agent attribution hook install reported a non-zero exit (non-fatal)."
        fi
    else
        warn "collab-runtime not importable or lacks 'install-agent-hooks'; skipping (non-fatal)."
    fi
fi

# ============================================================================
# Final Summary
# ============================================================================
printf '\n%s========================================%s\n' "$C_CYAN" "$C_RESET"
if [ "$ERROR_COUNT" -eq 0 ]; then
    printf '%s   Development Setup Complete!%s\n' "$C_GREEN" "$C_RESET"
    printf '%s   (Production + Dev Tools)%s\n' "$C_GRAY" "$C_RESET"
else
    printf '%s   Setup completed with %s warning(s)%s\n' "$C_YELLOW" "$ERROR_COUNT" "$C_RESET"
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
say "  3. Start the lock watcher (optional):"
printf '     %s.venv/bin/collab daemon-start%s\n' "$C_MAGENTA" "$C_RESET"
say ""
say "================================================================"

exit 0
