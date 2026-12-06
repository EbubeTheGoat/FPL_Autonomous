# Issues

One file per issue. The loop driver reads these files; the coding agent updates them.

## Frontmatter fields

| field | values |
|---|---|
| `id` | unique, zero-padded (`007`) |
| `title` | one line |
| `status` | `open`, `in_progress`, `blocked`, `ready_for_gate`, `done`, `escalated`, `proposed`, `wontfix` |
| `owner` | `agent` (the loop works on it) or `human` (the loop skips it and lists it) |
| `priority` | `1` highest ... `5` lowest |
| `depends_on` | list of ids that must be `done` first, e.g. `[001, 003]` |

Keep frontmatter values on one line, with no trailing comments.

## Who may change `status`

| status | set by |
|---|---|
| `open`, `proposed`, `wontfix` | human (or the driver, after you approve or answer) |
| `in_progress`, `ready_for_gate` | agent |
| `blocked` | agent (it must also write a `## Questions` section) |
| `done`, `escalated` | the driver only, after the independent gate passes or the attempts run out |

## Writing good issues

A good issue has testable acceptance criteria and points at the project documents instead of
restating rules. If a rule is undecided, say so. The agent is instructed to ask rather than guess,
so an honest "undecided" produces a useful question instead of invented behaviour.
