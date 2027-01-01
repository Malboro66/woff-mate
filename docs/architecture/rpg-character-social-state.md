# Personality, Values, Memory, Relationship and Pilot Traits

Status: Approved by the maintainer on 2026-12-24. Its rules are on `main`

Owner: maintainer

Scope: specification only. It defines the last four of the eight first-version states
of the [RPG domain contract](rpg-domain-contract.md) and follows its invariants. The
other four are in [Fatigue, Morale, Stress and Recovery](rpg-psychological-state.md).
It authorizes no production code, schema migration or change to stored data. All
numbers are proposed game balance, not psychological or historical claims.

## Current behavior

This inventory describes `main` at `962b554`.

| Item | Current behavior |
|---|---|
| `generate_personality` in `woff/rpg_system.py` | Draws six values (aerial skill, aggression, charisma, intelligence, physicality, professionalism) and one label. Nothing in the application calls it. |
| `wingmen_personalities` | Can store that result. Nothing in the application writes it. |
| `wingmen_memory` | Can store an event type, date, text and two impacts. Nothing in the application writes it. |
| Values and relationships | Do not exist |
| `squad_members` | Keeps only the latest status, rank and mission count of a member. Earlier values are overwritten. |

**Prerequisite:** the rules below compare Dossiers of different dates. They need a
dated history of what each Dossier stated, which does not exist today.

If a database holds rows in those tables, they are kept unchanged and are not
converted. The six old values mix ability with temperament, so they are not read as
the Personality defined here. Aerial skill and physicality belong to competence,
which the first version does not define.

## Who owns these states

- A **companion** owns Personality, Values, Memories and Relationships. There are two
  kinds: a squadron member that the Dossier details with complete identity evidence, and
  a member of the [ground crew](#ground-crew), who is fictional.
- The **career pilot** owns none of them. The player decides what the pilot thinks and
  feels about others. Fatigue, morale and stress still belong to the pilot.
- The career pilot also earns **Traits** during the campaign. They describe what the
  pilot has done, never what the pilot thinks, and they influence the companions.
- Relationships go from a companion to the career pilot, and from a companion to
  another companion. A to B and B to A are separate records.
- Members with incomplete identity, and historical pilots shown from the game's
  squadron files, own nothing.

### Evidence that the game supplies

| Evidence about a companion | Available | Use |
|---|---|---|
| Name, birth date and personal evidence | Yes | Identity |
| Status | When the Dossier states it | Direct, may be unknown |
| Rank | Yes | Direct. A promotion needs a known order between the two ranks. |
| Number of missions flown | When the Dossier states it | Deduction of shared missions |
| Skill, morale, opinions, friendships | No verified field | Never read as WoFF data |
| Departure or transfer | Of the companion, no. A missing row is not proof. Of the pilot, yes: PilotSquads dates his transfer. | When the pilot changed squadron, see below. Otherwise nothing is deduced |

**Those who stayed in the old squadron.** PilotSquads states that the pilot was transferred. When a
Dossier of that date or later details other companions and not a man who was detailed before the transfer, that man
gets the status `transferred` on the date of that Dossier. It is a probable deduction. He hears of nothing more,
speaks in no encounter and his open offer closes. If a later
Dossier details him again, the deduction is withdrawn. It is never set for a man known to be dead, a prisoner or retired.
A British squadron that only took its RAF name, such as `RFC-56` to `RAF-56`, is no transfer.

The Dossier details few members. In the one real career examined, it details one. For
this reason the maintainer decided on 2026-12-23 to add fictional ground crew.

### Ground crew

The game does not record ground crew, so these people contradict none of its data.

- **Who:** two people in the first version, the pilot's mechanic and the squadron
  adjutant. The titles shown depend on the service, as listed in
  [RPG Ground Crew](rpg-ground-crew.md).
- **Creation:** once, on the activation date. They receive a stable identity, a name from
  an authored list for the service, and their draws. All are stored. A name already used
  by a person in the Dossier or the squadron files at that time is not chosen.
- **Origin:** Rule and Random draw. Wherever they appear, they are identified as created
  by WoFF Mate. They never enter the roster, missions, claims, losses or any statistic
  taken from the game.
- **Status:** they have no Dossier status. The rules treat them as always in service. In
  the first version they are not wounded, killed or promoted, and they stay with the
  pilot when the squadron changes.
- **Same rules:** Personality, Values, Memory, Regard and the influence of Traits work as
  for any companion. They have relationships with the pilot, with each other and with the
  Dossier companions, in both directions. Their familiarity with everyone at activation
  starts at 20. They fly no missions, so they have no shared missions.
- **Later evidence:** if the Dossier later details someone with the same name, that is
  another person.

## Common rules

- Class: Persistent Simulation State, except the values marked as derived. Origin:
  Rule, Deduction or Random draw as stated for each. None is ever shown as WoFF data.
- Every record belongs to one stable Character identity in one Campaign World.
- Every change records its event, rule and `ruleset_version`.
- All stored values are integers. A change is applied, then limited to its range.
- All events of one campaign date read the state from before that date, after the return
  for the elapsed days up to that date. Their changes
  are added up, applied once, and only then limited. The order of the events within a
  date therefore never matters.
- If several Dossiers have the same campaign date, each value comes from the Dossier
  that states it with the highest mission count of the pilot. One that does not state
  the value is ignored. If they tie and disagree, the value is unknown for the date.
- **Status and rank events** need a change between two known values. The baseline is the
  latest known value up to activation or, without one, the first known value after it. A
  baseline has no effect.
  Unknown values between them are ignored. The same rule applies to these events in
  the [other four states](rpg-psychological-state.md).
- "Killed" means that the known status changes from outside the group `Deceased`,
  `Dead` and `KIA` to inside it. "Wounded" means the same for the group of statuses
  that contain `wounded` or `hospital`. A change inside one group is not a new event.
- **Learning of an event:** a companion is affected by an event about someone else only
  when his latest known status is in service, including the status stated on that date.
  That he heard of it is a probable deduction. This applies to Values, Regard and
  Memory. His own wound and promotion always affect him, unless he is dead on that date.
- A claim or mission from before activation never counts, even when the claim is decided
  later.
- The player sees words, never numbers.
- "In service" means that the Dossier states `In Service` or `Active`. Ground crew are
  always in service.
- Nationality, service, rank, age and squadron never set or change these values.
- These states do not change fatigue, morale or stress, and those do not change them, with one
  exception since ruleset 3: the Familiarity and the Regard of a dead companion decide how long the pilot
  [mourns him](rpg-grief.md#who-mourns). Encounters may read all of them.

Companions, Personality and Familiarity are in `woff/rpg_companions.py`. Values, Regard and
Memory are in `woff/rpg_social.py`, and the Traits in `woff/rpg_traits.py`. All of them work
in memory only, and apply only to a career with the social RPG, which the player begins in the career window.

## Personality

Meaning: how a companion usually behaves. It is not ability, mood or opinion.

| Dimension | Low | High | What it decides in an encounter |
|---|---|---|---|
| Sociability | Keeps to himself | Seeks company | Who starts a conversation |
| Warmth | Cool in manner | Kind in manner | How support and condolence are given |
| Discipline | Loose with rules | Strict with rules | What causes a disagreement, and how orders are discussed |
| Boldness | Weighs the risk first | Acts first | How a mission is judged afterwards, and how directly he speaks |

A dimension stays only while an encounter needs it. Emotional reactivity, curiosity
and intelligence are left out, because no first-version encounter needs them.

- **Creation:** once. For ground crew, see above. For the others, dated by the earliest
  Dossier that gives the companion complete identity, or by the activation date if that
  Dossier is older. If an earlier Dossier arrives late, the creation moves to its date and
  keeps its draws. Each dimension is the sum of two stored draws from 0 to 50. Middle values
  are more common than extremes.
- **Scale:** 0 to 100. Low is 0-30, middle is 31-69 and high is 70-100.
- **Changes:** none. Personality is fixed in the first version. No event, state,
  reopening or replay draws it again.
- **Correction:** if two records prove to be the same person, the creation with the
  earlier campaign date is kept. A tie keeps the lower stable identity. The events of
  both are then evaluated once for that person. If identity evidence is withdrawn, the
  state is kept but not used.

### Descriptors

Descriptors are Derived State. A companion shows at most two, taken from low or high
dimensions. The dimension furthest from 50 comes first, and a tie follows the order
of the table.

| Dimension | Low | High |
|---|---|---|
| Sociability | Reserved | Outgoing |
| Warmth | Distant | Kind |
| Discipline | Easygoing | Methodical |
| Boldness | Cautious | Bold |

With no low or high dimension, no descriptor is shown.

## Values

Meaning: what a companion puts first when two good things conflict. Personality
describes manner; a value describes priority. A strict man may still put his
comrades before an order.

| Value | 0 | 100 | What it decides |
|---|---|---|---|
| Priority | Comrades first | Duty first | The side he takes when an order costs a comrade |
| Credit | The squadron's success | His own name | How he takes the success, claims and promotion of others |

- **Creation and scale:** the same as Personality, with their own stored draws. The
  value at creation is the baseline.
- **Changes:** slow, only from the events below, and never more than 15 points from the
  baseline. Values do not drift with time.

| Event | Evidence | Priority | Credit |
|---|---|---:|---:|
| Another companion is killed, and the regard for that companion was 60 or more | The Dossier status changes to killed | -5 | 0 |
| The companion himself is promoted | The Dossier rank changes to a known higher rank | +3 | 0 |
| The companion himself is wounded | The Dossier status changes to wounded | 0 | -3 |

A value is shown only through what the companion says and does, never as a label.

## Relationship

Meaning: how one companion sees one other person. It has two independent dimensions.

| Dimension | Meaning | Scale | Start |
|---|---|---|---:|
| Familiarity | How well he knows the other person | 0 to 100 | 20 if the latest Dossier at activation lists both, or lists one and the other is ground crew, or both are ground crew. Otherwise 0. |
| Regard | How much he likes and trusts the other person | 0 to 100 | The resting value |

A relationship is created with the companion, for the career pilot and for each other
companion. The start of 20 is an initial value, not a memory of earlier events. The
start of 0 does not claim that someone arrived; it says only that nothing earlier is
known. Trust, respect, rivalry, fear and resentment are not separate numbers. A
dimension is added only when an encounter cannot be explained without it.

### Familiarity

Familiarity is the start value plus three separate totals, limited to 100 at the end.

| Total | Evidence | Change |
|---|---|---:|
| Days together | Probable: both people are in service in two consecutive Dossiers | +1 for each day between them. This total stops when start and days reach 60. |
| Shared missions | Probable, for a companion and the career pilot: after the first of those Dossiers and up to the date of the second, the companion's mission count rose and the pilot flew | +1 for each mission, up to the smaller of the two numbers |
| Encounters | An encounter that took place | Set by the encounter |

- "Consecutive" counts only Dossiers in which both people have a known status. One
  that does not list the companion, or gives no status, is skipped.
- Ground crew need no Dossier status: only the known status of the other person counts.
  Between two ground crew, every day from activation to the latest Dossier counts.
- If either known status is not in service, the interval adds nothing.
- For shared missions, Dossiers that do not state the companion's mission count are
  also skipped. Every known status between the two that are compared must be in service.
- Only days and missions from activation onward count.
- Dividing an interval never changes the days. It can lower the shared missions,
  because the evidence is then more exact.
- Shared missions name no specific mission.
- Familiarity does not fall. Absence does not make a person unknown.

| Familiarity | Shown as |
|---|---|
| 0-19 | Barely known |
| 20-59 | Acquainted |
| 60-100 | Well known |

### Regard

| Event about the other person | Evidence | Change |
|---|---|---:|
| The career pilot's claim is confirmed | An explicit confirmation | +2, or 0 if the companion's Credit is high |
| The career pilot's claim is rejected | An explicit rejection | -2 |
| The career pilot survives being shot down | Result `Shot Down` without death. If later evidence shows that he died, a correction applies. | +3 |
| The other person is wounded | The Dossier status changes to wounded | +3 |
| The other person is promoted | A known higher rank | +2, or -3 if the companion's Credit is high |
| A third person, an identified companion, is killed | The Dossier status changes to killed | +4 |
| Encounter | A choice or outcome | Set by the encounter, from -8 to +8 |

- A claim without a decision changes nothing.
- Events other than encounters never raise regard above 75 or lower it below 35. Only
  contact between two people makes them Close or Hostile. On one date, these events are
  added and limited first, and then the encounters are added.
- **Resting value:** 45, 50 or 55 for low, middle or high Warmth. For the career pilot,
  the influence of the [Traits](#pilot-traits) is added.
- **Return to rest:** for every 10 whole campaign days since the last event that changed
  this regard or its resting value, regard moves 1 point toward the resting value, from
  above or below, and stops there. It is calculated from the date of that event, so no
  daily record is needed. A date whose events leave both unchanged, because they cancel
  out or a limit stops them, does not restart the count.

| Regard | Shown as |
|---|---|
| 0-24 | Hostile |
| 25-44 | Cold |
| 45-59 | Neutral |
| 60-79 | Friendly |
| 80-100 | Close |

When either person dies or the career ends, the relationship is frozen at that date.
It is kept and no longer changes. If a later Dossier states another status, such as the
return of a prisoner, the relationship continues from that date, including its events. A
death of the pilot that a mission result states is final.

## Memory

Meaning: what one companion remembers of one event. The event is shared; each
companion's memory of it is his own.

A memory stores its owner, the event, the people involved, the campaign date, the kind
and the initial strength. It stores no text. Text belongs to the narrative.

| Kind | Evidence | Strength | Fades by | Never below |
|---|---|---:|---|---:|
| Another companion killed | The Dossier status changes to killed | 90 | 1 a day | 50 |
| Own wound | Status changes to wounded | 70 | 1 a day | 40 |
| Another companion wounded | Status changes to wounded | 60 | 1 a day | 20 |
| Career pilot wounded | Status changes to wounded | 60 | 1 a day | 20 |
| Career pilot shot down and alive | Result `Shot Down` without death | 60 | 1 a day | 20 |
| Own promotion | A known higher rank | 50 | 1 a day | 20 |
| Career pilot's claim confirmed | An explicit confirmation | 40 | 2 a day | 0 |
| Encounter | A choice or outcome | Set by the encounter, up to 60 before the subjective part | 2 a day | 0 |

- **Subjective part:** when the event is about another person, the initial strength is
  10 higher if the owner's regard for that person was 60 or more, and 10 lower if it was
  below 45. An encounter names one person as its subject for this rule. The result stays
  between 0 and 100. The fading and the lower limit do not change.
- **Who remembers:** the companions who learned of the event, and the person himself for
  his own wound or promotion.
- **Current strength** is Derived State, calculated from the campaign days since the
  event. A memory whose initial strength is below the lower limit stays at its
  initial strength.
- **Forgetting:** at 0, a memory is kept as history but is never recalled.
- **Recall:** an encounter receives at most the three strongest memories that concern
  its participants. A tie goes to the later event, then to the higher `event_key`, which
  comes from the evidence and never from the order of arrival. A memory concerns the person
  whom its event is about. An encounter about a lost companion therefore names him among
  its participants, although he is absent.
- A memory never states more than its evidence. It does not say how someone was shot
  down, or that the owner saw it.

| Current strength | Meaning |
|---|---|
| 60-100 | Vivid |
| 30-59 | Clear |
| 1-29 | Faint |
| 0 | Forgotten |

When a companion dies, his memories are kept and no longer recalled.

## Pilot Traits

Meaning: what the career pilot has become known for. A Trait is earned from events, never
drawn, chosen from a list or given at the start. It is not Personality and never decides
for the player.

- **Class and origin:** Persistent Simulation State, from a rule. Gaining or losing a
  Trait is a domain event that names the events that caused it.
- **Start:** none. Only events from activation onward count.
- **Boundary:** Traits are evaluated after all other events of a campaign date, and take
  effect then. Each Trait is held or not held. It has no level.
- **Unknown data:** a claim without a decision and an unknown date are not counted. A
  mission without a recognized type does not count for Hardened, but counts for Veteran
  and Survivor. No Trait is earned from silence, so there is none for
  avoiding damage.
- **Shown to the player:** the name and what caused it.

| Trait | Gained when | Lost when |
|---|---|---|
| Veteran | 50 missions flown | Never |
| Ace | 5 claims confirmed | Never |
| Survivor | 5 missions survived with a shoot-down, crash or forced landing | Never |
| Hardened | At least 5 of the last 10 missions of recognized type were dangerous tasks | 2 or fewer of the last 10 were |
| Braggart | At least 4 of the last 5 decided claims were rejected | 2 or fewer of the last 5 were |
| Good Comrade | At least 7 of the last 10 encounter choices were supportive | 4 or fewer of the last 10 were |
| Aloof | At least 7 of the last 10 encounter choices were dismissive | 4 or fewer of the last 10 were |

- Traits that look at the last 5 or 10 need that many events first.
- A mission in which the pilot died was not survived. If only a Dossier states his death, no
  mission of that date counts as survived, because any of them may be the one.
- Events count for a Trait even while the pilot is a prisoner. The companions' regard is
  frozen then, and follows the new resting value after his return.
- Dangerous tasks are those defined in
  [Deductions](rpg-psychological-state.md#deductions).
- Good Comrade and Aloof are how the player shapes the pilot. Each encounter states which
  of its choices are supportive, dismissive or neither. A neutral choice also counts as
  one of the last 10.

### Influence on companions

Traits change the resting value of a companion's regard for the pilot. Regard then moves
slowly toward it, and a companion created later starts from it, as someone who already
knows the pilot's reputation.

| Trait | Change of the resting value | Exception |
|---|---:|---|
| Veteran | +3 | None |
| Ace | +5 | -3 if the companion's Credit is high |
| Survivor | +3 | None |
| Hardened | 0 | +5 if his Boldness is high, -3 if it is low |
| Braggart | -5 | None |
| Good Comrade | +5 | +8 if his Priority is low (comrades first) |
| Aloof | -5 | -8 if his Priority is low (comrades first) |

- The exceptions use the companion's current Credit, Boldness and Priority, after the
  other events of the date. If one of them changes later, the resting value changes too.
- The changes are added, and the resting value stays between 35 and 65. Reputation alone
  makes no one Close or Hostile.
- A new companion knows the Traits that the pilot holds on the date of his creation,
  whatever his status, including one gained on that date. After that, he learns of a gained or lost Trait only while in
  service. If he is not, he learns on the first date when he is in service again.
- An encounter may require a Trait, exclude it or choose its lines by it. It never
  removes a choice from the player without saying why.
- Traits do not change the pilot's fatigue, morale or stress, and they change nothing in
  the regard between two companions.
- Regard may change once for an event and later through the Trait that the event completed.
  The first is the reaction to one event, the second is lasting reputation.

## Order, late evidence and corrections

The order of the [other four
states](rpg-psychological-state.md#order-late-evidence-and-corrections) applies, with
these additions:

1. On one date, a companion's creation comes before every other event.
2. The memories and the changes of Values and Regard of one date are calculated from the
   state before it, then applied together.
3. Late evidence and corrections rebuild these states from that date, with the stored
   draws. A memory or change whose event was corrected away disappears from the
   current state, and the correction stays in the event history.
4. A late Dossier with known statuses splits an interval. Each part is evaluated again.
5. An event without a valid campaign date produces no change until its date is known.
6. Traits are evaluated last on each date. For the windows of 5 or 10 events, claims
   follow the date of their decision, and events of one date follow the order given by
   their evidence.
7. When the date moves forward without an event, the current regard and memory
   strength are the same as after advancing one day at a time.

## Evaluation cases

Unless stated, the companion A has 50 in every dimension and value, is in service on
every date, and is listed with P and B in the Dossier at activation, on day 0. P is the
career pilot, without Traits, and B is another companion. These results were calculated
from the rules above.

| # | Given and event | Expected state |
|---:|---|---|
| 1 | Draws 12 and 15 for one dimension | 27, low |
| 2 | Sociability 75, Warmth 20, Discipline 80, Boldness 50 | Distant, Methodical |
| 3 | Every dimension 50 | No descriptor |
| 4 | Sociability 80, Warmth 80, Discipline 80, Boldness 80 | Outgoing, Kind |
| 5 | A and P at activation | Familiarity 20, regard 50 |
| 6 | A has Warmth 70 | Regard 55 |
| 7 | A is first listed on day 5 | Familiarity 0 |
| 8 | Case 5, Dossiers on days 0 and 10, P flew nothing | Familiarity 30 |
| 9 | Case 5, Dossiers on days 0 and 10, A's count rose by 4, P flew 3 | Familiarity 33 |
| 10 | Case 5, Dossiers on days 0 and 50, A's count rose by 5, P flew 5 | Familiarity 65 |
| 11 | Case 8, but the Dossier of day 10 does not list A | Familiarity 20 |
| 12 | Case 8, then a late Dossier of day 4 shows A wounded | Familiarity 20 |
| 13 | P's claim is confirmed | Regard of A for P 52, memory 40 |
| 14 | Case 13 with Credit 70 | Regard 50, memory 40 |
| 15 | Case 13, 10 days later | Regard 51, memory 20 |
| 16 | Case 13, 25 days later | Regard 50, memory 0, forgotten |
| 17 | P is shot down and survives, regard of A for P 60 | Regard 63, memory 70 |
| 18 | Case 17, 30 days later | Regard 60, memory 40 |
| 19 | Case 17, 90 days later | Regard 54, memory 20 |
| 20 | B is killed, regard of A for B 65 | Priority 45, memory 100, regard of A for P 54, for B frozen at 65 |
| 21 | B is killed, regard of A for B 40 | Priority 50, memory 80, regard of A for P 54 |
| 22 | Case 20, 365 days later | Priority 45, memory 50, regard of A for P 50, for B 65 |
| 23 | Four companions with regard 65 are killed, one at a time | Priority 35 |
| 24 | P is promoted, A has Credit 80 | Regard 47 |
| 25 | A is wounded | Credit 47, own memory 70, regard of B for A 53 |
| 26 | B is killed while A is wounded, regard of A for B 65 | A gets no memory, and his values and his regard for P do not change |
| 27 | Regard of A for P is 74, and P is shot down and survives | Regard 75 |
| 28 | Case 13, then the confirmation is corrected to a rejection of the same date | Regard 48, no memory |
| 29 | A mission or claim from before activation | No change |
| 30 | Case 8, then a late Dossier of day 4 does not list A | Familiarity 30 |
| 31 | Case 10, then a late Dossier of day 25, with all 5 missions before it | Familiarity 65 |
| 32 | A has Credit 80 and regard 74 for P. One Dossier states the promotion of P and the death of B. | Regard 75 |
| 33 | The first known status of B is `Deceased`, after activation | No effect, no memory, no change |
| 34 | The status of A is wounded, then unknown, then wounded | One wound event |
| 35 | Case 7, then a late Dossier of day 3 lists A | Same draws, creation on day 3 |
| 36 | The status of A is `Wounded`, then `In Hospital` | One wound event |
| 37 | Case 9, then a late Dossier of day 5 states A in service without a mission count | Familiarity 33 |
| 38 | Regard of A for P is 74. One claim is confirmed and one rejected on the same date. | Regard 74, and the count of days does not restart |
| 39 | Regard is 75 since day 1, and P is shot down and survives on day 5 | Regard 75 on day 5, 74 on day 11 |
| 40 | Case 8, then a late Dossier from 5 days before activation | Familiarity 30 |
| 41 | Two Dossiers of day 5 with the same mission count say A is in service and wounded | Status unknown on day 5, no event |
| 42 | Case 8, then a second Dossier of day 10, with more missions, does not list A | Familiarity 30 |
| 43 | Regard is 75 since day 1, and P is shot down and survives on day 11 | Regard 75: the return to 74 comes first |
| 44 | Regard is 60 for B since day 1, and B is killed on day 11 | Priority 50, memory 90: regard is 59 on that date |
| 45 | A is wounded and B is killed on the same date | No effect of the death of B on A |
| 46 | Regard is 74, then an encounter of +8 and P shot down on the same date | Regard 83 |
| 47 | The fifth claim of P since activation is confirmed | Ace, from the end of that date |
| 48 | Regard is 50 after the events of day 20, when P becomes an Ace | Resting value 55. Regard 52 on day 40 and 55 from day 70 |
| 49 | Case 48 with Credit 80 | Resting value 47. Regard 48 on day 40 and 47 from day 50 |
| 50 | A is first listed when P is already an Ace | Regard starts at 55 |
| 51 | Decided claims: 4 rejected, then 1 confirmed | Braggart |
| 52 | Case 51, then 1 more confirmed, then another | Still Braggart, then no longer |
| 53 | A has Warmth 70, and P is Veteran, Ace, Survivor and Good Comrade | Resting value 65 |
| 54 | P becomes Hardened, A has Boldness 80, B has Boldness 20 | Resting values 55 and 47 |
| 55 | P becomes a Survivor on day 30 while A is wounded, and A is in service again on day 45 | Resting value 53 from day 45 |
| 56 | P had 4 claims confirmed before activation, and 1 after | Not an Ace |
| 57 | Case 47, then one of the five confirmations is corrected to a rejection | Not an Ace, and the resting value is 50 for the whole history |
| 58 | 50 missions of unknown type | Veteran, not Hardened |
| 59 | P is an Ace and A has Credit 71. A is wounded, so Credit becomes 68. | Resting value 47, then 55 from that date |
| 60 | A is first listed as wounded when P is already an Ace | Regard starts at 55 |
| 61 | A claim from before activation is confirmed after it | No change, and it does not count for Ace |
| 62 | The mechanic and P, Dossiers on days 0 and 10, P in service | Familiarity 30 |
| 63 | B is killed, and the mechanic's regard for B is 50 | His memory 90, his regard for P 54 |
| 64 | The career is rebuilt from its evidence | The same mechanic and adjutant, with the same names and draws |
| 65 | The Dossier later details a man with the name of the mechanic | Two separate people |

These properties must also hold:

- Reopening, replaying or importing the same evidence again changes nothing.
- Rebuilding gives the same state, whatever the import order, with the exceptions in
  [RPG Event Types and Identity Keys](rpg-events.md#evidence-records).
- No event changes Personality.
- A fictional person never appears as game data or changes it.
- Traits never change a source record, the pilot's status or a choice that the player
  already made.
- Changing only A's stress, fatigue or morale changes none of these states.
- Changing the regard of A for B does not change the regard of B for A.
- Two companions with the same name stay separate, and so do two Campaign Worlds.
- Changing only nationality, service or rank at creation changes no draw and no value,
  except the name and title of ground crew.
- A squadron member with incomplete identity owns none of these states.
- A [flight companion](rpg-encounters.md#flight-companions) is a third kind of companion, with a
  relationship only toward the pilot.
- No memory names a person, date or fact that its evidence does not contain.
- An absent row, an unknown status, mission count or date changes nothing.

## Balance check

A simulation created 100,000 companions. About 19% of the values in each dimension are
low and 19% are high. 49% of the companions show two descriptors, 36% one and 15%
none.

A second one followed one companion with middle values for 180 days in 2,000 careers
of each kind, without encounters. The pilot flies on 60% of the days. These rates are
test assumptions, not measurements of the game: per mission, a confirmed claim in 2%,
5% or 10% and a survived shoot-down in 1%, 3% or 8%; per day, the death of another
companion in 0.3%, 1% or 3%; and a shared mission on 30% of the days.

| Sector | Regard for the pilot after 60 days, median (10th to 90th percentile) | After 180 days | Familiarity after 60 days |
|---|---|---|---|
| Quiet | 50 (50 to 55) | 51 (50 to 56) | 78 (74 to 83) |
| Usual | 56 (50 to 63) | 65 (55 to 74) | 78 (73 to 83) |
| Heavy losses | 71 (60 to 75) | 75 (73 to 75) | 78 (73 to 83) |

Without encounters, a shared hard campaign makes a companion friendly but never
close, and a quiet one leaves regard near its start.

A third one gave the share of 4,000 pilots who hold each Trait. Test assumptions per
mission, for the three sectors: a hard landing in 5%, 10% or 25%; a dangerous task in 10%,
20% or 45%; a decided claim in 5%, 15% or 30%, of which 70%, 60% or 50% are confirmed.
The two Traits that depend on encounters are not included.

| Sector | Veteran | Ace | Survivor | Hardened | Braggart |
|---|---:|---:|---:|---:|---:|
| Quiet, day 60 | 0% | 1% | 3% | 0% | 0% |
| Quiet, day 180 | 100% | 33% | 64% | 1% | 3% |
| Usual, day 60 | 0% | 21% | 29% | 7% | 8% |
| Usual, day 180 | 100% | 97% | 98% | 8% | 16% |
| Heavy losses, day 60 | 0% | 63% | 95% | 78% | 31% |
| Heavy losses, day 180 | 100% | 100% | 100% | 77% | 32% |

The regard table above does not include Traits, because it was made without them.

## Open points

- The titles and names of the ground crew are in [RPG Ground Crew](rpg-ground-crew.md),
  approved on 2026-12-24. Some titles there have no source.
- No real Dossier with a killed or wounded companion was examined. The status words
  above come from the pilot's own record and from the current code, so they must be
  confirmed with real files.
- Rank order must be listed for each service before a promotion can be recognized.
- The mission count of a companion needs more real Dossiers before it is trusted.
- Which encounter choices are supportive or dismissive, and their effects, are in the
  [definition of the encounters](rpg-encounters.md), inside the limits given here.
- Slow changes of Personality and competence need their own specification. Grief has [its own](rpg-grief.md).
- The numbers need a playtest before the ruleset becomes final.
