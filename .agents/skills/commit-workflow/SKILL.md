---
name: commit-workflow
description: Use when staging, reviewing, and committing changes. Covers the full git commit and push workflow.
---

# Commit Workflow

## Use this skill when

- You have completed a task and are ready to commit
- You need to stage, review, and commit changes
- You need to push a branch (new or existing)

> **Prerequisite:** The task must already trace to a GitHub Issue (see `AGENTS.md` → "Issue-First Workflow"). Issue creation happens **before** any code edits, not at commit time.

## Do not use this skill when

- You're still writing code or running tests
- You need general git knowledge (see `.github/GIT_WORKFLOW.md`)

---

## Step 1: Pre-Commit Formatting & Validation

**MANDATORY** — never commit without formatting and passing validation.

**Format first, validate second:**

```bash
python scripts/format_code.py      # Format ALL code (must be the LAST edit before commit)
python scripts/validate_code.py    # Full repo scan (lint + test + coverage)
```

> ⚠️ **CRITICAL RULE:** `format_code.py` must be the **very last thing** you run before `git add` and `git commit`. If you edit ANY file after formatting, you MUST re-run `format_code.py` before committing. The pre-commit hook will catch unformatted code and reject the commit.

**What the pre-commit hook does automatically:**

- Runs `validate_code.py --quick` on only your **staged** files (with `require_serial: true` for clean output).
- Ensures your specific changes pass lint/test even if other stashed files are messy.

## Step 2: Review All Changed Files

```bash
git status                         # See all modified files
git diff --stat                    # Summary of changes
```

For each modified file, review actual changes:

```bash
git diff path/to/file.ext         # View detailed changes
```

Identify: are changes related to the current task, or unrelated?

## Step 3: Stage Relevant Files

```bash
git add path/to/file1.ext path/to/file2.ext
```

Rules:

- **DO NOT** stage unrelated changes — commit them separately
- Use `git add -p` for partial staging if a file has mixed changes
- **DO NOT** stage debug code, `console.log`, or temporary changes

## Step 4: Capture Staged Diff (MANDATORY for AI)

```bash
git diff --cached > temp_diff_output.txt
```

Read `temp_diff_output.txt` to understand ALL staged changes. Use this to write an accurate commit message.

## Step 5: Verify Staged Changes

```bash
git diff --cached --stat              # Summary
git diff --cached path/to/file.ext    # Specific file
```

Confirm: only intended changes are staged.

## Step 6: Write Commit Message

Check recent commits for style:

```bash
git log -n 5 --oneline
```

**Format:** Conventional Commits

```
type(scope): short description (50-72 chars)

Detailed explanation of WHAT changed and WHY.

Files changed:
- path/to/file1.ext (description of change)
- path/to/file2.ext (description of change)

Technical Details:
- Implementation approach
- Patterns used

Testing:
- How changes were verified
```

**Types:** `feat`, `fix`, `chore`, `refactor`, `perf`, `remove`, `revert`, `docs`, `test`, `style`, `build`, `ci`
**Scopes:** `ui`, `api`, `db`, `planning`, `reporting`, `auth`, `config`

**Issue reference (required when task has a tracking issue):** Include `Closes #<N>` or `Fixes #<N>` in the commit body so the issue auto-closes when the PR merges. The conventional commit `fix:` prefix alone does **not** trigger GitHub auto-close.

## Step 7: Commit

```bash
git commit -m "type(scope): description

Body text here..."
```

**NOTE:** `git commit` requires user approval — do NOT set `SafeToAutoRun=true`.

**Commit-msg hook enforcement:** The `.git/hooks/commit-msg` hook will reject commits that don't follow Conventional Commits format. All commits must start with `type(scope): description`.

## Step 8: Clean Up

```bash
del temp_diff_output.txt
```

## Step 9: Push, then open the PR

Check if your branch is tracked. The first command is script-friendly for AI
agents / CI (it errors with "no upstream configured" when untracked):

```bash
git rev-parse --abbrev-ref --symbolic-full-name @{u} 2>/dev/null || echo "UNTRACKED"
git branch -vv   # human-readable alternative — look for [origin/...]
```

| Branch Status                     | Action                | Commands                                                                                                                       |
| --------------------------------- | --------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| **Untracked** (no `[origin/...]`) | Push **then** open PR | `git push -u origin HEAD` &nbsp;➜&nbsp; `gh pr create --title "type(scope): message" --body "..." --base main --head <branch>` |
| **Tracked** (has `[origin/...]`)  | Push Updates          | `git push` (then `gh pr create` only if no PR exists yet)                                                                      |

> ⚠️ **`gh pr create` does NOT push for you.** On an unpushed branch it only
> offers to push via an **interactive prompt** (which an AI agent / CI cannot
> answer), and `--head` **disables pushing entirely** — so it fails with
> "No commits between main and <branch>". **Always `git push -u origin HEAD`
> first, then `gh pr create`.** With multiple remotes, add `--repo <owner>/<repo>`.

> ⚠️ **CRITICAL RULE FOR PRs:** When creating a Pull Request, the PR Title **MUST strictly follow Conventional Commits** (e.g., `feat(ui): ...`). Do **NOT** use the `--fill` flag, as it will often use the raw branch name (e.g. `investigate/release-formatting`) for the PR title, which will cause the GitHub Action "Validate PR Title" to fail! Always manually specify the `--title`!

> **Why push first?** The old "never `git push -u`" rule only aimed to prevent
> **orphan branches** (a pushed branch with no PR). The robust fix is to open the
> PR **immediately after** pushing — never to skip the push.

### Before pushing: check for cross-branch file overlap

Avoid creating a merge conflict for a file another unmerged branch already edits —
pay extra attention to **shared, frequently-edited files** that many tasks touch
(core/shared `src/` modules, services, shared configs, governance docs, agent
skills, and the like):

```bash
git diff --name-only main...HEAD                       # files this branch changes
gh pr list --repo mntc-biw/mockCMMS --state open --limit 100 \
  --json number,headRefName,files \
  --jq '.[] | {number, headRefName, files: [.files[].path]}'  # other open PRs' files
```

If a changed file overlaps an unmerged branch, **coordinate merge order** (merge
the dependency first) or **rebase** onto it before merging.

> ⚠️ collab does **not** catch this: locks are keyed on `file_path`,
> identity-scoped, and branch-agnostic, so same-author cross-branch overlap is
> invisible to it. It is a **git** concern, not a lock concern.

**NOTE:** `git push` requires user approval — do NOT set `SafeToAutoRun=true`.

## Pre-Commit Checklist

- [ ] All code changes are complete — no more edits after this point
- [ ] `format_code.py` passed (run LAST, after all edits)
- [ ] `validate_code.py` passed
- [ ] All related files staged
- [ ] No unrelated changes staged
- [ ] No debug/temporary code included
- [ ] Commit message follows Conventional Commits: `type(scope): description`
- [ ] Documentation updated if applicable

## Safety

- **NEVER** use `git checkout` or `git restore` — uncommitted work will be lost.
- Only `git commit` and `git push` require user approval. Everything else auto-runs.

---

## CI-Skip Markers — Never Put Them in Commit Messages or PR Bodies

GitHub Actions skips `push` / `pull_request` workflow runs when the commit
message carries a CI-skip instruction. Two forms exist (per the official
"Skipping workflow runs" docs, GHES included):

- **Bracketed tokens anywhere in the message** (subject **or** body): `[skip ci]`,
  `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`.
- A **`skip-checks: true`** (or `skip-checks:true`) **trailer** — last trailer,
  preceded by two blank lines, at the very end of the message.

A commit carrying either form **creates no workflow run at all**. (Note:
`***NO_CI***` is an Azure DevOps marker and is **not** honored by GitHub.)

**The squash-merge trap (this has broken `main` before):** squash-merging folds
**every** branch commit's message into the squash commit body. If _any_ of those
commit messages contains a CI-skip marker — even one merely _describing_ it in
prose — the squash commit on `main` is treated as skip-CI and **CI, Release, and
every other push-triggered workflow silently do not run** after the merge.

Rules to prevent it:

- **Never write a bracketed CI-skip marker (or a `skip-checks` trailer) in a
  commit message or PR description.** When you must refer to the concept, write
  it WITHOUT brackets — e.g. "the CI-skip marker" or "skip-CI handling" — never
  the literal token.
- **Do not rely on CI-skip markers for loop prevention.** On this GHES, pushes
  made with the default `GITHUB_TOKEN` do not trigger new workflow runs, and a
  re-run that regenerates identical output commits nothing — both terminate
  loops without any marker.
- **When squash-merging a PR, review the pre-filled squash message** and strip
  any CI-skip marker before confirming, so the merge commit always runs CI.

If CI did not run after a merge, check the merge commit message for a marker
(`gh api repos/<owner>/<repo>/commits/main --jq .commit.message`). Recover by
re-running skipped workflows that expose `workflow_dispatch`
(`gh workflow run <file> --ref main`); the next normal push reconciles the rest.

---

## Release Process (Do Not Trigger)

Releases are handled automatically by Google Release Please via the CI/CD pipeline (`release.yml`). AI agents should **never** trigger releases manually, update `CHANGELOG.md`, or modify version tags. Release Please generates all changelogs and version bumps automatically based on Conventional Commit types (`feat` → minor, `fix` → patch).

## Commit-Msg Hook

The `.git/hooks/commit-msg` hook enforces Conventional Commits format. It accepts all standard types: `feat`, `fix`, `chore`, `refactor`, `perf`, `remove`, `revert`, `docs`, `test`, `style`, `build`, `ci`.

## Supported Commit Types (Conventional Commits)

The following commit types are supported and recognized by changelog generation:

- feat, fix, chore, refactor, perf, remove, revert, docs, test, style, build, ci

**Use only these types in your commit messages.**

_Updated June 10, 2026_
