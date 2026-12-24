# Fatigue, Morale, Stress and Recovery

Status: Draft, awaiting maintainer approval

Owner: maintainer

Scope: specification only. It defines four of the eight first-version states of the
[RPG domain contract](rpg-domain-contract.md) and follows its invariants. It
authorizes no production code, schema migration or change to current formulas.
All numbers are proposed game balance, not medical or historical claims.

## Current behavior

This inventory describes `main` at `bb5899d`.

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

| Input | Available today | Consequence |
|---|---|---|
| Mission date, time and result | Yes | Usable |
| Claims and their decision | Yes, from PilotClaims | Usable through the claim record, not `claimsCount` |
| Campaign date | Yes, from the Dossier and missions | Usable for recovery |
| Pilot status | Only when the Dossier states it | May be unknown |
| Companion death | Only for companions detailed in the Dossier | Never inferred from absence |
| Enemy contacts | No, always stored as 0 | That part of the stress formula has no effect |
| Wounds and damage per mission | No, always stored as false | Those parts of fatigue and morale have no effect |

`Completed` is also the result of a report that matches no known wording. It is
never treated as proof that a mission was uneventful.

## Common rules

- The three values are integers from 0 to 100. Each change is applied, then limited
  to that range.
- Class: Persistent Simulation State. Origin: Rule, or Random draw for the
  aftermath below. They are never shown as WoFF data. The displayed band is Derived
  State.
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
| Mission flown | A stored mission | +12 | 0 | +2 |
| Shot down | Result `Shot Down`, in addition to the mission | +5 | -10 | +25 |
| Crash landing or forced landing | That result, in addition to the mission | +5 | -5 | +15 |
| Claim submitted | A claim record of the pilot | 0 | +5 | +4 |
| Claim confirmed | The record is explicitly confirmed | 0 | +3 | 0 |
| Claim rejected | The record is explicitly unconfirmed or rejected | 0 | -5 | 0 |
| Companion killed | The Dossier states the death of an identified companion | 0 | -8 | +10 |
| Pilot wounded | The Dossier status changes to wounded | 0 | -20 | +20 |

A claim without a decision produces only the submission event. A companion missing
from a partial roster produces no event.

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

Recovery is a rule, not a fourth number. It runs once for each campaign day between
two known dates. The days are processed together, and the result must be the same as
advancing one day at a time.

For one day, with every fraction rounded up:

- Fatigue falls by 30% of its value.
- Stress falls by 15% of its value.
- Morale moves toward 75 by 10% of the distance, from above or below.

| Pilot status | Effect on recovery |
|---|---|
| Active | One recovery step per day |
| Leave | Two recovery steps per day. Leave itself does not lower morale. |
| Wounded | Fatigue and stress recover. Morale does not. |
| Unknown | One step per day, and the trace records that the status is unknown |
| Dead, prisoner, retired or another end of career | No further changes |

The status in effect at the start of an interval applies to all its days. An unknown
date changes nothing. A mission without a valid date produces no state event until
its date is known.

## Order, late evidence and corrections

1. Events follow campaign date, then time. Without a time, they come after the timed
   events of that date.
2. On one date, the order is mission, its claims, its aftermath, then Dossier events.
   The stable sequence number breaks any remaining tie.
3. Recovery for elapsed days runs before the events of the new date. Events on the
   same date have no recovery between them.
4. Late evidence is placed at its campaign date, and the projection is rebuilt from
   that point with the stored draws.
5. A correction reverses the old effect and applies the new one, as required by
   RPG-CORRECT-001. The result equals a history that had the right fact from the start.
6. A claim decision takes effect on the campaign date when it was first observed,
   because the game does not supply the decision date.

## Evaluation cases

Each triple is fatigue, morale, stress. Unless stated, the pilot starts at 0, 75, 0,
is Active, and has draw 99. These values were calculated from the rules above.

| # | Given and event | Expected state |
|---:|---|---|
| 1 | One mission | 12, 75, 2 |
| 2 | Case 1, then 1 day | 8, 75, 1 |
| 3 | Case 1, then 3 days | 3, 75, 0 |
| 4 | One mission on each of 7 consecutive days | 36, 75, 7 |
| 5 | Case 4, then 3 days Active | 11, 75, 3 |
| 6 | Case 4, then 3 days on Leave | 2, 75, 0 |
| 7 | One mission, shot down | 17, 65, 27 |
| 8 | Case 7, then 7 days | 0, 72, 6 |
| 9 | Case 7 with draw 25 | 17, 65, 37 |
| 10 | Case 1 with draw 25 | 12, 75, 2 |
| 11 | Case 7 corrected to crash landing | 17, 70, 17 |
| 12 | One mission with one claim | 12, 80, 6 |
| 13 | Case 12, claim confirmed on the same date | 12, 83, 6 |
| 14 | Case 12, claim rejected on the same date | 12, 75, 6 |
| 15 | Status changes to wounded | 0, 55, 20 |
| 16 | Case 15, then 7 days Wounded | 0, 55, 4 |
| 17 | Case 16, then 7 days Active | 0, 67, 0 |
| 18 | An identified companion is killed | 0, 67, 10 |
| 19 | Missions on days 1 and 3 | 17, 75, 2 |
| 20 | Case 19, then late evidence of a mission on day 2, shot down | 29, 66, 25 |
| 21 | State 95, 3, 90, then a mission, shot down | 100, 0, 100 |

These properties must also hold:

- Advancing 3 days and then 4 equals advancing 7, for every state and status.
- Importing the same mission twice changes nothing after the first time.
- Rebuilding the projection gives the same values, whatever the import order.
- An unknown date, an undecided claim or an absent companion changes nothing.
- Leaving the application open changes nothing.
- Missions before activation change nothing.

## Balance check

A simulation of 150 careers for each pace, of 120 campaign days each, excluded the
first 20 days. The first three rows assume, per mission, a 5% chance of being shot
down, 5% of a crash and 20% of an undecided claim. The last row uses 20%, 10% and 30%. These rates
are test assumptions, not measurements of the game.

| Pace | Fatigue, median (10th to 90th percentile) | Morale | Stress |
|---|---|---|---|
| One mission every 3 days | 11 (7 to 18) | 75 (69 to 81) | 5 (1 to 19) |
| One mission a day | 40 (35 to 49) | 76 (66 to 87) | 32 (17 to 53) |
| Two missions a day | 82 (74 to 94) | 80 (64 to 94) | 70 (51 to 93) |
| One a day, heavy losses | 44 (37 to 53) | 68 (52 to 82) | 65 (41 to 91) |

The values separate a quiet sector from an intense one and do not stay at their
limits at ordinary paces.

## Open points

- Wounds, damage and enemy contacts need new source evidence before they can be
  causes. They are not inferred from report text.
- Mission duration may later replace the fixed fatigue value.
- Personality may later change these effects, once it is defined.
- The bands and numbers need a playtest before the ruleset becomes final.
