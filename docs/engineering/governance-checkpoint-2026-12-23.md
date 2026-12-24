# WoFF Mate — Integrated governance checkpoint (2026-12-23)

**Status:** record of the integrated state, **not a Product Gate decision**
**Verified `main`:** `18736cd` (after PR #243), compared with GitHub on 2026-12-23
**Versions in `woff/version.py`:** see that file; SQLite schema is 3.6 since #46

This checkpoint replaces the status table and work queues of the
[2026-10-18 checkpoint](governance-checkpoint-2026-10-18.md), which stays as a
historical record. The authority order, the proportional-evidence rule and the
real-source evidence rules in its sections 1, 4 and 6 still apply. Check `main`
and GitHub again before a decision: this page is dated, not live.

## Status

| Area | Verified fact | Boundary |
|---|---|---|
| Product Gates A to D | None approved | CI, a merged pull request or a prototype approves no gate |
| First R1 | FAIL at `f8da6c3d4da3264c025303d851f8bd2fcf1d8f4b` | Its findings #142 to #147 are closed, but the affected scope has not been reviewed again |
| Startup reconciliation | #142 closed; PR #215 and PR #223 | Not a repeated R1 |
| Mission and diary atomicity | #146 closed; PR #222 | Missions already stored without a diary are not repaired |
| Snapshot memory limit | #147 closed; PR #242 | Limits source bytes, not what a parser builds |
| Squadron catalog | #98, #29 and #46 closed; PR #208, #236, #239 and #234 | Only the cataloger uses the stored payload so far |
| Dossier ranks | #195 closed; PR #200 | Scoped to the attested ranks |
| Same-name careers | #87 **open**, blocked on evidence | Member of cycle 3.3.0 |
| Cycle 3.3.0 | Active; only #87 and the maintainer's approval remain, tracked in #50 | CI does not close it |
| Cycle 3.4.0 | Active; only #101 remains | Needs evidence that tells a transfer from an incomplete roster |
| UI toolkit | ADR accepted on 2026-10-05: PySide6 + Qt Widgets 6.11.2 | Does not authorize P1 |
| Security governance | #152, #153 and #154 closed; private vulnerability reporting is on | #155 stays open until the first public binary |
| RPG and social simulation | Draft domain contract, PR #238 | A draft authorizes no implementation; needs Gate C |

## What Product Gate A still needs

1. A disposition of #87.
2. A new R1 of the affected scope, on an exact `main` revision.
3. The reliable-companion and recovery demonstration with real data.
4. The `SEC-GATE` record.
5. The maintainer's explicit approval.

## Maintainer decisions

Decided by the maintainer later on 2026-12-23:

- Q4 is split into [Q4 for each change and Q4-RELEASE](quality-gates.md#q4-windows-and-packaging).
- Parser, watchdog and database work may reach a draft pull request:
  [autonomy record](autonomy.md#current-record).
- The Spec-Driven Development pilot ended. The process stays as
  [an option](spec-driven-development.md#when-it-applies) for large or hard-to-undo
  work, only when the maintainer asks for it.
- Claude may merge [reviewed issue fixes](autonomy.md#reviewed-issue-fixes) without
  asking each time.

## Limits of this checkpoint

It compared the graph and documents with issue and pull request states. It is not a
Full Application Review and ran no physical Windows session.
