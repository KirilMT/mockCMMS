#!/usr/bin/env bash
# mockCMMS worktree setup (macOS / Linux)
# Run automatically by Cursor when a new worktree is created (see .cursor/worktrees.json).
# Recreates the per-worktree dev environment that is intentionally NOT tracked by git:
#   1. Copy .env from the main checkout (ROOT_WORKTREE_PATH).
#   2. Assign a unique FLASK_RUN_PORT so a second dev server never clashes with the main one.
#   3. Build the venv + install deps + wire collab/pre-commit hooks via setup-dev.sh.
set -euo pipefail

echo "=== mockCMMS worktree setup (Unix) ==="

ROOT="${ROOT_WORKTREE_PATH:-}"

# 1) .env is gitignored, so a fresh worktree has none. Copy it from the main checkout.
if [ -n "$ROOT" ] && [ -f "$ROOT/.env" ]; then
  cp "$ROOT/.env" .env
  echo "Copied .env from main checkout: $ROOT"
elif [ -f .env.example ]; then
  cp .env.example .env
  echo "No source .env found; seeded .env from .env.example"
else
  echo "WARNING: no .env or .env.example found; skipping .env setup"
fi

# 2) Pick the first free TCP port in 5002-5099.
# Main checkout uses 5000; Playwright E2E in the main tree uses 5001.
USED_PORTS=""
if command -v git >/dev/null 2>&1; then
  while IFS= read -r wt_path; do
    [ -z "$wt_path" ] && continue
    wt_env="$wt_path/.env"
    if [ -f "$wt_env" ]; then
      wt_port=$(grep -oE '^[[:space:]]*FLASK_RUN_PORT[[:space:]]*=[[:space:]]*[0-9]+' "$wt_env" | grep -oE '[0-9]+$' || true)
      [ -n "$wt_port" ] && USED_PORTS="$USED_PORTS $wt_port"
    fi
  done < <(git worktree list --porcelain 2>/dev/null | sed -n 's/^worktree //p')
fi

port_is_claimed() {
  case " $USED_PORTS " in *" $1 "*) return 0 ;; esac
  return 1
}

PORT=""
if ! command -v nc >/dev/null 2>&1; then
  echo "WARNING: nc (netcat) not found; assigning first unclaimed port from 5002-5099"
  for p in $(seq 5002 5099); do
    port_is_claimed "$p" && continue
    PORT="$p"
    break
  done
else
  for p in $(seq 5002 5099); do
    port_is_claimed "$p" && continue
    if ! nc -z -w 1 127.0.0.1 "$p" 2>/dev/null; then
      PORT="$p"
      break
    fi
  done
fi

if [ -n "$PORT" ] && [ -f .env ]; then
  if grep -qE '^[[:space:]]*FLASK_RUN_PORT[[:space:]]*=' .env; then
    sed -i.bak -E "s|^[[:space:]]*FLASK_RUN_PORT[[:space:]]*=.*|FLASK_RUN_PORT=$PORT|" .env && rm -f .env.bak
  else
    echo "FLASK_RUN_PORT=$PORT" >> .env
  fi
  echo "Assigned FLASK_RUN_PORT=$PORT for this worktree"
else
  echo "WARNING: could not assign a unique FLASK_RUN_PORT (no free port in 5002-5099 or no .env)"
fi

# 3) Build this worktree's own dev environment (venv, deps, hooks).
if [ -f scripts/setup-dev.sh ]; then
  echo "Running scripts/setup-dev.sh ..."
  # setup-dev.sh may exit non-zero on recoverable issues; do not let set -e
  # abort the whole worktree setup (mirrors Windows ErrorActionPreference guard).
  set +e
  bash scripts/setup-dev.sh
  setup_dev_exit=$?
  set -e
  if [ "$setup_dev_exit" -ne 0 ]; then
    echo "WARNING: scripts/setup-dev.sh exited with status $setup_dev_exit (non-fatal)"
  fi
else
  echo "WARNING: scripts/setup-dev.sh not found; skipping dev setup"
fi

echo "=== Worktree setup complete ==="
