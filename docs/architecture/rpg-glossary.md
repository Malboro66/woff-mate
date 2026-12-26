# RPG Domain Glossary

Status: Approved by the maintainer on 2026-12-24. Specification only

Owner: maintainer

Scope: the words that the [RPG domain contract](rpg-domain-contract.md) and its definitions
use, with one meaning each. When a word here and a definition disagree, the definition is
right and the glossary is corrected.

## People

| Term | Meaning | Do not confuse with |
|---|---|---|
| Player | The real person who uses WoFF Mate. Makes the choices. | Career pilot |
| Career pilot | The pilot that the player flies as in WoFF. Has fatigue, morale, stress and Traits, but no Personality, Values, Memory or Regard. | Companion |
| Character | Any person with stable identity in one Campaign World: the career pilot or a companion | Squadron member |
| Squadron member | A person that the Dossier lists. Without complete identity evidence, is only displayed. | Companion |
| Companion | A squadron member with complete identity evidence, one of the ground crew, or a flight companion. Owns Personality, Values, Memories and Relationships. | Historical pilot |
| Ground crew | The mechanic and the adjutant. Fictional, created by WoFF Mate. | Squadron member |
| Historical pilot | A person in the game's squadron and ace files. Owns no simulated state. | Companion |
| NPC | Any companion, when speaking of behavior and encounters | Career pilot |
| Wingman | The name that the current code and tables use for a squadron member | Companion |

## Places and ownership

| Term | Meaning |
|---|---|
| Career | One pilot's service in WoFF, kept apart from others by stable identity |
| Campaign World | The container that owns all RPG and social state of a career. One career, one world, unless the player explicitly continues an existing one. |
| Activation | The moment when the player starts the social RPG for a career. Its date is a campaign date. |
| Campaign date | A date inside the game. The only time that moves the simulation. |

## Facts and state

| Term | Meaning |
|---|---|
| Source | A game file, such as the Dossier, PilotLog or PilotClaims |
| Evidence record | What one source stated, kept with its key. A Source Fact. |
| Direct evidence | Evidence that states the fact itself |
| Deduction | A conclusion that a rule draws from evidence that does not state it. Certain or probable, and never made from silence. |
| Unknown | No evidence states the value. It is not zero, false or normal. |
| Baseline of a status, rank or mission count | The value from which the first change is measured. It has no effect. |
| Baseline of Values | The value at creation. Values never move more than 15 points from it. |
| In service | The Dossier states `In Service` or `Active`. Ground crew always are. |
| Status group | Statuses that count as one, such as `Wounded` and `In Hospital` |
| Projection | Current state calculated from the events. Can be deleted and rebuilt. |
| Band | The word shown for a range of numbers, such as Rested or Friendly |
| Legacy value | A number stored by the current formulas. Never converted. |

## Events

| Term | Meaning |
|---|---|
| Domain event | An immutable record of something that happened, with a key and a cause. Usually called event. |
| Event ledger | All events of a world. Only grows. |
| `event_key` | What the event is. The same in all its revisions. |
| `event_id` | One revision of one event |
| Revision | A later version of an event, added when the evidence changes |
| Correction | A revision above 1. Replaces the effect of the previous one, which stays in the ledger. |
| Withdrawn | A revision which says that the evidence no longer supports the event |
| First known value | An event that sets a status or rank for the first time and has no other effect |
| Late evidence | Evidence about an earlier campaign date than others already read |
| Draw | A random number, made once and stored with its event |
| Replay | Building the projections again from the ledger. Makes no draw. |
| Ruleset version | Which rules produced an effect |

## States

| Term | Meaning |
|---|---|
| Fatigue | Physical tiredness from recent flying |
| Morale | Willingness and confidence to continue |
| Stress | Tension left by danger and loss. Not a diagnosis. |
| Recovery | The rule that moves fatigue, morale and stress toward rest. Not a number. |
| Personality | How a companion usually behaves. Fixed. |
| Descriptor | A word derived from Personality, such as Kind or Cautious |
| Values | What a companion puts first when two good things conflict. Priority and Credit. |
| Memory | What one companion remembers of one event |
| Strength | How present a memory is, from Vivid to Forgotten |
| Recall | Giving an encounter the strongest memories that concern it |
| Relationship | How one companion sees one other person. Has Familiarity and Regard, in one direction. |
| Familiarity | How well he knows the other person |
| Regard | How much he likes and trusts the other person |
| Resting value | The value to which regard, morale, fatigue or stress returns |
| Trait | What the career pilot has become known for, such as Ace. Earned from events. |
| Encounter | An interaction between the career pilot and a companion, with an answer of the player. Defined in [RPG Encounters](rpg-encounters.md). |

`personality_trait` in the current database is a legacy label of a wingman. It is neither a
descriptor nor a Trait.
