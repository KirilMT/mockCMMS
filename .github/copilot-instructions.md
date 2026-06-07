<!-- See AGENTS.md (repo root) for all shared context (stack, conventions, testing, boundaries, agent behavior). -->
<!-- This file contains ONLY GitHub Copilot-specific additions. -->

# GitHub Copilot — Tool-Specific Instructions

> **Primary reference:** [AGENTS.md](../AGENTS.md) — read it first.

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

**AI / Copilot tool shells and `.venv`:** Tooling shells often do not activate the project venv. Do not assume `python`, `pip`, or `collab` on `PATH` point at `.venv`. On Windows prefer `.\.venv\Scripts\python.exe` and `.\.venv\Scripts\collab.exe`; or run `.\.venv\Scripts\Activate.ps1` first. On POSIX use `.venv/bin/python` and `.venv/bin/collab` when needed. See [AGENTS.md](../AGENTS.md).

---

## Task Tracking — Issue-First Workflow (MANDATORY)

When the user requests work that is **not** already tied to a GitHub Issue:

1. **Restate the task** to confirm scope.
2. **Search** [existing issues](https://github.tesla.com/mntc-biw/mockCMMS/issues) for duplicates.
3. **If no issue exists → create one NOW**, before touching any code:
   - Title: concise, action-oriented (e.g., `chore: bump collab-runtime to 0.7.0`)
   - Body: brief description of what is being done
   - Labels: `enhancement` (or `bug`) + `priority:*` + `component:*`
   - Assignee: yourself
   - Project: [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1), board **Status → In Progress**
4. **Branch** — recommended: `feat/issue-<N>-desc` for features, `fix/issue-<N>-desc` for bugs. The issue number must appear in the branch name.
5. **Commit body** — include `Closes #<N>` or `Fixes #<N>`.

### When NOT to create an issue

- The task is explicitly linked to an existing issue the user referenced
- The user says "no issue needed" (rare — default is to create one)

See `AGENTS.md` → "Issue-First Workflow" for the canonical policy.

---

## File Locking

Before editing any file, follow Skill: `file-locking`:

1. List all files the task will touch.
2. Run lock checks before edits. When the venv is not activated, use `.\.venv\Scripts\collab.exe active` (Windows) or `.venv/bin/collab active` (POSIX). With an activated venv, `collab active` is fine. Optional: `collab status <file>` (same executable path rules).
   Dev workflows may show watcher/IDE popups; agents must use explicit lock commands (see AGENTS.md).
3. If any target file is locked by another developer — **stop and report**. Do not edit.
4. If files are unlocked, proceed with edits — lock acquisition/release is automatic.
5. **ABSOLUTELY FORBIDDEN:** never force-release another developer's lock.

---

## Agent File Claiming (MANDATORY — after EVERY file edit)

GitHub Copilot does **not** have native `afterFileEdit` hooks like Cursor or Claude Code. To maintain correct agent attribution in the dashboard, you **MUST** claim every file you edit **immediately** after the edit completes.

### When to claim

Run `collab claim` after **every** file-modifying action (create, edit, replace, notebook cell edit).

### How to claim

Always use the project's venv interpreter. On this Windows workspace:

```powershell
$env:COLLAB_AGENT_MODE = "1"
.\.venv\Scripts\python.exe -m collab claim <file_paths...> --reason "<what was done>"
```

**Rules:**

1. Claim ALL files touched in the edit operation — never skip any.
2. The `--reason` must be a short, human-readable summary of the edit (e.g., `"Bump collab-runtime pin to 0.7.0"`).
3. If the claim command fails (locked by another developer), **report it** — do not silently continue.
4. Batch multiple files from a single multi-file edit into one `collab claim` call.

### Why this matters

Without claiming, all file edits show as the **human developer** (`origin=human`) in the dashboard and lock history. Claiming ensures the dashboard correctly shows **AI Agent** badges with task labels.

This is the same pattern that Junie uses (guidelines-based claiming instead of native IDE hooks). Cursor and Claude Code agents do not need this because their native `afterFileEdit` / `PostToolUse` hooks fire automatically.

Verify your claims: `.\.venv\Scripts\collab.exe active --mine`

---

## Tool Limitations

GitHub Copilot does **not** have access to:

- Browser automation tools (`browser_subagent`)
- Terminal command execution in all IDEs

**Implications:**

- Provide clear manual testing instructions instead of automated browser verification.
- Include step-by-step verification steps in PR descriptions.

---

## Verification Workflow (Manual)

Since Copilot cannot run browser tests automatically:

1. **Identify test plan** — check `docs/` for relevant `*_test_plan.md` files.
2. **Provide instructions** — give the user clear steps to verify changes manually.
3. **Create test checklist** — if no test plan exists, add a concise checklist to the PR description.
4. **Wait for confirmation** — do not mark a task complete until the user confirms verification.

---

## Task Completion

- Always run `python scripts/format_code.py` then `python scripts/validate_code.py` before finishing (if terminal access is available).
- Follow conventional commits: `type(scope): description`.
- See Skill: `commit-workflow` for the full commit procedure.
