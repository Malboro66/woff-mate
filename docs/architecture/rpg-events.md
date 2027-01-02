# RPG Event Types and Identity Keys

Status: Approved by the maintainer on 2026-12-24. Its rules are on `main`

Owner: maintainer

Scope: specification only. It defines which events the first version records, how each
one is identified, and how late evidence and corrections work. It follows the
[RPG domain contract](rpg-domain-contract.md). The effects of the events are in
[Fatigue, Morale, Stress and Recovery](rpg-psychological-state.md) and in
[Personality, Values, Memory, Relationship and Pilot Traits](rpg-character-social-state.md).
It authorizes no production code or schema migration.

The rules for the events that come from the evidence are in `woff/rpg_events.py`, in memory
only, those for `trait_changed` in `woff/rpg_traits.py`, and the goals in `woff/rpg_goals.py`. The tables are in `woff/repositories/rpg_tables.py` and are read and written by
`woff/repositories/rpg_world.py`. `woff/rpg_import.py` activates a career and updates its
world in the transaction of each import. The player activates it in the career window, so every other career
is without it. The flight companions are in `woff/rpg_formation.py`, and the encounters, by
[their definition](rpg-encounters.md), in `woff/rpg_encounters.py`.

## Current identities

This inventory describes `main` at `dea23a6`.

| Record | Current identity | Can the event ledger use it? |
|---|---|---|
| Career | `pilots.id`, kept stable by the campaign folder, slot and Dossier evidence | Yes |
| Squadron member | `squad_members.id`, given only with complete identity evidence | Yes |
| Mission | Date, start time, normalized mission type and aircraft | Not as it is. A better type table changes the key of an old mission. |
| Claim | A digest of the file name and the line number | No. It changes with the pilot slot or the position of the line. |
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
| Confirmation record | The mission key, the enemy aircraft and a number that separates equal confirmations | Date and time of the confirmation in PilotLog |
| Dossier record | Campaign date and a digest of the kept values | The pilot's mission count, status and rank, and for each detailed companion the identity, status, rank and mission count |
| Flight record | The mission key | Squadron and names of the pilot's formation in `mission.log`, and whether the game's files of real pilots have each name |

- **Mission key:** date, start minute and aircraft, as the source writes them. PilotClaims
  repeats these fields for each claim. The mission type is not part of the key.
- **Claim key:** the mission key, the enemy aircraft, and a number that separates equal
  claims of one mission, in the order of the file. It uses no path or line number.
- A mission without a start time gets a key only if no other mission has the same date and
  aircraft. A mission with a start time is not affected by it. Two different records with
  the same complete key in one reading of a file are ambiguous. Ambiguous evidence is
  kept, and it produces no event until the doubt ends.
- **Changed records:** when a later reading of the file states other values for a key, the
  later reading replaces the values, and a revision follows. A value that the later reading
  does not state, such as a claim without its decision, denies nothing: the known one stays.
- **Matching confirmations:** PilotLog does not say which of several equal claims it
  confirms. In each group of equal claims, the confirmations go first to those that
  PilotClaims states as confirmed, then to those without a decision, in the order of the
  file. If one is still left, the sources disagree, and every decision in the group is
  unknown.
- **First observed:** PilotClaims has no date for a rejection. The date used is the latest
  campaign date known in the career when the decision was first read, and never earlier
  than the mission. It is a probable deduction. Like a draw, it is stored once and never
  calculated again.
- A value that a Dossier does not state is kept as unknown. The digest never replaces the
  date, so the same content on two dates gives two records.
- Records keep no campaign path and no text of the reports.

## Event types

| Type | Key after the world and type | Produced from | Payload |
|---|---|---|---|
| `world_started` | None, one for each world | Activation by the player | Activation date, career |
| `character_created` | Character identity, or the role for ground crew | A Dossier record, or activation | Kind of companion, whether he was known at activation, 12 draws, and the name and title for ground crew. For a flight companion, his name and the date on which a Dossier detailed another man with it |
| `mission_flown` | Mission key | Mission record and the claims linked to it | Task, result, damage, deductions with their certainty, and 2 draws |
| `claim_submitted` | Claim key | Claim record | Event key of the mission |
| `claim_decided` | Claim key | Claim and confirmation records | Confirmed or rejected |
| `status_changed` | Person, date | Dossier records, and PilotSquads for one who [stayed in the old squadron](rpg-character-social-state.md#evidence-that-the-game-supplies) | Normalized status before and after: in service, leave, wounded, killed, prisoner, retired, missing or another stated value |
| `rank_changed` | Person, date | Dossier records | Rank before and after, and whether it is a promotion, by the [rank order](rpg-rank-order.md) |
| `days_together` | The two people, start date, end date | Two consecutive Dossier records that state both statuses, both in service | Number of days |
| `shared_missions` | Companion, start date, end date | Two consecutive Dossier records that also state his mission count, with every known status between them in service, and the missions of the pilot | Number of missions |
| `flown_together` | Flight companion, mission key | A flight record | One mission |
| `trait_changed` | Trait, date | The Trait rules | Gained or lost, and the event keys that caused it |
| `squadron_changed` | Pilot, date | PilotSquads states another squadron at the end of that date than before it | None. Since ruleset 4. The [squadron morale](rpg-squadron-morale.md#transfer-of-the-pilot) begins again |
| `medal_received` | Pilot, name of the medal | The first Dossier that states it, after the first whose record keeps medals | The name. Since ruleset 5 |
| `goal_set` | Pilot, date, number of the choice on that date | The player sets a [personal goal](rpg-personal-goals.md) | The goal, its term, and the men of the companions' goal |
| `goal_given_up` | The key of `goal_set` | The player gives it up | None |
| `goal_ended` | The key of `goal_set` | The [rules of the goals](rpg-personal-goals.md#how-a-goal-ends) | Met, missed or closed, why, and the keys of the events and the evidence records that decided it |
| `rules_changed` | Number of the ruleset | The player accepts newer rules for a story | That number. It has no effect. [Grief](rpg-grief.md#events-and-rules-in-use) counts only what happens after its date, the latest known one |
| `encounter_considered` | Campaign date | The [rules of the encounters](rpg-encounters.md#when-an-encounter-happens) | Three draws and the offer, or none |
| `encounter_resolved` | The key of the offer | The answer of the player | Answer, class, and effects on people and on the pilot. In the group [Grief](rpg-grief.md#the-four-encounters), also the dead man and what the answer takes from the grief. In encounter 21 and the group [The squadron](rpg-squadron-morale.md#three-encounters), also what it gives the squadron |

- The career pilot is one of the people in `status_changed` and `rank_changed`.
- `mission_flown` always stores both draws, for the minor injury and the aftermath, even
  when the result does not use them. A later correction then needs no new draw.
- Damage is true when the report states it. False means only that the report does not state it.
- A decision on a claim may come after the death of the pilot. It keeps its date, and a Trait may follow it, because the
  victory was won before.
- In `mission_flown`, enemy contact is certain, probable or unknown. The number of machines
  that did not return is always probable, or unknown when a count is missing.
- The 12 draws of `character_created` are two for each of the four Personality dimensions
  and the two Values.
- **Known at activation:** the ground crew, and a companion listed by a Dossier of the latest
  date up to activation. It gives the start of Familiarity.
- **First known value:** when a status or rank is known for the first time, the event has
  `unknown` as the value before. It sets the value and has no other effect.
- Changes inside one status group, such as `Wounded` to `In Hospital`, normalize to the
  same status and produce no event.
- Certain enemy contact comes from a linked claim, but it is part of `mission_flown`. Its
  effect is applied once there, and never by `claim_submitted`.
- `days_together` and `shared_missions` are separate because a Dossier may state a status
  and not a mission count.
- Two ground crew have no Dossier status. Their `days_together` runs from activation to the
  first Dossier date after it, and then between consecutive Dossier dates of the career. With one ground crew member, only the status of the other
  person is needed.
- Memories, regard changes and recovery are not events. They are effects of these events
  in the projections.
- A single incident may support events of different types, such as a mission in which the
  pilot was shot down and a later wounded status. Each effect belongs to exactly one type.

### What counts from activation

- Missions, claims for them and their decisions count when the mission date is after the
  activation date. A mission on the activation date itself does not count, because nothing
  tells whether it came first.
- The latest known value up to the activation date is the baseline of each status, rank and
  mission count. It produces a first known value, dated on the activation date.
- An interval that begins before activation is counted from the activation date. Shared
  missions need a mission count stated on the activation date or later at both ends.
- The two ground crew are created on the activation date. So are the companions that the
  baseline lists with complete identity.

## Event identity

Each event has two identities, both SHA-256 digests of a JSON array:

- `event_key` is `evk-v1:` and the digest of the world, the type and the parts of the key.
  It is the same for every revision.
- `event_id` is `evt-v1:` and the digest of the `event_key` and the revision number.

The arrays use UTF-8, no spaces, dates as `YYYY-MM-DD` and times as `HH:MM`. Text is
trimmed, normalized to NFC and case-folded.

- References inside payloads and ties between memories use `event_key`. The order of
  events uses the parts of the key, never the digest. Only
  `causal_parent_ids` of a correction names an `event_id`, that of the previous revision.
- The same evidence always gives the same `event_key`, whatever the import order.
- `campaign_world_id` is a random opaque value created once at activation. It is stored,
  never derived from a name, folder or slot. Two worlds therefore never share an event.
- Display names, roster positions and `recorded_at` are never part of a key.
- For `days_together`, the two people are sorted, so A with B equals B with A.

## Revisions and corrections

Events are only added. After each import, the rules calculate from all evidence the set of
events that should exist, and compare it with the latest revision of each key.

| Comparison | What is added |
|---|---|
| The key is new | Revision 1, with new draws if the type has them |
| Same date, payload and origin | Nothing |
| Different date, payload or origin, such as a deduced date that a record then confirms | The next revision, with the original draws |
| The evidence no longer supports the event | The next revision, marked as withdrawn |
| A withdrawn event is supported again | The next revision, with the original draws |

- A revision above 1 is the correction event that RPG-CORRECT-001 requires. Its
  `causal_parent_ids` contain the previous revision.
- Each revision keeps the evidence known when it was added. More evidence for the same
  content adds nothing.
- Projections read only the latest revision of each key and ignore withdrawn ones.
- Draws belong to the key, not to the revision. They are never drawn again.
- `encounter_considered` and `encounter_resolved` do not come from evidence. A correction of an earlier
  event never withdraws them: it closes an open offer, and an answer was lived by the player.
- `trait_changed` comes from the other events. It is calculated and compared in the same way,
  after the events of the evidence. Its payload names, by `event_key`, the events that were
  counted when the Trait changed.
- `goal_ended` comes from the other events and the evidence records together, and is compared in the same way, after the Traits.
  `goal_set` and `goal_given_up` are choices of the player, so a correction never withdraws them.
- Disappearance of a record from a file withdraws nothing. The evidence was seen, and a
  missing record is not negative evidence.
- A mission with another date, start time or aircraft is another mission, even if it is in
  the place of one that disappeared. Both are kept. No file examined shows WoFF changing
  these fields after the flight.

## Order of events

Events are sorted by these four parts, all taken from the evidence:

1. `effective_at`, the campaign date;
2. time of day, with events without a time after the others;
3. type, in this order: `world_started`, `character_created`, `mission_flown`,
   `claim_submitted`, `claim_decided`, `encounter_resolved`, `days_together`,
   `shared_missions`, `flown_together`, `rank_changed`, `medal_received`, `status_changed`, `squadron_changed`, `trait_changed`,
   `goal_given_up`, `goal_ended`, `goal_set`, `rules_changed`, `encounter_considered`;
4. the parts of the key, compared one by one in the order of the event types table. A claim
   decision also uses the number that separates equal claims.

| Type | Date | Time |
|---|---|---|
| `world_started` | Activation | None, but always first |
| `mission_flown`, `claim_submitted` | The mission | Start of the mission |
| `claim_decided` | The confirmation record. Without one, the date when it was first observed. | That of the confirmation record, or none |
| `status_changed`, `rank_changed`, `medal_received` | The Dossier that first states the new value | None |
| `days_together`, `shared_missions` | The end date | None |
| `encounter_resolved` | The campaign date when the player had it | None |
| `character_created` | The earliest Dossier with complete identity, or activation | None, but before all others on its date except `world_started` |
| `flown_together` | The mission | Start of the mission |
| `trait_changed` | The date of the event that completed the condition | None, after all the others except those of the goals, `rules_changed` and `encounter_considered` |
| `goal_set`, `goal_given_up` | The latest known campaign date when the player chose | None, after the Traits |
| `goal_ended` | The [end of the goal](rpg-personal-goals.md#how-a-goal-ends) | None, after the Traits |
| `encounter_considered` | The date considered | None, and always last |

`claim_submitted` is applied together with its mission, at the place that the
[order of the four states](rpg-psychological-state.md#order-late-evidence-and-corrections)
gives to claims.

## Storage rules

- Evidence, events and projections of one import are saved in one transaction. If one
  fails, none is saved.
- **A failure of the rules never costs a record of the game.** WoFF writes over its Dossier, so an import
  refused for the story would lose it. When the rules fail, the story keeps the state that it had and waits. The import goes on, and what its file states is
  kept as evidence. The next import calculates the story again from all of it, also if its files state nothing new. When the database
  itself fails, nothing of the import is saved.
- Each update has a `recorded_at` after that of the one before, so any two readings can be told apart. The rules compare it, and never
  read it as a time.
- `event_id` is unique. Adding an existing one is a mistake, not a second consequence.
- A new `ruleset_version` never rewrites old events. The version in use is recorded, and
  changing the rules of an existing world is an explicit migration.
- Until that migration, an update of the world keeps only the new evidence. Its events and
  states wait, because the application has the numbers of one ruleset only. Ruleset 2 brought the
  encounters and changed no number of ruleset 1, whose numbers are therefore still the ones here.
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
| 10 | Dossiers of days 0 and 10, both people in service | One `days_together` of 10 days |
| 11 | Case 10, then a late Dossier of day 4, both in service | `days_together` 0 to 10 is withdrawn, 0 to 4 and 4 to 10 are added, and the days are still 10 |
| 12 | Wounded is first stated on day 10, then a late Dossier states it on day 6 | The event of day 10 is withdrawn, and one is added on day 6 |
| 13 | A companion created on day 10 is found in a late Dossier of day 4 | `character_created` revision 2 on day 4, same draws |
| 14 | A mission on the activation date | No event |
| 15 | A mission disappears from PilotLog | Nothing is withdrawn |
| 16 | A mission has no start time, and another has the same date and aircraft | Both are kept as evidence. Only the one with a start time has an event. |
| 17 | Two careers with the same name, squadron, dates and missions | No `event_id` in common |
| 18 | The projections are deleted and rebuilt | Equal states, and no new event |
| 19 | The same evidence in any order, with the same draws and first observed dates for each key, and changed records read in the same order | The same latest revisions and equal states |
| 20 | The database fails while saving a projection | No evidence, event or projection of that import is saved |
| 21 | Case 5, and one confirmation in PilotLog on day 5 | The confirmed claim is decided on day 5, and the other stays rejected |
| 22 | The pilot is on leave at activation | A first known value of leave, and two recovery steps a day from activation |
| 23 | A mission with two claims | One `mission_flown` with certain contact, two `claim_submitted`. Stress rises by 6. |
| 24 | Dossiers of days 0, 5 and 10, all in service, with no mission count on day 5 | Two `days_together` of 5 days, one `shared_missions` from 0 to 10 |
| 25 | A mission gets revision 2 | The payload of its `claim_submitted` does not change, and it gets no revision |
| 26 | B is in service in the latest Dossier up to activation, and killed on day 3 | A first known value, then `status_changed` on day 3 |
| 27 | Dossiers of days 0 and 10 state that A is in service, then wounded | No `days_together` |
| 28 | One reading of PilotLog holds two different records with the same complete key | Both are kept as evidence, with no event |
| 29 | A mission of 10:00 disappears, and one of 10:05 is in its place | Both missions are kept |
| 30 | Activation on day 0, Dossiers of days 5 and 10, two ground crew | `days_together` of 5 and 5 days |
| 31 | The rules fail while a Dossier is imported | The records of the game are saved, no event or state changes, and the next import brings the story up to date |
| 32 | The mission that killed the pilot, then a Dossier that states everybody in service | Familiarity with the pilot stays as on the day of his death |
| 33 | Dossiers state the pilot killed, and later in service | Familiarity stops at the first and goes on from the second |

Some things depend on when a file was read: the first observed date, which reading of
a changed record is the latest, when a date was considered for an encounter, which offers were open, and
which flight companion took the last place. They are the only exceptions to the rules that say
"whatever the import order".

In case 19 the number of revisions may differ, because it records how the evidence
arrived. Only the latest revision of each key must be equal, apart from its number.

## Open points

- The confirmation record in PilotLog was observed in one real career.
- No dated record of a rejection is known.
- The parser gives `Completed` also to a report whose wording it does not recognize. The
  import then leaves the result of the mission record empty, so that a report read in part
  never corrects a known result. Only the wording observed in real reports gives a result.
- The importer refuses a Dossier that details a companion without complete identity, so
  nothing in that file reaches the social RPG either.
- Migration of the claim identity in use today is a separate decision.
- If one of several equal claims or confirmations disappears from a file, or a later reading
  has them in another order, their numbers change. A decision or its date can then pass from
  one to another, or be counted twice. No file examined shows this.

## Estimated size

Measured on 2026-12-25 in the tables of schema 3.11, before the encounters, with an invented career of 500 missions in
about two years, a Dossier after each mission, 200 claims, and everyone in service. This is the
largest number of events, because each Dossier closes an interval for every pair of people. The
size includes evidence, events and projections, but not the Dossier tables. The time is that of
one more mission, on the machine of the tests.

| Companions in the Dossier | Events | Size | Time of one update |
|---:|---:|---:|---:|
| 0 | 2,400 | 2.7 MB | 0.3 s |
| 1, as in the one real career | 4,403 | 4.2 MB | 0.4 s |
| 5 | 17,415 | 13.8 MB | 1.5 s |
| 10 | 44,930 | 34.5 MB | 3.1 s |

- Most of it is `days_together`: 68% of the events with one companion and 87% with ten,
  because the pairs grow with the square of the people.
- On 2026-12-31, with the encounters, 500 missions and one companion gave 5,764 events and 7.6 MB, and each file took 0.7 to 0.9 s.
- Corrections are not in these numbers.
- With one companion the size is not a problem. If a career with many companions appears,
  joining consecutive intervals of the same pair is the first thing to consider. It would
  change the identity of `days_together`, so stored events would need a migration.
- An update holds the write lock of the database, and another connection waits 5 seconds for
  it. With the one companion of the real career the time is far below that. With ten, a slow
  computer could pass it: the other writing then fails, and the importer tries its own again.
- A file that states nothing new does not calculate the states again. It takes 0.1 to 0.2 s.
