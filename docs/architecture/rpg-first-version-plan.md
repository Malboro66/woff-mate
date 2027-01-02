# RPG First Version Plan

Status: Steps 1 to 15 are on `main`, each authorized by the maintainer. Product Gate C was [approved on 2027-01-01](../engineering/product-gate-c-decision.md)

Owner: maintainer

Scope: the order of work for the first version of the
[RPG domain contract](rpg-domain-contract.md). This plan by itself authorizes no code,
schema migration or issue, and it did not approve Product Gate C. Each step below needs the
maintainer's authorization before it starts. The ones already given are listed in
[Decisions for the maintainer](#decisions-for-the-maintainer).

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
| Order of ranks in each service | Does not exist. The parser knows which ranks are valid, not which is higher. |
| Definition of encounters | Does not exist. The contract lists them as undefined. Step 13 drafts it. |

## Steps

Each step is one pull request, small enough to review alone. The numbers give the
recommended order. The last column names the steps that must come first.

### Stage 1: evidence

| Step | Content | Visible change | After |
|---:|---|---|---|
| 1 | Store a dated record of each Dossier: the values of the [Dossier record](rpg-events.md#evidence-records). New table, schema 3.7. Reading again a Dossier that did not change also creates its missing record. | None | None |
| 2 | The tests of the current formulas that were missing, now named in the [legacy inventory](rpg-legacy-inventory.md#tests-that-preserve-this-behavior) | None | None |
| 3 | Read from PilotLog the date of claim confirmations, the formation counts and the report of enemies shot down. They come from the whole report, not from the shortened text that is stored. | None | None |

**Why step 1 comes first:** WoFF overwrites the Dossier. PilotLog and PilotClaims can be
read again later, but a Dossier state that was not stored is lost. The sooner it is stored,
the better the baseline of a career at activation. It creates no simulated state.

### Stage 2: rules

These steps have no database and no screen. They receive events in memory and return states.

| Step | Content | Visible change | After |
|---:|---|---|---|
| 4 | Event types, keys, revisions, order and matching of confirmations. The order of ranks for each service: a rank outside the list is never a promotion. An estimate of the ledger size of a long career, with events in memory. | None | None |
| 5 | Fatigue, morale, stress, deductions and recovery | None | 4 |
| 6 | Companions, ground crew, Personality and Familiarity | None | 4 |
| 7 | Values, Regard and Memory | None | 6 |
| 8 | Pilot Traits and their influence | None | 5, 7 |

### Stage 3: persistence

| Step | Content | Visible change | After |
|---:|---|---|---|
| 9 | Tables for worlds, mission, claim and confirmation records, events, draws and projections, in the next free schema version. Projections can be deleted and rebuilt. An explicit migration moves one world to a new ruleset. | None | 1, 8 |
| 10 | Activation of one career, and update of its world in the same transaction as each import. Off for every career until activated: a new world begins only at activation, also for a new career in the same slot. | None, because no screen offers activation yet | 2, 3, 5, 9 |

### Stage 4: first use

| Step | Content | Visible change | After |
|---:|---|---|---|
| 11 | Activation by the player, always with a new world. It gives the names in the squadron files, which the ground crew must not repeat. The move of an active career to a newer ruleset, offered to the player and preceded by a backup. And the states, companions and Traits on screen, in words and with their causes | Yes | 10 |
| 12 | `woff-query` and `diagnostico.py` show the new states for a career with the social RPG. A career without it keeps the current values. | Yes | 2, 10 |

A playtest follows step 11. It is the first stopping point: the version is already useful,
and the numbers can be adjusted before more is built on them. New numbers are a new
ruleset. They reach a career that is already active only when the player accepts the
move that step 11 offers.

### Stage 5: encounters

| Step | Content | Visible change | After |
|---:|---|---|---|
| 13 | Definition of encounters: when they happen, who takes part, choices, effects, repetition and evaluation cases. Good Comrade and Aloof need 10 choices, so encounters must be able to repeat. Document only, with its own approval. The draft is [RPG Encounters](rpg-encounters.md). | None | None |
| 14 | Rules and storage of encounters, including the player's choice, the men who fly with the pilot and the Traits Good Comrade and Aloof. A new ruleset and a schema change. It begins by counting, in a real database, how often a name returns in the formation. | None | 10, 13 |
| 15 | The 20 encounters with their text, on screen | Yes | 11, 14 |

On 2026-12-25 the maintainer accepted step 13 before step 12, the men who fly with the pilot as
companions, about 20 encounters, and a condition that changes them. Step 12 comes later, because it
changes nothing in the window.

A second playtest follows step 15. The Full Application Review, the demonstration and the
SEC-GATE record that [Product Gate C](../engineering/product-milestones.md) requires come
after it.

## Cases that each step proves

The cases are those of the [evaluation catalogue](rpg-evaluation-catalog.md). A step is not
complete while one of its cases fails. A case that a rules step proves in memory runs again
through the complete import when step 10 lists it.

The two lists of properties that the catalogue also requires are proved the same way: those of
[the four pilot states](rpg-psychological-state.md#evaluation-cases) in step 5, those of
[the social states](rpg-character-social-state.md#evaluation-cases) in steps 6 to 8. The ones
about importing, reopening and rebuilding run again in steps 9 and 10.

| Step | Cases |
|---:|---|
| 4 | `EVT` 2, 3, 5 to 17, 21, 24 to 30 |
| 5 | `PSY` 1 to 30, `EVT` 22 and 23, `CON` 9 and 15 |
| 6 | `SOC` 1 to 4, 7 to 12, 30, 31, 35, 37, 40, 42, 62, 65 |
| 7 | `SOC` 5, 6, 13 to 29, 32 to 34, 36, 38, 39, 41, 43 to 46, 63, `CON` 7 and 8 |
| 8 | `SOC` 47 to 61 |
| 9 | `EVT` 18 and 20, `SOC` 64, `CON` 4, 11 and 13 |
| 10 | `EVT` 1, 4, 19 and 20, `CON` 1 to 3, 5 to 10, 12, 14 and 15 |
| 14 | `SOC` 46 and 53 with real encounters |

`CON` 14 is proved for a new world, the only choice of the first version. The other steps
have no case in the catalogue and state their own tests in their pull requests. Step 13 adds
the cases for encounters, including gaining and losing Good Comrade and Aloof.

## Rules for every step

- The full test suite passes, and the independent review approves the final commit.
- New files and new imports between modules enter the
  [project graph](project-graph.yaml). Rules belong to `domain`, tables to
  `persistence`. The cases of a step enter [`evals.md`](../engineering/evals.md) with it.
- Rules never read the computer's clock and never draw a number by themselves. They receive
  both from outside, so that tests are exact.
- The [quality gates](../engineering/quality-gates.md) apply: Q2 to every step that writes
  data (1, 9, 10, 11, 14 and 15), Q3 to the parser in step 3, and Q4 to each schema change.
- Until step 12, nothing changes in the values, the diary or the reports that exist today.

## Risks

| Risk | What reduces it |
|---|---|
| After a schema change, an older version of the application no longer opens the database | Two schema changes, and a third in step 14, each with a backup |
| The ledger grows too much in a long career | Step 9 [measured it](rpg-events.md#estimated-size) with an invented career of 500 missions: 4 MB with one companion, 35 MB with ten. |
| Rebuilding makes each import slow | Step 10 [measured it](rpg-events.md#estimated-size) with the same career: 0.4 s for a new mission with one companion, 3.1 s with ten. A file with nothing new calculates nothing. |
| The real Dossier details one companion | The ground crew, and a complete experience that never depends on a second companion |
| The wording of a report was never observed | It stays unknown and produces nothing. New wording needs a real example. |
| The numbers do not feel right | Two playtests. The numbers stay adjustable. |
| The work stops midway | Each stage leaves the application working, and stages 1 to 3 change nothing visible |

## Decisions for the maintainer

1. **Where the RPG appears: decided on 2026-12-24.** It appears inside the current screens, not
   in a screen of its own. This settles the design of steps 11 and 15 and authorizes no code.
2. **Authorization of code: steps 1 to 11, on 2026-12-24, and steps 12, 14 and 15, on 2026-12-25.** The other steps still need the
   maintainer's authorization before they start. Every step is a draft pull request, and
   merging it needs approval too.
3. **Building before Gate C: authorized on 2026-12-24.** The
   [governance checkpoint](../engineering/governance-checkpoint-2026-12-23.md) says that
   implementing the social RPG needs Gate C, and Gate C needs a finished version to
   demonstrate. The maintainer authorized building it first. Gate C, approved on 2027-01-01, then
   judged whether the social core is coherent and testable. Public release stays with Gate D.
   Steps 11 and 15 write real data from the window, which needs Gates A and B or an explicit
   exception. On 2026-12-24 the maintainer gave the exception for step 11 only. On
   2026-12-25 he gave it for the answers of the encounters, in step 15. It approves neither gate.
4. **Text of the encounters: decided on 2026-12-24.** Claude writes it and the maintainer
   reviews it before it enters the application. The application does not generate it.
5. **Historical sources.** Those for the order of ranks are in [RPG Rank Order](rpg-rank-order.md),
   checked by the maintainer on 2026-12-24. Those for the titles and names of the ground crew
   are in [RPG Ground Crew](rpg-ground-crew.md), approved by the maintainer on the same day.

## Not in the first version

Continuing an existing world in another career: the contract allows it, but what passes from
one career to the other is not defined, and the mission key does not separate two careers
inside one world. It needs its own definition first.

Also [squadron morale](rpg-squadron-morale.md) and [grief](rpg-grief.md), which the second version adds like the [personal goals](rpg-personal-goals.md), confidence, competence, interests, goals of the companions, reputation beyond Traits,
fictional pilots, wounds or deaths of ground crew, and any generated text.
