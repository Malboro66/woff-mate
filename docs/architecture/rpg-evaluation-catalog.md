# RPG Evaluation Catalogue

Status: Approved by the maintainer on 2026-12-24. Specification only

Owner: maintainer

Scope: the cases that an implementation of the [RPG domain contract](rpg-domain-contract.md)
must pass. It adds the cases that no single definition covers, and shows which case proves
each rule. It registers nothing in the project graph: an eval enters
[`evals.md`](../engineering/evals.md) with the work item that implements it.

## Where the cases are

| Prefix | Cases | Source |
|---|---:|---|
| `PSY` | 30 | [Fatigue, Morale, Stress and Recovery](rpg-psychological-state.md#evaluation-cases) |
| `SOC` | 65 | [Personality, Values, Memory, Relationship and Pilot Traits](rpg-character-social-state.md#evaluation-cases) |
| `EVT` | 33 | [Event Types and Identity Keys](rpg-events.md#evaluation-cases) |
| `CON` | 15 | This document |
| `ENC` | 37 | [Encounters](rpg-encounters.md#evaluation-cases) |

`PSY-7` is case 7 of the first table. A number is never reused: a removed case leaves a gap,
and a new one goes at the end. The two lists of properties that follow the first two tables
are also required.

## Rules for the tests

- Each case is Given, Event and Expected State, with exact numbers.
- Draws are given by the test. No test depends on chance or on the computer's clock.
- Data is invented. No real campaign, name, path or report enters the repository.
- Cases that belong to several days run twice: in campaign order, and with the evidence read
  in the reverse order. Both must end equal, with the exceptions in
  [Evaluation cases](rpg-events.md#evaluation-cases) of the events.
- A property is tested with many generated histories and a fixed seed.

| Level | Proves | Uses |
|---|---|---|
| Rules | Numbers, limits, bands and Traits | Events in memory, no database |
| Ledger | Keys, revisions, draws and rebuilding | A temporary database |
| Import | From invented game files to the final state, in one transaction | The production file processor |

## Contract cases

Unless stated, the conditions are those of the definitions: P starts at 0, 75, 0, flies usual
tasks and has draw 99; A and B have 50 in every dimension and value.

| # | Given | Event | Expected state |
|---:|---|---|---|
| 1 | The career in [One complete career](#one-complete-career) | All its evidence | The final state shown there |
| 2 | Case 1 | The result of day 3 is corrected to crash landing | P 0, 67, 13. Regard of A for P 56. A has no memory of a shoot-down. |
| 3 | Case 1 | The evidence is read again, in reverse order | The same state and no new event |
| 4 | Two worlds with equal evidence | One receives another mission | The other does not change |
| 5 | Any state | The application stays open for 30 days, or the computer's clock changes | No event and no change |
| 6 | A mission without a valid date | Its date becomes known | Nothing before. Afterwards, the same as if the date had been known from the start |
| 7 | A squadron member with a name but without complete identity | He is listed as killed | He is shown. Nobody gets an event, memory or change from it |
| 8 | A is in one position of the roster | The next Dossier lists him in another position | The same Personality, Values, Memories and Relationships |
| 9 | `PSY-29`, a simulated minor injury | The Dossier states a wound on the same date | 17, 45, 47. The simulated injury no longer counts, and the mission record is unchanged |
| 10 | Case 1 | The player edits or deletes the diary text of day 3 | No event and no change |
| 11 | Case 1 | The trace of the morale of P is requested | Each change names its rule, its ruleset version and its event |
| 12 | Case 1 | The roster, claims, losses and mission totals are read | Neither ground crew member appears, and the totals equal those of the game |
| 13 | A world on ruleset 1 | The application starts to supply ruleset 2 | No change until the world is explicitly migrated |
| 14 | An active career with a world | A new career starts in the same slot | A new world with none of the old state, unless the player chooses to continue |
| 15 | `PSY-27`, whose trace names the evidence, the rule and "probable" for both deductions | A claim linked to that mission is read | 12, 76, 12. The contact becomes certain in a revision and still adds 4 of stress only once. The claim adds 5 of morale. The mission record, every status and the victories do not change, and no companion is stated as dead |

### One complete career

It uses the four definitions together. Activation is on day 0.

| Day | Evidence | P: fatigue, morale, stress |
|---:|---|---|
| 0 | The Dossier states P, A and B in service, with ranks and mission counts | 0, 75, 0 |
| 1 | A mission with one claim | 12, 80, 6 |
| 3 | A mission, shot down and alive | 22, 68, 30 |
| 4 | PilotLog confirms the claim | 15, 72, 24 |
| 10 | The Dossier states B killed, and the mission count of A 2 higher. P and A are in service. | 0, 67, 15 |

On day 10, after the events:

| State | Value |
|---|---|
| Familiarity of A with P | 32: start 20, 10 days and 2 shared missions |
| Familiarity of A with B | 20: B was not in service at the end of the interval |
| Regard of A for P | 59: 50, then +3, +2 and +4 |
| Values of A | Unchanged, because his regard for B was below 60 |
| Memories of A | Death of B 90, shoot-down of P 53, confirmed claim 28 |
| Traits of P | None |

Without encounters, the ledger has 23 events: 1 `world_started`, 4 `character_created`, 3 first known statuses,
3 first known ranks, 2 `mission_flown`, 1 `claim_submitted`, 1 `claim_decided`, 1
`status_changed` for the death of B, 6 `days_together` and 1 `shared_missions`.

## Which case proves each required evaluation

| [Required evaluation](rpg-domain-contract.md#required-evaluations) | Cases |
|---|---|
| 1. Identical events, equivalent state | `EVT-18`, `EVT-19`, `CON-3` |
| 2. Repeated events | `EVT-1`, `EVT-4`, `CON-3` |
| 3. Unknown evidence and dates | `PSY-28`, `PSY-30`, `SOC-34`, `SOC-41`, `EVT-6`, `CON-6` |
| 4. Simulated data is never a source fact | `PSY-24`, `CON-9` |
| 5. Isolated worlds | `EVT-17`, `CON-4`, `CON-14` |
| 6. Computer clock | `CON-5` |
| 7. Derived state is rebuilt | `EVT-18`, `SOC-2`, `SOC-16` |
| 8. Stable identity | `SOC-65`, `CON-8` |
| 9. Incomplete identity | `CON-7` |
| 10. Narrative cannot alter facts | `CON-10` |
| 11. Causes and rule version | `CON-11`, `CON-13` |
| 12. Stored draws | `EVT-3`, `EVT-13`, `SOC-35`, `SOC-64`, `PSY-11` |
| 13. Corrections | `PSY-11`, `PSY-20`, `SOC-28`, `SOC-57`, `CON-2` |
| 14. Before activation | `SOC-29`, `SOC-56`, `SOC-61`, `EVT-14` |
| 15. Deductions | `CON-15`, `PSY-28` for silence, and `EVT-9` and `EVT-21` for a date that evidence states |
| 16. Fictional people | `SOC-65`, `CON-12` |

Each invariant of the contract also has a case:

| Invariant | Cases |
|---|---|
| RPG-AUTH-001 | Rows 4 and 16 |
| RPG-FACT-001 | Row 3, `EVT-15` |
| RPG-INFER-001 | Row 15 |
| RPG-NARRATIVE-001 | Row 10 |
| RPG-TIME-001 | Row 6 |
| RPG-TIME-002 | `PSY-2`, `PSY-3`, `PSY-5`, `PSY-6`, `SOC-15`, `CON-6` |
| RPG-REPLAY-001, RPG-EVENT-001 | Rows 1 and 2 |
| RPG-CORRECT-001 | Row 13 |
| RPG-WORLD-001, RPG-WORLD-002 | Row 5 |
| RPG-TRACE-001 | Row 11 |
| RPG-IDENTITY-001, RPG-IDENTITY-002 | Rows 8 and 9 |
| RPG-FICTION-001 | Row 16 |
| RPG-RANDOM-001 | Row 12 |
| RPG-START-001 | Row 14 |

## Before the current formulas are replaced

The characterization tests named in the
[legacy inventory](rpg-legacy-inventory.md#tests-that-preserve-this-behavior) must pass. They prove that
adding the ledger does not change current behavior by accident.

## What tests cannot prove

These need a person, and a playtest before the ruleset becomes final:

- whether the numbers feel right during a campaign;
- whether the descriptors and Traits suit what the player did;
- whether the text sounds natural and right for the period.
