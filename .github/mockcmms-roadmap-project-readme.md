# mockCMMS Roadmap

Living roadmap for **mockCMMS**. Each card is a GitHub Issue; this board is the
visual single source of truth for planned work, bugs, and infrastructure tasks.

## How it is organized

| Project field           | Role                                                                                                       |
| ----------------------- | ---------------------------------------------------------------------------------------------------------- |
| **Issue type**          | Bug · Enhancement · Roadmap · Documentation · Question                                                     |
| **Component**           | Which app or area: Core · Infrastructure · Reporting · Planning · Monitoring · Troubleshooting · Analytics |
| **Priority**            | Critical · High · Medium · Low (sortable in Table view)                                                    |
| **Status**              | Todo · In Progress · Done                                                                                  |
| **Milestone**           | Roadmap bucket by app (roadmap items only; bugs usually have no milestone)                                 |
| **Start / Target date** | Power the Roadmap (timeline) view                                                                          |

## Labels vs project fields

**Issue labels are the source of truth.** The project fields **Issue type**,
**Component**, and **Priority** are kept in sync automatically by the
`sync-project-fields.yml` GitHub Actions workflow whenever labels change.

| Label                                 | Use for                                                       |
| ------------------------------------- | ------------------------------------------------------------- |
| `component: core`                     | CMMS application (`src/`, templates, static)                  |
| `component: infrastructure`           | CI/CD, GitHub Actions, release automation, dev tooling, hooks |
| `component: <app>`                    | Modular apps under `apps/<name>/`                             |
| `priority: *`                         | Urgency (mirrored to **Priority** field)                      |
| `bug` / `roadmap` / `enhancement` / … | Mirrored to **Issue type** field                              |

## Source docs

- Core: concept/architecture docs under `docs/`
- Apps: `apps/<name>/docs/` and `docs/<App> app/`
- Agent workflow: `.agents/skills/roadmap-tracking/SKILL.md`
