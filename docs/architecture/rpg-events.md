# RPG Event Types and Identity Keys

Status: Draft, awaiting maintainer approval

Owner: maintainer

Scope: specification only. It defines which events the first version records, how each
one is identified, and how late evidence and corrections work. It follows the
[RPG domain contract](rpg-domain-contract.md). The effects of the events are in
[Fatigue, Morale, Stress and Recovery](rpg-psychological-state.md) and in
[Personality, Values, Memory, Relationship and Pilot Traits](rpg-character-social-state.md).
It authorizes no production code or schema migration.

## Current identities

This inventory describes `main` at `dea23a6`.

| Record | Current identity | Can the event ledger use it? |
|---|---|---|
| Career | `pilots.id`, kept stable by the campaign folder, slot and Dossier evidence | Yes |
| Squadron member | `squad_members.id`, given only with complete identity evidence | Yes |
| Mission | Date, start time, normalized mission type and aircraft | Not as it is. A better type table changes the key of an old mission. |
| Claim | A digest of the source path and the line number | No. It changes when the campaign folder moves. |
| Claim confirmation in PilotLog | None. The record is recognized and ignored. | A key is defined below |
| Dossier | Only the latest values are stored | A dated record is defined below |

## Three layers

1. **Evidence records** keep what each source stated. They are Source Facts.
2. **Events** say what happened. Rules produce them from the evidence, or an encounter
   does.
3. **Projections** are the current states. They can be deleted and rebuilt from the events.

## Evidence records

| Record | Key inside the career | What it keeps |
|---|---|---|
| Mission record | The mission key | Raw type, result, damage, wording recognized in the report, formation counts |
| Claim record | The claim key | Decision, when stated, and the campaign date when that decision was first observed |
| Confirmation record | The claim key | Date and time of the confirmation in PilotLog |
| Dossier record | Campaign date and a digest of the kept values | The pilot's mission count, status and rank, and for each detailed companion the identity, status, rank and mission count |

- **Mission key:** date, start minute and aircraft, as the source writes them. PilotClaims
  repeats these fields for each claim. The mission type is not part of the key.
- **Claim key:** the mission key, the enemy aircraft, and a number that separates equal
  claims of one mission, in the order of the file. It uses no path or line number.
- A mission without a start time gets a key only if no other mission has the same date and
  aircraft. Two missions with the same key are ambiguous. In both cases the evidence is
  kept, and no event is produced until the doubt ends.
- **First observed:** PilotClaims has no date for a rejection. The date used is the latest
  campaign date known in the career when the decision was first read. It is stored once
  and never calculated again. It is a probable deduction.
- If PilotClaims and PilotLog disagree about a decision, the decision is unknown.
- A value that a Dossier does not state is kept as unknown. The digest never replaces the
  date, so the same content on two dates gives two records.
- Records keep no campaign path and no text of the reports.

## Event types

| Type | Key after the world and type | Produced from | Payload |
|---|---|---|---|
| `world_started` | None, one for each world | Activation by the player | Activation date, career |
| `character_created` | Character identity, or the role for ground crew | A Dossier record, or activation | Kind of companion, 12 draws, and the name for ground crew |
| `mission_flown` | Mission key | Mission record | Task, result, damage, deductions with their certainty, and 2 draws |
| `claim_submitted` | Claim key | Claim record | Mission event |
| `claim_decided` | Claim key | Claim and confirmation records | Confirmed or rejected |
| `status_changed` | Person, date | Two Dossier records | Group before and after: in service, wounded, killed, or other |
| `rank_changed` | Person, date | Two Dossier records | Rank before and after, and whether it is a promotion |
| `together_interval` | The two people, start date, end date | Two Dossier records | Days, and shared missions when they can be deduced |
| `trait_changed` | Trait, date | The Trait rules | Gained or lost, and the events that caused it |
| `encounter_resolved` | Encounter instance | An encounter | Defined with the encounters |

- The career pilot is one of the people in `status_changed` and `rank_changed`.
- `mission_flown` always stores both draws, for the minor injury and the aftermath, even
  when the result does not use them. A later correction then needs no new draw.
- The 12 draws of `character_created` are two for each of the four Personality dimensions
  and the two Values.
- Memories, regard changes and recovery are not events. They are effects of these events
  in the projections.
- A single incident may support events of different types, such as a mission in which the
  pilot was shot down and a later wounded status. Each effect belongs to exactly one type.

### What counts from activation

- Missions, claims for them and their decisions count when the mission date is after the
  activation date. A mission on the activation date itself does not count, because nothing
  tells whether it came first.
- The latest Dossier record up to the activation date is the baseline for statuses, ranks
  and intervals. It causes no change by itself.
- The two ground crew are created on the activation date. So are the companions that the
  baseline lists with complete identity.

## Event identity

`event_id` is `evt-v1:` followed by the SHA-256 digest of a JSON array with the world, the
type, the parts of the key and the revision. The array uses UTF-8, no spaces, dates as
`YYYY-MM-DD` and times as `HH:MM`. Text is trimmed, normalized to NFC and case-folded.

- The same evidence always gives the same `event_id`, whatever the import order.
- `campaign_world_id` is a random opaque value created once at activation. It is stored,
  never derived from a name, folder or slot. Two worlds therefore never share an event.
- Display names, roster positions and `recorded_at` are never part of a key.
- For `together_interval`, the two people are sorted, so A with B equals B with A.

## Revisions and corrections

Events are only added. After each import, the rules calculate from all evidence the set of
events that should exist, and compare it with the latest revision of each key.

| Comparison | What is added |
|---|---|
| The key is new | Revision 1, with new draws if the type has them |
| Same date and payload | Nothing |
| Different date or payload | The next revision, with the original draws |
| The evidence no longer supports the event | The next revision, marked as withdrawn |
| A withdrawn event is supported again | The next revision, with the original draws |

- A revision above 1 is the correction event that RPG-CORRECT-001 requires. Its
  `causal_parent_ids` contain the previous revision.
- Projections read only the latest revision of each key and ignore withdrawn ones.
- Draws belong to the key, not to the revision. They are never drawn again.
- `encounter_resolved` does not come from evidence. A correction of an earlier event never
  withdraws it, because the player lived that moment.
- If the source changes the date, time or aircraft of a mission, its key changes. The old
  event is withdrawn, and a new one is created with new draws.
- Disappearance of a record from a file withdraws nothing. The evidence was seen, and a
  missing record is not negative evidence.

## Order of events

Events are sorted by these four parts, all taken from the evidence:

1. `effective_at`, the campaign date;
2. time of day, with events without a time after the others;
3. type, in this order: `world_started`, `character_created`, `mission_flown`,
   `claim_submitted`, `claim_decided`, `encounter_resolved`, `together_interval`,
   `rank_changed`, `status_changed`, `trait_changed`;
4. the parts of the key.

| Type | Date | Time |
|---|---|---|
| `mission_flown`, `claim_submitted` | The mission | Start of the mission |
| `claim_decided` | The confirmation record. Without one, the date when it was first observed. | That of the confirmation record, or none |
| `status_changed`, `rank_changed` | The Dossier that first states the new value | None |
| `together_interval` | Its end date | None |
| `character_created` | The earliest Dossier with complete identity, or activation | None, but always first on its date |
| `trait_changed` | The date of the event that completed the condition | None, and always last |

`claim_submitted` is applied together with its mission, at the place that the
[order of the four states](rpg-psychological-state.md#order-late-evidence-and-corrections)
gives to claims.

## Storage rules

- Evidence, events and projections of one import are saved in one transaction. If one
  fails, none is saved.
- `event_id` is unique. Adding an existing one is a mistake, not a second consequence.
- A new `ruleset_version` never rewrites old events. The version in use is recorded, and
  changing the rules of an existing world is an explicit migration.
- If the database is lost, the draws, the names of the ground crew and the encounters are
  lost with it. The game files cannot restore them, so backups must include the ledger.

## Evaluation cases

| # | Given | Expected |
|---:|---|---|
| 1 | The same PilotLog is imported twice | No new event |
| 2 | One mission is imported, then its type gains a name in the type table | Same key, revision 2, same draws |
| 3 | A result is corrected from completed to forced landing | Revision 2, and the injury draw stored in revision 1 is used |
| 4 | The campaign folder is moved, and the career is recognized | No new event |
| 5 | Two equal claims in one mission, one confirmed and one rejected | Two claims, two decisions |
| 6 | A claim has no decision | `claim_submitted` only |
| 7 | A rejection is first read when the latest known date is day 12 | `claim_decided` on day 12, and still on day 12 after later imports |
| 8 | Case 7, then PilotLog confirms the claim | The decision is unknown, and `claim_decided` is withdrawn |
| 9 | Confirmed in PilotClaims, confirmation record on day 5 | `claim_decided` on day 5 |
| 10 | Dossiers of days 0 and 10, both people in service | One interval of 10 days |
| 11 | Case 10, then a late Dossier of day 4, both in service | The interval 0 to 10 is withdrawn, 0 to 4 and 4 to 10 are added, and the days are still 10 |
| 12 | Wounded is first stated on day 10, then a late Dossier states it on day 6 | The event of day 10 is withdrawn, and one is added on day 6 |
| 13 | A companion created on day 10 is found in a late Dossier of day 4 | `character_created` revision 2 on day 4, same draws |
| 14 | A mission on the activation date | No event |
| 15 | A mission disappears from PilotLog | Nothing is withdrawn |
| 16 | A mission has no start time, and another has the same date and aircraft | Both are kept as evidence, with no event |
| 17 | Two careers with the same name, squadron, dates and missions | No `event_id` in common |
| 18 | The projections are deleted and rebuilt | Equal states, and no new event |
| 19 | The same evidence in any order, with the same draws for each key | The same latest revisions and equal states |
| 20 | The import fails while saving a projection | No evidence, event or projection of that import is saved |

In case 19 the number of revisions may differ, because it records how the evidence
arrived. Only the latest revision of each key must be equal, apart from its number.

## Open points

- The confirmation record in PilotLog was observed in one real career. The parser
  recognizes it but does not read its date.
- No dated record of a rejection is known.
- Migration of the claim identity in use today is a separate decision.
- The size of the ledger must be measured with a long career before implementation.
