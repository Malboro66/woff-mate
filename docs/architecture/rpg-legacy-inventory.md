# RPG Legacy Inventory

Status: Approved by the maintainer on 2026-12-24. Specification only

Owner: maintainer

Scope: a description of what `main` does at `cd7608b`. It lists every formula and stored
field that the [RPG domain contract](rpg-domain-contract.md) will replace or must not
reuse by mistake. It changes nothing and authorizes no fix.

## Formulas

All are in `woff/rpg_system.py`. They read at most the ten latest stored missions.

| Function | Formula | Random part, not stored | Called by |
|---|---|---|---|
| `calculate_fatigue` | For each mission of the last four calendar dates: 15, or 25 if wounded, and 5 more if damaged | Below 0.05: -10. From 0.05 to below 0.10: +15 | `CampaignEngine.process_mission_end` |
| `calculate_morale` | 75. For each of ten missions: +5 with claims; -10 if wounded, else -3 if damaged. Then -20 if the status is exactly `wounded`, `hospital`, `leave` or `invalided`, in any case | Below 0.15: a whole number from -10 to +10 | The same |
| `calculate_stress` | For each of five missions: 4 per enemy contact, and 20 if the result contains `force`, `crash` or `shot down` | Below 0.10: +15 | The same |
| `generate_personality` | Six values from uniform ranges, and one label from the extreme ones | Every value and the label | Nothing in the application |

The first three results are limited to 0 to 100. "Last" always counts back from the latest
stored mission, not from the campaign date.

### When they run

- After an import, for the latest mission of the file, when that mission is new, has
  changed, or has no diary entry.
- Not when a claim is decided, when the pilot's status changes, or when days pass.
- A changed mission makes new draws, so the values can change by chance.

### Inputs that the game files fill

Stored missions come from PilotLog. The XML and `mission.log` parsers can fill more fields,
but neither feeds missions today, because they do not prove which career they belong to.
From `mission.log`, only the airmen, the orders, the route and the weather of the player's flight are
kept, by flight.

| Input | From PilotLog | Consequence |
|---|---|---|
| Date and result | Yes | Used |
| `damageReceived` | When the report says so | Used |
| `woundsReceived` | Always false | The wound terms of fatigue and morale never apply |
| `claimsCount` | Always 0. Claims are stored as victories. | The +5 of morale never applies |
| `enemyContacts` | Always 0 | The contact term of stress never applies |

## Stored fields

| Table and fields | Written by | Read by | In the new model |
|---|---|---|---|
| `pilot_rpg_stats`: `fatigue`, `morale`, `stress`, `last_updated` | `process_mission_end`. The date is the computer's clock. | `woff-query` shows them, and so does `diagnostico.py`. The window does not. | Replaced by projections. Never converted. Both readers must change with it. |
| `wingmen_personalities`: six values and `personality_trait` | Nothing in the application | Nothing in the application | Kept unchanged, never read as Personality |
| `wingmen_memory`: type, date, text, `impact_morale`, `impact_stress` | Nothing in the application | Nothing in the application | Kept unchanged, never read as Memory |
| `squad_members`: `skill`, `morale` | The Dossier parser, only for a layout that was not observed in the real file. In the observed one, position 4 is shown by the game as kills. | `woff-query` and the watchdog's console show `skill`. Nothing uses `morale`. | Never read as simulated state or as evidence |
| `squad_members`: `rank`, `status`, `missions`, identity fields | The Dossier parser, latest values only | Diary effects, the squadron view, `woff-query` and `diagnostico.py`. The report shows `rank`, and the watchdog's console shows `rank` and `status`, from the file and not from the table. | Evidence, but a dated history is needed |
| `pilots`: `skill`, `reputation` | The Dossier parser | The Overview, `woff-query` and the watchdog's console show both. The report and `diagnostico.py` show only `skill`. | Shown as they are. Not Traits and not simulated state |
| `pilots`: `status`, `rank` | The Dossier parser. PilotSquads also writes `rank`, only when its last record is newer than the campaign date of the Dossier. Latest values only. | Diary effects, `calculate_morale`, the window and `woff-query`. `diagnostico.py` shows `status`. The report and the watchdog's console show both, from the file and not from the table. | Evidence, but a dated history is needed |
| `missions`, `victories` | The PilotLog and PilotClaims parsers | Many | Evidence, under the [identity keys](rpg-events.md#evidence-records) |
| `diary_entries` | `CampaignEngine`, and the diary editor | The diary view, the editor, `woff-query` and `diagnostico.py` | Narrative. Never evidence. |

`skill` and `reputation` have no verified meaning beyond their position in the Dossier.

## Text that depends on these facts

`woff/narrative_generator.py` makes no random choice. It writes from mission fields and from
changes of status, rank and roster. It never reads fatigue, morale, stress, personality or
memory.

## Differences from the contract

These were confirmed by running the code. None is fixed here.

| Current behavior | Example | Invariant |
|---|---|---|
| Draws are not stored | Correcting the latest mission can change morale by chance | RPG-RANDOM-001, RPG-REPLAY-001 |
| Values have no cause, and their date is the computer's clock | `last_updated` | RPG-TRACE-001, RPG-TIME-001 |
| Nothing recovers while the pilot rests | A week without missions leaves fatigue as it was | RPG-TIME-002 |
| Leave lowers morale by 20 | Status `Leave` | Decision of the maintainer: it no longer does |
| `In Hospital` does not lower morale | Only the exact word `hospital` does | [Wounded group](rpg-character-social-state.md#common-rules) |
| `force` is found inside other words | "reinforced" adds 20 of stress when the function receives it. PilotLog results come from a fixed list without such words. | RPG-FACT-001 |
| A companion missing from a confirmed complete roster is described as lost in the air. The real Dossier is always read as partial, so this does not happen with it. | "I fear the worst" | RPG-FACT-001 |

Issue #276 corrected four other differences found by this inventory: companion deaths and
wounds that were never written, a wound written twice, an invented cause of death, and
missions called uneventful without evidence. The diary keeps the deaths already written in
`meta`, one key for each member. They are not events of the new model.

The real file with a killed or wounded companion is still missing, so it is not known which
of these status words the game writes.

## Tests that preserve this behavior

`woff/tests/test_rpg_system.py` covers one mission, wounds, damage, an old mission, invalid
dates, claims, the status `wounded`, the window of ten missions, contacts, a forced landing
and each random part. `woff/tests/test_issue76_life_events.py` covers negative contacts and
the limits. `woff/tests/test_pilot_death_evidence.py` covers the results crash and shot down.

`woff/tests/test_rpg_legacy_formulas.py` covers the rest:

- the window of five missions in stress, and the edge of four dates in fatigue;
- the statuses `hospital`, `leave` and `invalided`, and `In Hospital`, which has no effect;
- damage and a wound in the same mission;
- new draws when the latest mission changes, and no new values when only an earlier
  mission, a claim or a status changes, through the import of files.

If one of these tests fails, a current formula, or the moment when it runs, has changed.
