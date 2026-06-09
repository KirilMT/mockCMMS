---
name: roadmap-tracking
description: Use when planning, tracking, or updating roadmap work (features, enhancements, strategic improvements) for mockCMMS or any of its apps. Covers the GitHub Issues + Milestones + Project board workflow for both AI agents and human developers.
---

# Roadmap Tracking Workflow

> [!IMPORTANT]
> **GitHub is the single source of truth for roadmap work** (since June 4, 2026).
> Roadmap items are tracked as **GitHub Issues**, grouped by **Milestone** (one per
> app/track), and visualised on the **Project board**
> [`mockCMMS Roadmap`](https://github.tesla.com/orgs/mntc-biw/projects/1).
> The legacy `*_roadmap.md` files were migrated to GitHub Issues on June 4, 2026 and
> **removed** — their full original text is preserved verbatim inside each issue body
> (collapsible "Full original roadmap entry" section) and in git history.

## Use this skill when

- Planning a new feature, enhancement, or strategic improvement
- Starting, updating, or completing roadmap work
- You would previously have edited a `*_roadmap.md` file
- You need to know the status of planned work across the project

## Do not use this skill when

- Filing or fixing a defect in existing behaviour (see Skill: `bug-tracking`)
- Scaffolding the code for an already-planned feature (see Skill: `new-feature`)
- Working on test failures that are not roadmap items (see Skill: `testing-workflow`)

---

## The three GitHub primitives

| Primitive         | Role                               | Where                                                                                                              |
| ----------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| **Issue**         | One roadmap deliverable            | `mntc-biw/mockCMMS` Issues (label `roadmap`)                                                                       |
| **Milestone**     | Groups roadmap work by app/track   | Core CMMS · Reporting App · Planning App · Monitoring/Troubleshooting/Analytics (planned)                          |
| **Project board** | Cross-cutting status visualisation | [Project #1 `mockCMMS Roadmap`](https://github.tesla.com/orgs/mntc-biw/projects/1) (org-owned, linked to the repo) |

> [!NOTE]
> The Project is **org-owned** (`mntc-biw`) and **linked** to the repo — this is the
> modern GitHub Projects (v2) pattern; Projects cannot be owned by a repository.
> Board **fields** (Status/Component/Issue type/Priority/dates) are scriptable; board **views**
> (columns shown, grouping, Board/Roadmap layout) are UI-only and cannot be set via API.

---

## Labels (apply on every roadmap issue)

| Label group | Labels                                                                                                                                                                       |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Type        | `roadmap` (always) + `enhancement`                                                                                                                                           |
| Priority    | `priority: critical`, `priority: high`, `priority: medium`, `priority: low`                                                                                                  |
| Component   | `component: core`, `component: infrastructure`, `component: planning`, `component: reporting`, `component: monitoring`, `component: troubleshooting`, `component: analytics` |
| State       | `status: partial` (started, work remaining)                                                                                                                                  |

Priority mapping: Critical → addressed first; High → current focus; Medium/Low → backlog.

### Component vs milestone

| Concept                 | When to use                                                                                                 |
| ----------------------- | ----------------------------------------------------------------------------------------------------------- |
| **`component:*` label** | **All** issues — which app or area (Core, Infrastructure, Reporting, …). Bugs use this without a milestone. |
| **Milestone**           | **Roadmap/planned work only** — which release bucket / app track. Do **not** put bugs in milestones.        |

| `component:*` label         | Use for                                                                                |
| --------------------------- | -------------------------------------------------------------------------------------- |
| `component: core`           | CMMS application (`src/`, templates, static)                                           |
| `component: infrastructure` | CI/CD, GitHub Actions, release automation, dev tooling, hooks (`.github/`, `scripts/`) |
| `component: <app>`          | Modular apps under `apps/<name>/`                                                      |

## Milestones & board fields

| Milestone                       | Typical component label      | Component value (board) |
| ------------------------------- | ---------------------------- | ----------------------- |
| Core CMMS                       | `component: core`            | Core                    |
| _(cross-cutting, no milestone)_ | `component: infrastructure`  | Infrastructure          |
| Reporting App                   | `component: reporting`       | Reporting               |
| Planning App                    | `component: planning`        | Planning                |
| Monitoring App (planned)        | `component: monitoring`      | Monitoring              |
| Troubleshooting App (planned)   | `component: troubleshooting` | Troubleshooting         |
| Analytics App (planned)         | `component: analytics`       | Analytics               |

Board custom fields: **Status** (Todo / In Progress / Done) · **Component** ·
**Issue type** (Bug/Enhancement/Roadmap/Documentation/Question) · **Priority**
(Critical/High/Medium/Low) · **Milestone** (roadmap items) · **Start date** · **Target date**.

Label changes automatically sync to the **Component**, **Issue type**, and
**Priority** project fields via `.github/workflows/sync-project-fields.yml`.

---

## Workflow: adding a new roadmap item

1. **Search first — never duplicate:** `gh issue list --repo mntc-biw/mockCMMS --search "<keywords>" --state all`
2. **Create the issue** with all labels and the right milestone:

```bash
gh issue create --repo mntc-biw/mockCMMS \
  --title "Short, specific deliverable" \
  --label roadmap --label enhancement \
  --label "priority: high" --label "component: core" \
  --milestone "Core CMMS" \
  --body "Goal + key sub-tasks (checklist) + acceptance criteria. Reference related issues with #<n>."
```

3. **Add it to the board** (or rely on the project Auto-add workflow):

```bash
gh project item-add 1 --owner mntc-biw --url <issue-url>
# Status is set manually or via board UI; Component/Issue type/Priority sync from labels.
```

4. Put **sub-tasks as a checklist** inside the issue body (one issue per deliverable; do not open an issue per checkbox).

## Workflow: working an item

| Transition     | Action                                                                               |
| -------------- | ------------------------------------------------------------------------------------ |
| Start work     | Self-assign (`gh issue edit <n> --add-assignee @me`); board **Status → In Progress** |
| Partially done | Add `status: partial`; note what's done vs remaining in the issue body/comment       |
| Done           | Link the PR/commit; **close** the issue; board moves to **Done**                     |

> [!TIP]
> Reference the issue in commits/PRs with `#<n>` (or `Closes #<n>` to auto-close on merge).

## Where roadmap work lives (quick reference)

| You want…                     | Go to                                                                     |
| ----------------------------- | ------------------------------------------------------------------------- |
| All open roadmap work         | `gh issue list --repo mntc-biw/mockCMMS --label roadmap`                  |
| Work for one app              | add `--label "component: <app>"` or filter by milestone                   |
| Visual status / priorities    | [Project board #1](https://github.tesla.com/orgs/mntc-biw/projects/1)     |
| App architecture & data model | `docs/<App> app/*_concept_and_modular_architecture.md` (design specs)     |
| Detailed planning phase plans | `apps/planning/docs/roadmap/` (phase docs `00`–`06`, kept as design docs) |

## Update rules

- **ALWAYS** apply `roadmap` + `enhancement` + a `priority:*` + a `component:*` label.
- **ALWAYS** assign a milestone for roadmap items and add the issue to the board.
- **NEVER** recreate `*_roadmap.md` files — GitHub is the source of truth.
- **NEVER** duplicate — search existing issues first; link with `#<number>`.
- Completed work stays as a **closed** issue (history), never deleted.
- Concept/architecture docs (`*_concept_and_modular_architecture.md`) and planning phase
  docs (`apps/planning/docs/roadmap/`) remain the home for **design detail** — keep them current.

## Safety

- Confirm a feature's real status against the code before marking an issue done.
- Do not lower coverage thresholds or weaken checks to "complete" a roadmap item.
- For destructive doc operations (deleting/restructuring), confirm with the user first.

_Updated June 9, 2026_
