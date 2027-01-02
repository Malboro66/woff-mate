# Fatigue, Morale, Stress and Recovery

Status: Approved by the maintainer on 2026-12-24. Its rules are on `main`

Owner: maintainer

Scope: specification only. It defines four of the eight first-version states of the
[RPG domain contract](rpg-domain-contract.md) and follows its invariants. It
authorizes no production code, schema migration or change to current formulas.
All numbers are proposed game balance, not medical or historical claims.

The rules are in `woff/rpg_condition.py`, and those of grief in `woff/rpg_grief.py`, in memory only. They apply only to a career with
the social RPG, which the player begins in the career window, and the current formulas did not change.

## Current behavior

This summary describes `main` at `89159fc`. The [legacy inventory](rpg-legacy-inventory.md)
has the details.

| Value | Current formula in `woff/rpg_system.py` | Random part, not stored |
|---|---|---|
| Fatigue | 15 per mission from the last four calendar dates, 25 if wounded, 5 more if the aircraft was damaged | 5%: -10. Another 5%: +15 |
| Morale | 75, then over the last ten missions: +5 with claims, -10 if wounded, else -3 if damaged; -20 while the status is wounded, hospital, leave or invalided | 15%: -10 to +10 |
| Stress | Over the last five missions: 4 per enemy contact, 20 for a shot down, crash or forced landing result | 10%: +15 |

The results go to `pilot_rpg_stats` with the latest values only. The four dates and
the "last" missions are counted back from the latest stored mission, so none of the
values recovers while the pilot rests.

### Evidence that the game supplies

Stored missions come from PilotLog. It does not supply every input that the
current formulas read.

| Input | Available from the game | Use |
|---|---|---|
| Mission date, time, type and result | Yes | Direct |
| Claims and their decision | Yes, from PilotClaims | Direct, through the claim record and not `claimsCount` |
| Campaign date | Yes, from the Dossier and missions | Direct |
| Pilot status | Only when the Dossier states it | Direct, may be unknown |
| Companion death | Only for companions detailed in the Dossier | Direct, never deduced from absence |
| Aircraft damage | Sometimes, as a sentence in the mission report | Direct when present |
| Date of a confirmed claim | Sometimes, as a confirmation record in PilotLog | Direct when present |
| Enemy contact | No field, always stored as 0 | Deduced |
| Machines of the formation that did not return | Sometimes, as counts in the report | Deduced |
| Danger of the task | Mission type | Deduced |
| Minor injuries | No | Simulated, never presented as a game record |

`Completed` is also the result of a report that matches no known wording. It is
never treated as proof that a mission was uneventful. `Never Got Going` was observed after
this contract was approved. The result adds no effect to that of a mission flown; damage and claims still count. The rules below need the wording of
the report itself.

These report sentences were observed in one real career. Other wording stays
unknown until it is observed.

## Common rules

- The three values are integers from 0 to 100. Each change is applied, then limited
  to that range.
- Class: Persistent Simulation State. Origin: Rule, Deduction for the
  deductions below, or Random draw for the minor injury and the aftermath. They are never
  shown as WoFF data. The displayed band is Derived State.
- The values are a projection of the event ledger and can be rebuilt from it.
- They belong to one Character in one Campaign World. The career pilot has all the
  causes below. A companion with complete identity receives only events whose
  evidence names that companion.
- The values do not affect each other in the first version, except for the stress
  threshold in the aftermath. This keeps each change easy to explain.
- Every change records its event, rule and `ruleset_version`.

| Value | Meaning | Initial and resting value | High values mean |
|---|---|---:|---|
| Fatigue | Physical tiredness from recent flying | 0 | More tired |
| Morale | Willingness and confidence to continue | 75 | Better spirits |
| Stress | Tension left by danger and loss | 0 | More tense |

At activation, an existing Career starts from these initial values. Values stored by
the current formulas are not converted, because they have no recorded cause.

| Value | Displayed bands |
|---|---|
| Fatigue | 0-24 Rested, 25-49 Tired, 50-74 Worn, 75-100 Exhausted |
| Morale | 0-24 Broken, 25-49 Low, 50-84 Steady, 85-100 High |
| Stress | 0-24 Calm, 25-49 Uneasy, 50-74 Strained, 75-100 Overwrought |

## Causes

| Event | Evidence | Fatigue | Morale | Stress |
|---|---|---:|---:|---:|
| Mission flown | A stored mission | +12 | 0 | By task, see below |
| Shot down | Result `Shot Down` | +5 | -10 | +25 |
| Crash landing | That result | +5 | -5 | +15 |
| Forced landing | The report says the pilot was forced to land | +3 | -2 | +8 |
| Aircraft damaged | The report says so, and the aircraft was not shot down or crashed | 0 | -3 | +5 |
| Claim submitted | A claim record of the pilot | 0 | +5 | 0 |
| Claim confirmed | The record is explicitly confirmed | 0 | +3 | 0 |
| Claim rejected | The record is explicitly unconfirmed or rejected | 0 | -5 | 0 |
| Encounter | The [answer of the player](rpg-encounters.md#the-twenty-encounters) | -10 to +10 | -10 to +10 | -10 to +10 |
| Goal within reach met; missed or given up | The end of a [personal goal](rpg-personal-goals.md#what-it-does) | 0 | +5; -3 | 0 |
| Demanding goal met; missed or given up | The same | 0 | +10; -8 | 0 |
| Companion killed | The Dossier states the death of an identified companion | 0 | -8 | +10 |
| Missing man alive | The Dossier states that a [missing companion](rpg-grief.md#what-the-game-states-about-a-companion) who was close to the pilot is alive | 0 | +5 | 0 |
| Pilot wounded | The Dossier status changes to wounded | 0 | -20 | +20 |

Effects of the result, damage and claims are added to those of the mission.
A claim without a decision produces only the submission event. A companion missing
from a partial roster produces no event. Dossier status events follow the transition
rule in [Personality, Values, Memory, Relationship and Pilot Traits](rpg-character-social-state.md#common-rules).

## Deductions

The game does not record everything that matters to these states, so the maintainer
decided on 2026-12-23 that missing aspects are deduced from what it does supply.
Every deduction follows RPG-INFER-001 in the domain contract.

| Deduction | Evidence, in order of strength | Fatigue | Morale | Stress |
|---|---|---:|---:|---:|
| Quiet task | Type is Test Flight or Free Flight | 0 | 0 | 0 |
| Usual task | Any other recognized type | 0 | 0 | +2 |
| Unknown task | The type is absent or not recognized | 0 | 0 | 0, and the trace records that the type is unknown |
| Dangerous task | Type is Balloon Busting, Ground Attack / Strafing or Close Air Support (CAS) | 0 | 0 | +5 |
| Enemy contact | Certain: a claim linked to the mission. Probable: the report says the formation shot down enemy aircraft. | 0 | 0 | +4, once per mission |
| Machines that did not return | Probable: the report gives both how many took off and how many landed safely, and the second is lower | 0 | -2 each, at most -6 | +3 each, at most +9 |

- Recognized types are the canonical values of `MISSION_TYPE_MAP` in `woff/maps.py`,
  plus Test Flight and Free Flight, which the PilotLog writes as they are. A readable
  type outside this list, such as "Line Patrol", is unknown until it is added.
- Being shot down already includes enemy contact, so the +4 is not added to it.
- The pilot's own machine is not counted among those that did not return when the
  pilot did not land at the home field. When the report does not say where the pilot
  landed, one machine less is counted too, because the missing one may be the pilot's.
- "Did not return" is not a death. It names no companion and changes no record. The
  machine may have landed elsewhere.
- If a count is absent or the report was cut, nothing is deduced.
- No enemy contact is deduced from silence. The state is unknown, not zero.

### Simulated minor injury

After a hard landing, the game does not say whether the pilot was hurt. A survived
mission of these kinds has one stored draw from 0 to 99.

| Landing | Draws that mean a minor injury | Effect |
|---|---|---|
| Shot down | 0-39 | Fatigue +10, morale -3 |
| Crash landing | 0-29 | Fatigue +10, morale -3 |
| Forced landing | 0-9 | Fatigue +10, morale -3 |

This is simulated history, such as bruises or a sprain. It never changes the pilot's
status and is never described as a wound recorded by the game. If the Dossier later
states a wound for the same campaign date, that evidence replaces the simulated injury. A
pilot who was already wounded before that date is the exception: the repeated status is no
new evidence, and the simulated injury stays.

### Mission aftermath

Chance remains, as decided. Each mission that the pilot survives has one draw from 0
to 99. The number is stored with the mission event and never drawn again.

| Draw | Aftermath | Effect |
|---|---|---|
| 0-4 | A good night's rest | Fatigue -10 |
| 5-9 | A sleepless night | Fatigue +15 |
| 10-17 | Good news or good company | Morale +8 |
| 18-24 | Bad news | Morale -8 |
| 25-34 | The danger comes back to mind | Stress +10, only if stress is already 25 or more |
| 35-99 | Nothing notable | None |

The draw is applied after the other effects of the same mission. If a correction
changes that mission, the stored number is kept and its effect is evaluated again.

## Recovery

Recovery is a rule, not a fourth number. The number of daily steps is the
difference between two known dates: one step from day 1 to day 2, two from day 1 to
day 3. The days are processed together, and the result must be the same as
advancing one day at a time.

For one day, with every fraction rounded up:

- Fatigue falls by 30% of its value.
- Stress falls by 20% of its value.
- Morale moves toward 75 by 10% of the distance, from above or below. During a
  [grief](rpg-grief.md#what-it-changes-in-the-pilot) it moves toward 75 less what remains of the largest one.
  The [spirits of the squadron](rpg-squadron-morale.md#what-it-does-to-the-pilot) can also lower or raise that 75.
  For ten days a demanding [goal](rpg-personal-goals.md#what-it-does) that was met makes it 85, less the weight of a low squadron, unless he mourns.

| Pilot status | Effect on recovery |
|---|---|
| Active | One recovery step per day |
| Leave | Two recovery steps per day. Leave itself does not lower morale. During a grief, or with a low squadron, neither does its second step. |
| Wounded | Fatigue and stress recover. Morale does not. |
| Unknown | One step per day, and the trace records that the status is unknown |
| Dead, prisoner, retired or another end of career | No further changes |

- **Death in a mission:** when the result states the pilot's death, nothing changes from
  then on, whatever a Dossier states. The effects of the mission itself still count, without
  injury or aftermath. If the result is corrected, the state is rebuilt without the death.
- **Death in a Dossier:** missions of that date have no injury or aftermath, because
  nothing tells whether the pilot survived them.
- **Other words:** `Survived War` counts as retired. Any other status, such as `Missing`,
  recovers like an unknown one, and the trace keeps its words.

The status in effect at the start of an interval applies to all its days. An unknown
date changes nothing. A mission without a valid date produces no state event until
its date is known.

## Order, late evidence and corrections

1. Events follow campaign date, then time. Without a time, they come after the timed
   events of that date.
2. On one date, the order is mission, its claims, its aftermath, then Dossier events.
   The [order of events](rpg-events.md#order-of-events) breaks any remaining tie. Within a mission, the order
   is task, result, damage, claims, deductions, injury, then aftermath.
3. Recovery for elapsed days runs before the events of the new date. Events on the
   same date have no recovery between them.
4. Late evidence is placed at its campaign date, and the projection is rebuilt from
   that point with the stored draws.
5. A correction reverses the old effect and applies the new one, as required by
   RPG-CORRECT-001. The result equals a history that had the right fact from the start.
6. A claim decision takes effect on the date of its confirmation record. Without that
   record, it takes effect on the campaign date when it was first observed.
7. Direct evidence that arrives later replaces a deduction through a correction.

## Evaluation cases

Each triple is fatigue, morale, stress. Unless stated, the pilot starts at 0, 75, 0,
is Active, flies a usual task, and has draw 99 in both
draws. These values were calculated from the rules above.

| # | Given and event | Expected state |
|---:|---|---|
| 1 | One mission | 12, 75, 2 |
| 2 | Case 1, then 1 day | 8, 75, 1 |
| 3 | Case 1, then 3 days | 3, 75, 0 |
| 4 | One mission on each of 7 consecutive days | 36, 75, 6 |
| 5 | Case 4, then 3 days Active | 11, 75, 2 |
| 6 | Case 4, then 3 days on Leave | 2, 75, 0 |
| 7 | One mission, shot down | 17, 65, 27 |
| 8 | Case 7, then 7 days | 0, 72, 4 |
| 9 | Case 7 with draw 25 | 17, 65, 37 |
| 10 | Case 1 with draw 25 | 12, 75, 2 |
| 11 | Case 7 corrected to crash landing | 17, 70, 17 |
| 12 | One mission with one claim | 12, 80, 6 |
| 13 | Case 12, claim confirmed on the same date | 12, 83, 6 |
| 14 | Case 12, claim rejected on the same date | 12, 75, 6 |
| 15 | Status changes to wounded | 0, 55, 20 |
| 16 | Case 15, then 7 days Wounded | 0, 55, 3 |
| 17 | Case 16, then 7 days Active | 0, 67, 0 |
| 18 | An identified companion is killed | 0, 67, 10 |
| 19 | Missions on days 1 and 3 | 17, 75, 2 |
| 20 | Case 19, then late evidence of a mission on day 2, shot down | 29, 66, 24 |
| 21 | State 95, 3, 90, then a mission, shot down | 100, 0, 100 |
| 22 | A test flight | 12, 75, 0 |
| 23 | A test flight, forced landing, aircraft lightly damaged | 15, 70, 13 |
| 24 | Case 23 with injury draw 5 | 25, 67, 13 |
| 25 | Balloon busting, shot down | 17, 65, 30 |
| 26 | One mission, two claims | 12, 85, 6 |
| 27 | One mission; three took off, only the pilot landed safely, at the home field; formation shot down enemies | 12, 71, 12 |
| 28 | One mission; three took off, landing count absent | 12, 75, 2 |
| 29 | Case 7 with injury draw 39 | 27, 62, 27 |
| 30 | One mission of unknown type | 12, 75, 0 |

These properties must also hold:

- Advancing 3 days and then 4 equals advancing 7, for every state and status.
- Importing the same mission twice changes nothing after the first time.
- Rebuilding the projection gives the same values, whatever the import order, with the
  exceptions in [RPG Event Types and Identity Keys](rpg-events.md#evidence-records).
- An unknown date or an absent companion changes nothing.
- A missing claim decision adds nothing beyond the effects of the submission.
- A deduction never changes status, identity, claims, victories or any source record.
- Replacing a deduction with direct evidence equals having that evidence from the start.
- Leaving the application open changes nothing.
- Missions before activation change nothing, and neither do their claims, even when
  decided later.

## Balance check

A simulation ran 150 careers of 120 campaign days for each pace, and excluded the
first 20 days. These rates per mission are test assumptions, not measurements of the
game:

- first three rows: 5% shot down, 5% crash, 5% forced landing, 20% one undecided
  claim, 20% with one or two machines that did not return;
- last row: 20%, 10%, 10%, 30% and 40%;
- all rows: 10% quiet and 15% dangerous tasks, 10% damage without a hard landing, and
  20% with a report of enemies shot down by the formation.

| Pace | Fatigue, median (10th to 90th percentile) | Morale | Stress |
|---|---|---|---|
| One mission every 3 days | 11 (7 to 21) | 75 (67 to 80) | 8 (3 to 20) |
| One mission a day | 41 (36 to 54) | 71 (57 to 82) | 38 (23 to 56) |
| Two missions a day | 85 (76 to 98) | 66 (46 to 82) | 77 (58 to 98) |
| One a day, heavy losses | 48 (40 to 61) | 53 (35 to 70) | 67 (46 to 89) |

The values separate a quiet sector from an intense one and do not stay at their
limits at ordinary paces.

## Open points

- The parser reads formation counts only in the wording of one real report.
  More real reports are needed to list the wording of all sentences.
- Several numeric Dossier fields have no verified meaning and are not used.
- Mission duration may later replace the fixed fatigue value.
- Personality may later change these effects, once it is defined.
- The bands and numbers need a playtest before the ruleset becomes final.
