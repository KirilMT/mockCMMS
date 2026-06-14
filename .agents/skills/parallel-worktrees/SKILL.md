---
name: parallel-worktrees
description: Use when running two or more tasks on mockCMMS at the same time without interference, or when the user asks for an isolated/parallel/"new window" workflow. Covers Cursor-native Git worktrees so concurrent agents never share one working tree.
---

# Parallel Worktrees Workflow

## Use this skill when

- The user wants to work on **two or more tasks at once** with zero interference
- The user asks to work "in a new window", "in parallel", or "in isolation"
- You are about to start a task while another task is already active in the same checkout
- Several agents (multiple chats, background/async subagents) need the same repo concurrently

## Do not use this skill when

- Only one task is active in one checkout (just work normally)
- You only need to read code (no isolation required)
- The work is a single small edit fully contained in the current tree

---

## Why this matters

Two tasks in the **same working tree** share one set of files, one Git index, and
one set of on-disk artifacts. Running `format_code.py`, `validate_code.py`, `git`
operations, or edits from two tasks in one checkout causes silent last-writer-wins
overwrites, `index.lock` races, and pre-commit stash collisions. The fix is **one
working tree per task** — a Git worktree. See GitHub issue #60 for the full
analysis.

> **collab does not protect you here.** Locks are keyed on `file_path` per developer
> identity and are **branch-agnostic**. One developer (or their agents) editing the
> same file on two branches gets **no warning**. Cross-branch divergence is a **git**
> concern — see Step 1.

---

## Use Cursor-native worktrees (do not hand-roll scripts)

Cursor creates and tracks worktrees for you. Per-worktree environment setup is
already wired in **`.cursor/worktrees.json`**, which on creation:

1. Copies `.env` from the main checkout (`$ROOT_WORKTREE_PATH`) — it is gitignored.
2. Assigns a **unique `FLASK_RUN_PORT`** (first free port in 5002–5099; main uses
   5000 and Playwright E2E uses 5001) so a second
   `python run.py` never clashes with the main checkout's 5000.
3. Runs `scripts/setup-dev` to build the worktree's own `.venv`, install deps, and
   wire collab + pre-commit hooks.

> **Script paths in `worktrees.json` are relative to that file** (the `.cursor/`
> directory), not the repo root. Use `setup-worktree-windows.ps1`, not
> `.cursor/setup-worktree-windows.ps1` — a `.cursor/` prefix doubles the path and
> breaks Agents Window setup.

A worktree is a **full checkout** of the repo, so `AGENTS.md`, `.agents/skills/`,
and `scripts/` are all present in it automatically.

### Two ways to create one

| Surface                         | How                                 | Notes                                                                                                                   |
| ------------------------------- | ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| **Agents Window** (recommended) | Start/move an agent into a worktree | Cursor creates the checkout automatically; many parallel agents stay in one window                                      |
| **Editor Window**               | `/worktree <task>`                  | Runs the rest of the chat in a separate checkout; `/apply-worktree` to bring changes back, `/delete-worktree` to remove |

> **An agent cannot open a new IDE window.** With the Agents Window you do not need
> to — agents run in parallel in one surface. The `/worktree` path also avoids
> needing a second window.

---

## Step 1 — Before creating a worktree: check cross-branch file overlap

`collab` will not warn about same-author edits to the same file on two branches, so
check git/PRs yourself (same guard as Skill: `new-feature`):

```bash
gh pr list --repo mntc-biw/mockCMMS --state open --limit 100 \
  --json number,headRefName,files \
  --jq '.[] | {number, headRefName, files: [.files[].path]}'
```

If your two tasks would edit the **same file**, do not run them in parallel on
separate branches — sequence them, or stack one branch on the other.

---

## Step 2 — One task per worktree, one writer per tree

- Each concurrent task gets its **own** worktree and branch (`feat/issue-<N>-desc`).
- Within a single checkout, only **one** agent performs write/commit operations at a
  time. Additional chats on that tree must be read-only (Ask mode) or serialized.
- Never start a second unrelated task in a checkout that already has active work.

---

## Step 3 — Do not nest worktrees inside the repo

Worktrees must live **outside** the main checkout (Cursor places them under its
machine worktree root). A worktree created **inside** the repo would be double-collected
by `pytest`, scanned twice by `format_code.py` / `validate_code.py`, and walked by the
collab watcher. Never create a worktree under the project directory.

---

## Step 4 — Validate inside the worktree

Each worktree has its own `.venv` and `.env`, so run the normal checks there — they
are isolated from other trees by construction:

```powershell
python scripts/format_code.py
python scripts/validate_code.py --quick
```

---

## Step 5 — Cleanup

- Editor Window: `/delete-worktree` when the task is merged or abandoned.
- Cursor auto-cleans worktrees on an interval, keeping the newest up to
  `cursor.worktreeMaxCount` (**default 25 per machine, shared across workspaces**).
  Worktrees made via `/worktree` or `git worktree add` are also eligible for
  auto-deletion, so do not rely on a manual worktree as long-term storage.

---

## Checklist (for AI agents)

- [ ] Confirmed the task needs isolation (2+ concurrent tasks)
- [ ] Checked open PRs for same-file overlap before going parallel (Step 1)
- [ ] Created the worktree via the Agents Window or `/worktree` (not a custom script)
- [ ] Verified the worktree got its own `.env` + unique `FLASK_RUN_PORT` + `.venv`
- [ ] Kept one writer per working tree
- [ ] Did not nest the worktree inside the repo
- [ ] Cleaned up the worktree after merge

_Updated June 14, 2026_
