# RPG and Social Simulation Domain Contract 2.0

Status: Approved by the maintainer on 2026-12-24. Its rules are on `main`

Owner: maintainer

Scope: specification only. This contract authorizes no production code, schema
migration, formula rebalance or issue, and it does not approve Product Gate C,
which was [decided apart](../engineering/product-gate-c-decision.md).

## Context

WoFF Mate already calculates fatigue, morale and stress, and it writes the diary.
Storage also exists for wingman personality and memory, but nothing in the
application uses it yet. This contract sets the rules that every later model must
follow: Personality, Memory, Relationships, Psychological State, Events, NPC
Decisions, Encounters, Squadron State, Campaign World, Narrative and UI.

Current constants, scales, probabilities and formulas are legacy behavior. They
are compatibility evidence, not the final domain model.

Without one contract, later systems risk duplicating state, inventing WoFF facts,
losing provenance, producing campaigns that cannot be replayed, or letting
narrative and UI make domain decisions.

## Player value

- Characters remain recognizable, and campaign consequences persist.
- Memories and relationships have traceable causes.
- Temporary psychological state can change and recover.
- NPC behavior remains understandable.
- Careers remain isolated from each other.
- Reopening or replaying a campaign never rewrites its history.

## Decisions

The maintainer accepted the first six decisions on 2026-12-23 and added the other
three on the same day.

| Topic | Decision |
|---|---|
| Existing campaigns | The social RPG starts at activation. Earlier missions generate no memories. |
| Corrected source evidence | A correction event reverses the old effect and applies the new one. |
| Chance | It stays. Each draw happens once and is stored. |
| Incomplete identity | The squadron member is shown, but owns no personality or memory. |
| Days without missions | Recovery uses the days between known campaign dates. |
| Missing data | Aspects that the game does not record are deduced from what it supplies. |
| Career pilot | The pilot has no simulated personality or opinions, but earns Traits during the campaign, and they influence the companions. |
| Companions | Besides the members that the Dossier details, the first version adds fictional ground crew, always identified as created by WoFF Mate. |
| First version | Eight states and the pilot's Traits are fully defined. The other concepts stay listed. |

## Principles

- WoFF evidence is authoritative for WoFF facts.
- Simulated state is authoritative only inside the RPG and social domain.
- `unknown`, `false`, `0`, normal, absent and unavailable are distinct states.
- UI never derives authoritative RPG or social state.
- Historical plausibility constrains interpretation. It never justifies inventing
  undocumented WoFF, OFFbase or OFFice behavior.
- Generative AI remains out of scope.

## Classification

Every value has exactly one class and, separately, one origin.

| Class | Meaning | Examples |
|---|---|---|
| Source Fact | Authoritative WoFF evidence, or its deterministic normalization under an approved rule | Mission completed, confirmed wound, mission date |
| Domain Event | Immutable, idempotent record of something that occurred or was established | Wingman lost, promotion, encounter choice |
| Persistent Simulation State | Long-lived state caused by events and rules | Personality baseline, memory, relationship |
| Derived State | Deterministic result of persistent inputs, normally not stored on its own | Fatigue band, encounter eligibility |
| Narrative | Readable text about existing state, without domain authority | Diary entry, dialogue |

| Origin | Meaning |
|---|---|
| WoFF | Read or normalized from game files |
| Rule | Produced by an identified rule and ruleset version |
| Deduction | Concluded by a rule from WoFF evidence that does not state it directly |
| Random draw | Drawn once by a rule and stored |
| Player choice | An explicit action in an approved interaction |

## Time

The social RPG is event-driven, with no real-time loop. State may change only at
these boundaries:

- ingestion of an authoritative event;
- mission completion;
- advance of the campaign date;
- an explicit Campaign World event or social interaction;
- deterministic replay or migration.

Every temporal state defines its evaluation boundary, causes, recovery, decay,
duration, bounds, interactions, and behavior for skipped days and unknown dates.

## Events

```text
WoFF relational/source state
  -> normalized authoritative facts
  -> append-only RPG/social event ledger
  -> materialized current RPG/social projections
```

The ledger serves only persistent RPG and social consequences. The rest of WoFF
Mate is not converted to event sourcing.

Each event contains at minimum:

| Field | Purpose |
|---|---|
| `event_id` | Stable identity used to reject duplicates, defined in [Event identity](rpg-events.md#event-identity) |
| `event_key` | Identity shared by all revisions of one event, used by references and by ties between memories |
| `revision`, `withdrawn` | Position among the corrections of one event, and whether it still counts |
| `campaign_world_id` | World that owns the consequence |
| `aggregate_type`, `aggregate_id` | Entity that the event belongs to |
| `event_type`, `payload` | What happened, including any stored draw |
| `effective_at` | Campaign date |
| `recorded_at` | Audit metadata only |
| `event_origin`, `source_evidence` | Origin and supporting evidence |
| `causal_parent_ids` | Events that caused this one, or the event being corrected |
| `deterministic_sequence_or_tie_break` | Stable order within one campaign date, taken from the evidence and never from the order of arrival |
| `event_schema_version` | How the event is serialized |
| `ruleset_version` | Which rules produced the consequence |

The schema version and the ruleset version remain separate.

## Invariants

| ID | Rule |
|---|---|
| RPG-AUTH-001 | Simulation-generated state is never presented as WoFF evidence. |
| RPG-FACT-001 | Missing evidence is not negative evidence. |
| RPG-INFER-001 | A deduction records its evidence, its rule and whether it is certain or probable. It is shown as a WoFF Mate deduction, never as a game record. It needs positive evidence, never silence alone. It cannot set death, wounded status, identity, claims or victories. Direct evidence replaces it through a correction. One exception, for the [flight companions](rpg-encounters.md#flight-companions): their identity is a deduction, and it never changes a roster, status, claim or any game record. |
| RPG-NARRATIVE-001 | Narrative and presentation cannot create or override domain facts. |
| RPG-TIME-001 | Host wall-clock time cannot advance RPG state or change historical order. |
| RPG-TIME-002 | Recovery and decay use the elapsed days between two known campaign dates, applied in one step. An unknown date changes nothing. |
| RPG-REPLAY-001 | Identical initial state, ordered events, ruleset versions and stored draws produce equivalent canonical state. |
| RPG-EVENT-001 | Reprocessing an event with the same identity cannot duplicate a consequence. |
| RPG-CORRECT-001 | When source evidence for an applied event changes, a correction event references the original, reverses its effects and applies the corrected ones. Late events are applied in campaign order. No event is edited or deleted. |
| RPG-WORLD-001 | Persistent RPG and social state is scoped by `campaign_world_id`. |
| RPG-WORLD-002 | Each new independent Career receives its own opaque `campaign_world_id`. Continuing an existing world is always an explicit player choice. |
| RPG-TRACE-001 | Every persistent state transition identifies its causal events and rule version. |
| RPG-IDENTITY-001 | Personality, Memory, Relationships and consequences attach to stable Character identity, never to display name or roster position. One exception, for the [flight companions](rpg-encounters.md#flight-companions), whom the game identifies only by squadron and name. |
| RPG-IDENTITY-002 | A squadron member without complete identity evidence may be displayed, but owns no Personality, Memory or Relationship. Display name alone never completes identity. A flight companion is a separate kind, and a historical pilot named in a formation never becomes one. |
| RPG-FICTION-001 | A fictional person receives a stable identity at creation, is always identified as created by WoFF Mate, and never enters the roster, missions, claims, losses or statistics taken from the game. Only ground crew may be fictional in the first version. |
| RPG-RANDOM-001 | Every random outcome that affects persistent state is drawn once and stored with its event. Replay, correction and reopening reuse it. |
| RPG-START-001 | For a Career that predates the social RPG, persistent social state begins at activation. Earlier missions remain source history and never generate retroactive Memories, Relationships or Personality changes. |

## Domain boundaries

- **Personality** is a set of relatively stable tendencies. Temporary state,
  competence, memories and relationships are not personality. Rank, squadron,
  service, nationality and role are context.
- **Memory** is one Character's structured, subjective record of an event. It is
  distinct from the event, and two Characters may remember it differently. Its
  relevance may decay without deleting evidence.
- **Relationships** are directional: A to B is not B to A. The first version uses
  few dimensions and does not count one event through several correlated values.
- **Psychological state** avoids clinical diagnosis. PTSD and depression are never
  numeric attributes. Adverse experiences appear as events, memories, persistent
  consequences and recovery.
- **Individual morale and squadron morale** are separate. Squadron morale is not
  called military cohesion unless a later specification models that concept.
- **Campaign World** is an ownership and continuity container, not a synchronized
  simulation of the whole war.

## First version

Full definitions are required only for Fatigue, Morale, Stress, Recovery,
Personality, Values, Memory and Relationship, and for the Traits of the career pilot.

Each definition covers meaning, class and origin, stored or derived status, scale,
initial state, causes, recovery and decay, update boundary, bounds, interactions,
unknown-data behavior, provenance, explainability, evaluation and version behavior.

These concepts stay
listed and undefined: confidence, competence, interests, motivations, goals of the companions,
learned behavior, reputation beyond Pilot Traits, social effects and NPC behavior.
Encounters were defined later, in [their own document](rpg-encounters.md), and so were [grief](rpg-grief.md),
[squadron morale](rpg-squadron-morale.md) and the [personal goals](rpg-personal-goals.md) that the player sets for his pilot.

## Explainability

Each decision or state evaluation can produce a trace with `selected_result`,
`rule_id`, `ruleset_version`, `relevant_input_factors`, `top_contributors` and
`causal_event_ids`. The player need not see it, but tests, debugging and balancing
must be able to read it.

## Legacy compatibility

All current formulas and stored fields are listed in the
[RPG Legacy Inventory](rpg-legacy-inventory.md) before replacement.
Characterization tests preserve existing behavior while this contract remains a
specification. No legacy value is silently reinterpreted or regenerated.

Known differences on `main` at `3719ceb`:

| Area | Current behavior | Invariant |
|---|---|---|
| Fatigue, morale and stress (`woff/rpg_system.py`) | Each calculation makes a random draw that is not stored, so correcting the latest mission can change a value by chance | RPG-RANDOM-001, RPG-REPLAY-001 |
| `pilot_rpg_stats` | Only the latest values are stored, without a cause | RPG-TRACE-001 |
| `wingmen_memory` | No duplicate protection and no link to the source mission | RPG-EVENT-001, RPG-TRACE-001 |
| `wingmen_personalities` | Aerial skill is stored with personality, and a new write replaces the previous one | Personality boundary |
| All RPG tables | No `campaign_world_id` | RPG-WORLD-001 |

## Required evaluations

At minimum, deterministic evaluations prove that:

1. identical ordered events produce equivalent canonical state;
2. repeated event application is idempotent;
3. unknown evidence remains unknown, and an unknown date changes nothing;
4. simulated data cannot become a source fact;
5. one Campaign World cannot change another;
6. wall-clock time does not advance the simulation;
7. derived state can be reconstructed;
8. Personality and Memory stay attached to stable Character identity;
9. a member without complete identity owns no Personality, Memory or Relationship;
10. narrative cannot alter facts;
11. state transitions identify their causal events and rule version;
12. stored draws remain unchanged on replay and correction;
13. a correction leaves the same state as if the corrected fact had arrived first;
14. missions that predate activation generate no social state;
15. a deduction never changes a source record, and direct evidence replaces it;
16. a fictional person never appears as game data.

Counterfactual evaluations are added where useful. For example, with the same
Character and history and only Stress changed, only behavior that explicitly
depends on Stress may differ.

## Dependencies

This contract relies on stable Career identity, campaign namespace isolation,
transaction and migration contracts, deterministic RNG testing, existing RPG
invariants, provenance contracts and immutable UI read models.

It is authoritative for the later models of Personality, Events, Memory,
Relationships, Psychological State and Recovery, NPC Goals and Decisions,
Encounters and Dialogue, Squadron Morale, and Campaign World persistence. Those
models must not redefine these rules.

## Out of scope

Production implementation, formula or probability changes, production schema
migration, generative dialogue, chatbot NPCs, multiplayer, modification of WoFF,
clinical profiling, and recreating OFFbase behavior only because it existed.

## Historical evidence

Three kinds of evidence answer different questions and are never conflated:

- OFFbase and 3P documentation: which design ideas existed before.
- Archives, research and museums: what was historically plausible.
- WoFF Mate architecture: what is a good technical and product decision now.

## Approval

The maintainer approved this contract and these six parts on 2026-12-24, at the revision
merged in [PR 275](https://github.com/Malboro66/woff-mate/pull/275):

- [Domain glossary](rpg-glossary.md)
- [Fatigue, Morale, Stress and Recovery](rpg-psychological-state.md)
- [Personality, Values, Memory, Relationship and Pilot Traits](rpg-character-social-state.md)
- [Event types and identity keys](rpg-events.md)
- [Inventory of current formulas and stored fields](rpg-legacy-inventory.md)
- [Evaluation catalogue](rpg-evaluation-catalog.md)

The approval covers the rules. It does not authorize code, a schema migration, an issue or
Product Gate C. The numbers were tested only in simulation and stay adjustable. A later
change to the rules needs a new review.
