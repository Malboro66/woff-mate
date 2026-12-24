# RPG First Version Plan

Status: Draft, awaiting maintainer approval

Owner: maintainer

Scope: the order of work for the first version of the
[RPG domain contract](rpg-domain-contract.md). It authorizes no code, schema migration or
issue, and it does not approve Product Gate C. Each step below needs the maintainer's
authorization before it starts.

## Result for the player

After the last step, a player who turns the social RPG on for a career has:

- a pilot whose fatigue, morale and stress change with the missions and recover with rest;
- a mechanic, an adjutant and the companions that the Dossier details, each with a stable
  Personality, Memories and an opinion of the pilot;
- Traits that the pilot earns and that change how companions see him;
- a small number of encounters with choices.

Everything stays on the player's computer. A career without the social RPG works as today.

## Starting point

This describes `main` at `d7da552`.

| Needed | Today |
|---|---|
| Dated history of Dossiers | Only the latest values are stored |
| Dates of confirmed claims and formation counts | PilotLog has them, and the parser does not read them |
| Stable identity of missions and claims | Current identities can change, as [Current identities](rpg-events.md#current-identities) explains |
| Event ledger, worlds and projections | Do not exist |
| Definition of encounters | Does not exist. The contract lists them as undefined. |

## Steps

Each step is one pull request, small enough to review alone. The numbers give the
recommended order. The last column names the steps that must come first.

### Stage 1: evidence

| Step | Content | Visible change | After |
|---:|---|---|---|
| 1 | Store a dated record of each Dossier: the values of the [Dossier record](rpg-events.md#evidence-records). New table, schema 3.7. | None | None |
| 2 | Tests for the current formulas that the [legacy inventory](rpg-legacy-inventory.md#tests-that-preserve-this-behavior) lists as missing | None | None |
| 3 | Read from PilotLog the date of claim confirmations, the formation counts and the report of enemies shot down | None | None |

**Why step 1 comes first:** WoFF overwrites the Dossier. PilotLog and PilotClaims can be
read again later, but a Dossier state that was not stored is lost. The sooner it is stored,
the better the baseline of a career at activation. It creates no simulated state.

### Stage 2: rules

These steps have no database and no screen. They receive events in memory and return states.

| Step | Content | Visible change | After |
|---:|---|---|---|
| 4 | Event types, keys, revisions, order and matching of confirmations | None | None |
| 5 | Fatigue, morale, stress, deductions and recovery | None | 4 |
| 6 | Companions, ground crew, Personality and Familiarity | None | 4 |
| 7 | Values, Regard and Memory | None | 6 |
| 8 | Pilot Traits and their influence | None | 7 |

### Stage 3: persistence

| Step | Content | Visible change | After |
|---:|---|---|---|
| 9 | Tables for worlds, mission, claim and confirmation records, events, draws and projections, schema 3.8. Projections can be deleted and rebuilt. | None | 1, 8 |
| 10 | Activation of one career, and update of its world in the same transaction as each import. Off for every career until activated. | None, because no screen offers activation yet | 3, 5, 9 |

### Stage 4: first use

| Step | Content | Visible change | After |
|---:|---|---|---|
| 11 | Activation by the player, and the states, companions and Traits on screen, in words and with their causes | Yes | 10 |
| 12 | `woff-query` and `diagnostico.py` show the new states for a career with the social RPG. A career without it keeps the current values. | Yes | 2, 10 |

A playtest follows step 11. It is the first stopping point: the version is already useful,
and the numbers can be adjusted before more is built on them.

### Stage 5: encounters

| Step | Content | Visible change | After |
|---:|---|---|---|
| 13 | Definition of encounters: when they happen, who takes part, choices, effects and evaluation cases. Document only, with its own approval. | None | None |
| 14 | Rules and storage of encounters, including the player's choice and the Traits Good Comrade and Aloof | None | 10, 13 |
| 15 | 6 to 8 encounters with their text, on screen | Yes | 11, 14 |

A second playtest follows step 15. The Full Application Review, the demonstration and the
SEC-GATE record that [Product Gate C](../engineering/product-milestones.md) requires come
after it.

## Cases that each step proves

The cases are those of the [evaluation catalogue](rpg-evaluation-catalog.md). A step is not
complete while one of its cases fails. A case that a rules step proves in memory runs again
through the complete import when step 10 lists it.

| Step | Cases |
|---:|---|
| 4 | `EVT` 2, 3, 5 to 17, 21, 24 to 30 |
| 5 | `PSY` 1 to 30, `EVT` 22 and 23, `CON` 9 and 15 |
| 6 | `SOC` 1 to 4, 7 to 12, 30, 31, 35, 37, 40, 42, 62, 65 |
| 7 | `SOC` 5, 6, 13 to 29, 32 to 34, 36, 38, 39, 41, 43 to 46, 63, `CON` 7 and 8 |
| 8 | `SOC` 47 to 61 |
| 9 | `EVT` 18 and 20, `SOC` 64, `CON` 4, 11 and 13 |
| 10 | `EVT` 1, 4 and 19, `CON` 1 to 3, 5, 6, 9, 10, 12, 14 and 15 |

Steps 1 to 3 and 11 to 15 have no case in the catalogue. Each one states its own tests in
its pull request, and step 13 adds the cases for encounters.

## Rules for every step

- The full test suite passes, and the independent review approves the final commit.
- New files and new imports between modules enter the
  [project graph](project-graph.yaml). Rules belong to `domain`, tables to `persistence`.
- Rules never read the computer's clock and never draw a number by themselves. They receive
  both from outside, so that tests are exact.
- Steps 1 and 9 follow the Q2 rules of the [quality gates](../engineering/quality-gates.md):
  backup, rollback, integrity, foreign keys and reopening.
- Until step 12, nothing changes in the values, the diary or the reports that exist today.

## Risks

| Risk | What reduces it |
|---|---|
| After a schema change, an older version of the application no longer opens the database | Only two schema changes in the plan, each with a backup |
| The ledger grows too much in a long career | Step 9 measures it with an invented career of 500 missions before it is accepted |
| Rebuilding makes each import slow | Step 10 measures the import with the same career |
| The real Dossier details one companion | The ground crew, and a complete experience that never depends on a second companion |
| The wording of a report was never observed | It stays unknown and produces nothing. New wording needs a real example. |
| The numbers do not feel right | Two playtests. The numbers stay adjustable. |
| The work stops midway | Each stage leaves the application working, and stages 1 to 3 change nothing visible |

## Decisions for the maintainer

1. **Where the RPG appears.** Two designs exist: inside the current screens, or in one screen
   of its own. The choice is open and affects only steps 11 and 15.
2. **Authorization of code.** It can cover one step, one stage or the whole plan. The
   recommendation is to begin with step 1 alone.
3. **Who writes the text of the encounters**, and who checks it for the period. Needed for
   step 15.
4. **Titles and names of the ground crew** for each service, with historical sources. Needed
   for step 6.

## Not in the first version

Squadron morale, grief, confidence, competence, interests, goals, reputation beyond Traits,
fictional pilots, wounds or deaths of ground crew, and any generated text.
