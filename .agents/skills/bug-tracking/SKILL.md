---
name: bug-tracking
description: Use when discovering, reporting, or fixing bugs. Covers the full bug lifecycle from discovery to user-confirmed resolution.
---

# Bug Tracking Workflow

> [!IMPORTANT]
> **GitHub Issues is the source of truth for bug tracking** (since June 4, 2026).
> File and update bugs as GitHub Issues on
> [`mntc-biw/mockCMMS`](https://github.tesla.com/mntc-biw/mockCMMS/issues) using the `gh` CLI.
> The legacy `*bug_tracking.md` files were migrated to GitHub Issues on June 4, 2026 and removed.

## Use this skill when

- You discover a potential bug during browsing or testing
- You are fixing a reported bug
- You need to create or update a bug as a GitHub Issue

## Do not use this skill when

- Writing new features (see Skill: `new-feature`)
- Working on test failures that aren't bugs (see Skill: `testing-workflow`)

---

## Bug Discovery Protocol

When you observe unexpected behavior:

1. **DO NOT** create a GitHub Issue immediately.
2. **ASK the user first** — describe what you observed:
   - What action you were performing
   - What you expected to happen
   - What actually happened
   - Screenshot/evidence if available
3. **WAIT** for user confirmation before filing the issue.
4. **Assign priority** with user input.

> ⚠️ Filing issues without user confirmation leads to tracker pollution.

## Issue Severity Categorization

When reporting issues, categorize by severity:

| Severity        | Criteria                                                                           | Action                     |
| --------------- | ---------------------------------------------------------------------------------- | -------------------------- |
| 🔴 **Critical** | Security vulnerabilities, data loss, app crashes, type errors                      | Fix immediately            |
| 🟡 **High**     | Code duplicates >10 lines, coverage <70% for critical paths, broken user workflows | Fix this sprint            |
| 🟠 **Medium**   | Style violations, medium complexity (radon CC 10-15), missing docstrings           | Fix when touching the file |
| 🟢 **Low**      | Minor style issues, low complexity improvements, cosmetic concerns                 | Technical debt backlog     |

## Filing a GitHub Issue

After user confirmation, create the issue with the `gh` CLI. Apply the standardized labels:

| Label group  | Labels                                                                                                                                         |
| ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Priority     | `priority: critical`, `priority: high`, `priority: medium`, `priority: low`                                                                    |
| Component    | `component: core`, `component: infrastructure`, `component: planning`, `component: reporting`, `component: monitoring`, `component: analytics` |
| Type / state | `bug` (always), `status: partial` (work remaining but partially done)                                                                          |

Bugs use **`component:*`** for the affected area. Do **not** assign a milestone to bugs.
The `sync-project-fields.yml` workflow mirrors labels to project **Component**,
**Issue type**, and **Priority** on the [mockCMMS Roadmap](https://github.tesla.com/orgs/mntc-biw/projects/1) board.

Map severity → priority label using the Severity table above (Critical → `priority: critical`, etc.).

```bash
gh issue create \
  --title "Short, specific bug summary" \
  --label bug --label "priority: high" --label "component: core" \
  --body-file <path-to-body.md>
```

A good issue body includes: a clear description, current vs. expected behavior, steps to
reproduce, affected files, and (if known) a proposed solution.

## Bug Fix Workflow

1. **Verify** the bug exists — reproduce it (browser test, API call, etc.)
2. **Ensure a GitHub Issue exists** — after user confirmation, create the issue **before** any fix code (see `AGENTS.md` → "Issue-First Workflow"). Assign yourself and set board **Status → In Progress**.
3. **Apply fix** — make code changes
4. **Verify fix** — use browser automation or tests to confirm
5. **Update the GitHub Issue** — comment with the resolution and the affected files
6. **Commit with `Fixes #<N>`** in the body so the issue auto-closes on merge (or notify user and close manually if merge is not imminent)

## Status Transitions (GitHub Issue states)

| State            | Trigger                                        |
| ---------------- | ---------------------------------------------- |
| Open             | Issue filed (after user confirmation)          |
| Open + assignee  | You start working on the bug (assign yourself) |
| Open (commented) | Code applied + automated verification passed   |
| Closed           | **User confirms** the fix works                |

**NEVER** close a bug issue without explicit user confirmation.
Code applied = comment on the issue. Closed = user verified.
If a "closed/fixed" bug turns out incomplete, **reopen** the issue rather than filing a duplicate.

## Where Bugs Live

All bugs are tracked as **GitHub Issues** on
[`mntc-biw/mockCMMS`](https://github.tesla.com/mntc-biw/mockCMMS/issues). Use the `component:*`
label (not separate files) to scope a bug to an app:

| Scope              | Label                  |
| ------------------ | ---------------------- |
| Core CMMS bugs     | `component: core`      |
| Planning app bugs  | `component: planning`  |
| Reporting app bugs | `component: reporting` |

> [!NOTE]
> The legacy `*bug_tracking.md` trackers were migrated to GitHub Issues on June 4, 2026 and **removed**
> from the repo. Full bug history lives in the issues — each issue body records its original Bug ID.

### Update Rules

- **ALWAYS** apply a `priority:*` and a `component:*` label when filing an issue.
- **NEVER** create a duplicate — search existing issues first: `gh issue list --search "<keywords>" --state all`.
- Reference related issues with `#<number>`; link, don't duplicate.

## Safety

- Always reproduce the bug before fixing — don't fix phantom issues.
- Don't modify test configurations to hide bugs.
- If a visual test fails, investigate the code — don't update screenshots.

_Updated June 9, 2026_
