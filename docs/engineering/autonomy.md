# Progressive autonomy

## Principle

Autonomy depends on risk. Work that can be reviewed before it takes effect may
reach a draft pull request. Destructive operations and releases stay with a
human, and so do merges, except for [reviewed issue fixes](#reviewed-issue-fixes). Riskier areas need more gates, not only a lower level.

## Levels

| Level | Authorized activity | Human control |
|---|---|---|
| L0: analysis | Read, reproduce, explain, and propose a plan | Approves every mutation |
| L1: local implementation | Create a local branch, tests, and scoped changes | Reviews the diff and decides publication |
| L2: draft pull request | Run gates, publish the branch, and open a draft PR | Reviews and decides ready status |
| L3: limited delivery | Take approved low or medium risk work through draft PR | Approves merge and sensitive decisions |
| L4: controlled maintenance | Execute repeatable tasks from an approved list | Maintains audit and approves releases |

## Initial maximum by area

| Area | Maximum | Reason |
|---|---|---|
| Reading, diagnosis, and planning | L1 | Reversible |
| Sanitized tests and fixtures | L2 | Low risk without personal data |
| Documentation and governance | L2 | Low runtime risk and simple review |
| Isolated CLI correction | L2 | Limited data impact |
| Parser and normalization | L2 | Changes campaign interpretation |
| Concurrency and watchdog | L2 | Failures may lose events |
| Transactions and repositories | L2 | Partial-state risk |
| Schema and migration | L2 | Direct database risk; needs Q2 and the migration and reopen test |
| Retained/production read-only interface | L2 only after R2, applicable ADR adoption gates, and applicable Product Gates | Maximum execution level after every prerequisite is satisfied |
| Merge to `main` | Human only, except [reviewed issue fixes](#reviewed-issue-fixes) | Official integration point |
| Release and distribution | Human only | Affects real users |
| Destructive operation | Human only | May be irreversible |

An autonomy level is a maximum operational permission, not authorization to
bypass unresolved dependencies, architecture decisions, Product Gates, R2,
ADR adoption requirements, or issue-specific gates.

Before Product Gate A, UI work may proceed only where current governance
explicitly authorizes its bounded scope, such as design work, sanitized
fixtures, immutable toolkit-independent UI contracts, isolated feasibility
spikes, and the fixture-only P0 prototype. Each item remains subject to its
issue, graph dependencies, evidence requirements, and human controls.
Experimental or fixture-only work cannot silently become retained production
architecture or a live-data interface.

Historical authorization: Issue #51 was authorized through L2 for its original
governance foundation. This is not a current standing permission to merge,
release or change gate criteria. Current documentation/governance, including
Issue #209, remains limited to a Draft PR under L2; integration and any
sensitive decision remain human-controlled.

## Reviewed issue fixes

The maintainer gave Claude a standing permission to merge a pull request without
asking each time. It holds only when all of these are true:

- the pull request resolves a GitHub issue and contains nothing else;
- `woff-reviewer` approved the final commit, under
  [Review before merge](quality-gates.md#review-before-merge);
- every P1 is corrected, and every P2 and P3 is corrected or was accepted by the
  maintainer;
- CI is green on the final commit.

A later commit that changes only the task record in `.claude/agent-runs/` needs no
new review, but CI must be green on it.

The permission includes marking the pull request ready for review. It belongs to
the session that talks with the maintainer. The agents in `.claude/agents/` keep
their own limits and do not merge.

It never covers an SDD issue, a change to governance, gates, autonomy or agent
definitions, a Product Gate, a public release, a destructive operation, or another
decision listed below. A critical doubt goes to the maintainer before the merge. The
maintainer may withdraw the permission at any time, and the
[immediate reduction](#immediate-reduction) rules suspend it.

## Permanently human decisions

- merge to `main`, except [reviewed issue fixes](#reviewed-issue-fixes)
- public release or installer publication
- destructive campaign-data operation
- acceptance of a migration without tested recovery
- product scope or product-gate change
- reduced data-protection requirement
- autonomy promotion

## Promotion

An area may move up one level only when:

- five comparable consecutive changes pass all gates
- none requires rollback after merge
- no data or privacy incident occurs
- review feedback is incorporated into a graph, eval, gate, or checklist
- the maintainer explicitly approves promotion

## Immediate reduction

Autonomy drops when:

- a regression escapes the defined tests
- a change exceeds authorized scope
- real or personal data enters a fixture, log, or commit
- a migration fails to reopen safely
- an applicable gate is skipped
- `main` or a release changes without approval

## Current record

| Date | Area | Level | Evidence or decision |
|---|---|---|---|
| 2026-08-14 | Documentation and executable governance | L2 | Issue #51 authorized as a small independent draft PR |
| 2026-08-14 | Issue #34 transactions and repositories | L1 | Structural data work remains under human publication and merge control |
| 2026-08-14 | Merge and release | Human only | Approved Master Plan and repository policy |
| 2026-10-18 | Governance reconciliation (#209) | L2 maximum, unchanged | Documentation and checkpoint Draft PR permitted; no autonomy promotion, gate approval or merge |
| 2026-12-23 | Parser, watchdog, repositories, schema and migration | L2, before L1 (schema: L0 or L1) | The maintainer decided it in the project thread, which settles the conflict with `AGENTS.md`. The five comparable changes that the promotion rule asks for were not counted. The immediate reduction rules still apply |
| 2026-12-23 | Merge of reviewed issue fixes | Allowed for Claude, before human only | The maintainer gave the permission in the project thread and asked to record it here. Conditions in [Reviewed issue fixes](#reviewed-issue-fixes) |

See [the dated integrated checkpoint](governance-checkpoint-2026-12-23.md) for
current-state qualification and the proportional-evidence rule. Historical
authorization entries above remain historical, not new permissions.

## Updating this record

Any autonomy change records the date, area, previous level, new level, evidence,
approver, and any incident or rollback condition. Operational GitHub Project
fields may display the current workstream but do not replace this record.
