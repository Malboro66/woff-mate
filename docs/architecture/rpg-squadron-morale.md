# RPG Squadron Morale

Status: Rules approved by the maintainer on 2027-01-01, with the [details that the proposal did not have](#details-that-the-proposal-did-not-have).
The maintainer approved all the lines and the sentences on screen on 2027-01-01, without a change. Steps 2 and 3 are programmed.

Date: 2027-01-01

Owner: maintainer

Scope: the second part of the second version of the social RPG. It defines the spirits of the squadron as a whole, what
moves them, what they do to the pilot, and three encounters. It follows the [RPG domain contract](rpg-domain-contract.md).
It authorizes no code or schema migration. All numbers are proposed game balance, not historical claims.

## What it is for

Today each man feels things alone. Three deaths in a week do not change the life of the squadron. With these rules the
Squadron screen says in words how the squadron is and why, its spirits weigh a little on the pilot, and some of the men
ask him for help or for company.

Squadron morale is not the [morale of the pilot](rpg-psychological-state.md#common-rules), and it is not the average of the companions, whose
own morale is neither shown nor used here. It is never called military cohesion, and it changes no flight, mission or record of the game.

## The value

One whole number from 0 to 100 for the squadron in which the pilot serves. It starts at 70 and returns to 70. It is a
projection of the events, can be deleted and calculated again, and has no random draw.

| Value | Word on screen |
|---|---|
| 0-34 | Shaken |
| 35-59 | Subdued |
| 60-79 | Steady |
| 80-100 | In high spirits |

The player sees the word, never the number. Class: Persistent Simulation State. Origin: Rule. The word is Derived State.

## What moves it

| Event | Evidence | Effect |
|---|---|---:|
| A companion is killed | `status_changed` | -15 |
| A companion is missing or a prisoner | `status_changed` | -8 |
| A companion or the pilot is wounded | `status_changed` | -5 |
| A missing man is known to be alive: in service, on leave, wounded or a prisoner | `status_changed` | +5 |
| A victory of the pilot is confirmed | `claim_decided` | +8 |
| The formation shot down enemy aircraft | The report says so, and the pilot has no claim in that mission | +3, once per mission |
| An answer of the player | `encounter_resolved`, encounters 21 and 25 to 27 | -5 to +6 |
| The pilot meets the [goal](rpg-personal-goals.md#what-it-does) of 30 days without a loss, or of the whole formation | `goal_ended`, since ruleset 5 | +4 |

- **Who counts:** the identified companions of the Dossier who are in the story, by the [approved rules](rpg-character-social-state.md#common-rules).
  An observer counts once he has [entered it](rpg-encounters.md#observers). It does not matter how well a man knew the pilot.
  Flight companions have no known status, and ground crew are never lost.
- **A change between two known statuses** is needed, as everywhere. A first known status has no effect.
- **A man counts once.** When he goes from one of these losses directly to a worse one, only the difference counts: 7 from
  missing or prisoner to killed, 10 from wounded to killed, 3 from wounded to missing or prisoner. Only the two statuses decide, also
  when the first loss had no effect, for example because it came before these rules. For a missing man who is alive only the +5 counts, also when he is wounded or a prisoner.
- **Any other change of status** has no effect, such as prisoner to missing, missing to retired, killed to in service, or `transferred`.
- **One victory counts once.** The report does not say whose the aircraft of the formation were. When the pilot has a claim in the
  mission, his own victory counts if it is confirmed, and the line of the formation does not.
- **Machines that did not return** do not count. The game does not say who was in them, and the Dossier may state the same loss later.

### When nothing counts

- While the pilot is a prisoner, nobody tells him anything. Events of those dates have no effect, also after he returns, and the
  days still bring the value back toward 70. As in [grief](rpg-grief.md#the-pilot), his last status of a date decides for that date.
- The same holds after his career has ended. The value is then not shown. It only matters again if a later Dossier states him back in service.
- While he is wounded or on leave, everything counts.

### Transfer of the pilot

PilotSquads dates it. On that date the value is 70, whatever else the date holds, because the spirits of the old squadron stay there. A
British squadron that only took its RAF name is the same squadron. An open offer of the group below closes when a transfer is dated
on or after the date of the offer.

## How it returns

For each campaign day the value moves toward 70 by 5% of the distance, from above or below, rounded up, so by at least 1 until it
arrives. Then the changes of the new date are added together, applied once and limited to 0 and 100, so their order never matters.

| What happened at 70 | On screen |
|---|---|
| One death | Subdued for 5 days |
| Two on one date | Subdued for 15 days |
| Three on one date | Shaken for 4 days, then Subdued until day 21 |
| One confirmed victory | Steady |
| Two on one date | In high spirits for 7 days |

## What it does to the pilot

It moves the value to which his morale [returns](rpg-psychological-state.md#recovery). For the step from one day to the next, the word at the end of the
first of the two decides.

| Squadron | His morale returns to |
|---|---:|
| Shaken | 65 |
| Subdued | 70 |
| Steady | 75 |
| In high spirits | 80 |

- **During a grief** only the larger of the two weights counts: 10 or 5 for the squadron, or what remains of the
  [grief](rpg-grief.md#what-it-changes-in-the-pilot). They never add up, because the same death is often behind both. A squadron in high spirits
  does not lift a pilot who mourns.
- **Leave:** the second step of a day on leave does not lower morale while the squadron is Shaken or Subdued, as already
  during a grief.
- **Wounded:** his morale does not move, as today.
- Fatigue and stress do not change, and neither do the companions.

## Three encounters

They form a new group, **The squadron**, placed after Grief and before "A new comrade". The approved rules for offers,
answers, draws and repetition apply, with these additions:

- The word used is the one at the end of the date considered.
- For encounter 26, the days are counted from the first date, after the last one at Steady or better, on which the value was below 60. More than 5 must have passed.
- They leave no memory, so none comes back in "What you said".
- An open offer stays when the word changes, like the others, except that of encounter 27. It closes when
  a companion is known to have been killed on or after the date of the offer, by a change from another known status. A death dated before the offer does not close it.
  For the same reason it is not offered on the date of such a death.
- As with every offer, one that closed never opens again, also if the evidence is corrected.

S, N and D, and the marks E and B, have the [approved meaning](rpg-encounters.md#condition-closes-answers). The openings
were in the proposal. The maintainer approved all the lines on 2027-01-01.

**25. A few words at dinner.** The squadron is Shaken. With: the adjutant.
"They hardly speak at dinner now. A few words from you might do more than any order of mine."

| Answer | Class | Regard | Pilot | Squadron | Marks |
|---|---|---:|---|---:|---|
| "I will speak to them tonight." | S | +5 | F +3 | +6 | B |
| "Give them time. It is not words they need." | N | 0 | | 0 | |
| "That is your work, not mine." | D | -4 | | -3 | |

Exception: with low Sociability, the second answer is +3.

**26. Nobody whistles.** The squadron is Subdued, and has not been Steady or better for more than 5 campaign days. With: the mechanic.
"Nobody whistles in the hangar any more. I never thought I would miss it."

| Answer | Class | Regard | Pilot | Squadron | Marks |
|---|---|---:|---|---:|---|
| "Then I will stay a while. Tell them to come over." | S | +6 | F +3 | +4 | E |
| "It will come back." | N | +1 | | 0 | |
| "They are here to work, not to whistle." | D | -5 | | -2 | |

Exception: with high Discipline, the third answer is -1.

**27. The gramophone.** The squadron is in high spirits, and the pilot is not mourning. With: a flier who is not mourning.
"Somebody has found a gramophone, and nobody is asking where. Are you coming?"

| Answer | Class | Regard | Pilot | Squadron | Marks |
|---|---|---:|---|---:|---|
| "Of course. Bed can wait." | S | +5 | F +8 | +3 | E |
| "Enjoy it. I am going to bed." | N | 0 | | 0 | |
| "Turn it off. That is enough for tonight." | D | -6 | | -5 | |

Exception: with high Discipline, the third answer is 0.

**21. A few words.** The first answer of the approved [farewell](rpg-grief.md#the-four-encounters) also gives the squadron +4, unless a transfer of the pilot is dated
on the date of the death or after it, up to the answer. The 4 is always stored, and the transfer is checked each time the value is calculated. Its lines and its other effects stay as they are.
A transfer dated up to the move to these rules is not an event, so it does not take the 4 away.

### Second openings and replies

| # | Second opening | Reply to answer 1 | Reply to answer 2 | Reply to answer 3 | When it meets his character |
|---:|---|---|---|---|---|
| 25 | "They are quiet at dinner. I have asked you before, and I am asking again." | "Thank you. I will see that they are all there." | "Perhaps. I had hoped for something quicker." | "Then I will do it, as well as I can." | 2: "I think so too. Let them be quiet." |
| 26 | "It is very quiet in the hangar. You could hear a spanner drop." | "They will like that. So will I." | "I hope so. It is a long day without it." | "They work. That was not what I meant." | 3: "True enough. The work comes first." |
| 27 | "The gramophone is out again. They sent me to fetch you." | "Good. I will keep you a chair." | "Sleep well, if you can with this noise." | "As you wish. I will tell them." | 3: "You are right. It is late enough." |

## On screen

Approved by the maintainer on 2027-01-01, in words and without a number:

| Place | Text |
|---|---|
| Squadron, a card on ruled paper | `The squadron is shaken.`, `The squadron is subdued.`, `The squadron is steady.` or `The squadron is in high spirits.`, then at most three causes |
| `Since your last flight` | The same sentence when the word changed |
| Operations and the Pilot Dossier, below the scale of the spirits, when it moves his resting value and he is neither mourning nor wounded | `The spirits of the squadron weigh on you.` or `The spirits of the squadron lift you.` |

- The causes go in the direction of the word: what lowered the value for Shaken and Subdued, and what raised it for high spirits. Steady shows
  none. They are those since the value was last at 70 or on the other side of it, the largest first and then the latest. A man of the Dossier is named,
  once: with his last status, or not at all when he was missing and was found alive. A man who came back from captivity
  or a wound stays, because the sentence has its date and is still true.
- The causes use the [sentences](../ui/rpg-story-screens.md#10-sentences) of the condition, and four new ones: `{name} was missing by {date}.`,
  `{name} had been captured by {date}.`, `{name} had been wounded by {date}.` and `Your formation reported a victory on {date}.`
- After a transfer since the last flight, `Since your last flight` does not compare the two squadrons.
- The card is absent while the pilot is a prisoner and after his career has ended.
- It carries the line `Part of the WoFF Mate story, not a game record.`
- The card that offers the new rules to a story in progress says: `From now on, the squadron has spirits of its own. Losses
  lower them, victories raise them, and some of what you say to the men counts too.`

## Events and rules in use

- It is ruleset 4. A new story uses it from its activation. An active one receives it only when the player accepts the
  move, by a `rules_changed` with the number 4. Its value is 70 on that date, and only what is dated later counts, with one
  exception: an answer given after the move counts even if the campaign date is still the same. A story of an older ruleset
  that moves to 4 also receives what came between, such as grief, on the same terms.
- A new event type, `squadron_changed`, states the transfer of the pilot. Its key is the pilot and the date, and its evidence is the record of
  PilotSquads that names another squadron. There is one for each date, without a time of day, also if that file states a time. With several records of
  one date, the last one is compared with the squadron before that date, and if it is the same there is no event. On its date it comes after
  `status_changed` and before `trait_changed`. It exists only after the date on which ruleset 4 applies.
- `encounter_resolved` also keeps what the answer gives the squadron, for the encounters of this document. An answer given before the
  move has no such amount and gives nothing.
- The formation needs no new fact. `mission_flown` already states enemy contact as probable when the report says that the formation shot down aircraft
  and no claim is linked to the mission.
- The database schema does not change.

## Details that the proposal did not have

The maintainer approved these with the document:

1. The formation counts only in a mission without a claim of the pilot.
2. A wounded man who is then killed, missing or captured counts only the difference, like the missing man of the proposal.
3. While the pilot is a prisoner, nothing that happens in the squadron counts.
4. On leave, rest does not lower his morale faster while the squadron is Shaken or Subdued.
5. The third, neutral answer of each encounter, the marks, the regard, and the tiredness of each answer, where the proposal gave no number.
6. Nobody asks a mourning pilot to celebrate, and the invitation closes when a companion is killed.
7. The group comes after Grief, before the four groups that follow it.

## What this changes in the approved rules

The approved documents have these changes.

| Approved today | With this document |
|---|---|
| Squadron morale is listed in the contract and not defined | This document |
| The morale of the pilot returns to 75 less the largest remaining grief | To 75 less the larger of that grief and the weight of the squadron, or to 80 |
| The second step of a day on leave does not lower morale during a grief | Also while the squadron is Shaken or Subdued |
| Six groups and twenty-four encounters | Seven groups and twenty-seven encounters |
| An offer closes by the general rules | That of encounter 27 also by a death, and the whole group by a transfer |
| `encounter_resolved` keeps the effects on people and on the pilot | And what the answer gives the squadron |
| Encounter 21 changes the grief, the regard and the pilot | Its first answer also changes the squadron |
| Fourteen event types | `squadron_changed` is the fifteenth |

## Balance check

A simulation of 800 invented careers of 120 campaign days for each sector, without answers, wounds, missing men or leave. The rates are
assumptions, not measurements of the game. The pilot flies on 60% of the days. On a day with a flight, a victory of his is confirmed with a chance of 1 in 25, 12 and 8 in the three
sectors, and the formation counts with a chance of 5%, 10% and 20%.

| Sector | Deaths assumed | Shaken | Subdued | Steady | In high spirits | Careers that are ever Shaken |
|---|---|---:|---:|---:|---:|---:|
| Calm | One in 60 days | 0% | 7% | 91% | 2% | 0% |
| Usual | One in 20 days | 0% | 19% | 75% | 5% | 11% |
| Hard | One in 7 days | 11% | 48% | 39% | 2% | 83% |

A simpler simulation of the morale of the pilot, with the same rates and a third of the dead each an acquaintance, a comrade and a friend, compares the
days at Low or Broken: 1% with grief alone and with both in the usual sector, and 11% and 12% in the hard one. Because the two weights
do not add up, the squadron adds little to what grief already does.

**Limit:** the effect depends on how many men the Dossier details. In some careers they are about twenty, and in others
only one. With one, the squadron hardly feels a loss.

## Evaluation cases

Unless stated, the squadron is at 70, the pilot is Active, starts at morale 75 and flies nothing, the events are on day 0, and the dead men were
acquaintances of the pilot. The numbers were calculated from the rules above.

| # | Given | Event | Expected |
|---:|---|---|---|
| 1 | | A companion is killed | 55 on day 0, 59 on day 4, 60 and Steady on day 5, 70 on day 15 |
| 2 | | Two are killed | 40 on day 0, 50 on day 5, 59 on day 14, Steady on day 15 |
| 3 | | Three are killed | 25 on day 0, 33 on day 3, 35 and Subdued on day 4, Steady on day 21 |
| 4 | | Five are killed | 0, never below. 4 on day 1 |
| 5 | | A companion is missing | 62 on day 0 |
| 6 | Case 5 | Day 9 states his death | 63 on day 9, from 70, because only 7 more count |
| 7 | Case 5 | Day 9 states him a prisoner | 75 on day 9, and 74 on day 10 |
| 8 | Case 5 | Day 9 states him wounded | 75 on day 9. The wound does not count besides. |
| 9 | | A companion is wounded, and killed on day 2 | 65 on day 0, 57 on day 2 |
| 10 | | The pilot is wounded | 65 on day 0 |
| 11 | | A victory of the pilot is confirmed | 78 on day 0, Steady |
| 12 | | Two are confirmed | 86 on day 0, 80 on day 6, 79 and Steady on day 7 |
| 13 | | The report says that the formation shot down three, and the pilot has no claim | 73 |
| 14 | | The same report, and the pilot has one claim without a decision | 70 |
| 15 | | The report says that two machines did not return | 70 |
| 16 | | A first known status of killed | 70 |
| 17 | | One is killed and one victory is confirmed on the same date, in any order | 63 |
| 18 | Case 3 | The first answer of encounter 25 on day 2 | 37 and Subdued on day 2, Steady on day 18 |
| 19 | Case 2 | PilotSquads states a transfer on day 3 | 70 on day 3 |
| 20 | Case 2 | The squadron only takes its RAF name on day 3 | 46 on day 3 |
| 21 | The pilot is a prisoner | A companion is killed | No effect, also after the pilot returns |
| 22 | The pilot is on leave | A companion is killed | 55 on day 0 |
| 23 | Case 1 | The morale of the pilot | 67 on day 0, 70 on days 3 to 5, 75 on day 10 |
| 24 | Case 1, but he was a friend | The morale of the pilot | As with [grief](rpg-grief.md#evaluation-cases) alone: 65 on day 1, 60 on day 6, 75 on day 21 |
| 25 | Case 2 | The morale of the pilot | 59 on day 0, 70 on days 10 to 15, 75 on day 20 |
| 26 | Case 12, with the approved +3 of each confirmation | The morale of the pilot | 81 on day 0, 80 on days 1 to 7, 75 on day 12 |
| 27 | The squadron at 86, the pilot at 75, and 1 remains of a grief | The next two days | His morale is 74 on day 1 and 75 on day 2, on its way to 80 |
| 28 | Case 1 | A date with a mission on day 5 | Encounter 26 is not a candidate, because the squadron is Steady |
| 29 | Case 2 | A date with a mission on day 5, and one on day 6 | Encounter 26 is a candidate on day 6, not on day 5 |
| 30 | Case 12, and an open offer of encounter 27 | A companion is killed on day 2 | The offer closes |
| 31 | A story of ruleset 3 with a death on day 0 | The player accepts ruleset 4 on day 2 | 70 on day 2, and no morale of a past day changes |
| 32 | An offer of encounter 21 | The first answer on day 2 of case 1 | 61 and Steady on day 2 |
| 33 | Case 1 | The Dossier of day 0 is corrected, and he is in service | 70 on every day |
| 34 | A companion in service | Two Dossiers of day 0 state him missing and killed, the second with more missions of the pilot | 55. The approved rule for Dossiers of one date leaves only the second. |
| 35 | Case 31 | On the same date, after the move, the first answer of encounter 21 | 74 on day 2 |
| 36 | A man who was missing before the move | A later Dossier states his death | 63, because only 7 count |
| 37 | | PilotSquads states two transfers on day 0, the second back to the old squadron | No event, and no change |
| 38 | Case 32 | PilotSquads is read later and states a transfer on day 1 | 70 on day 2. The answer gives the squadron nothing |
| 39 | An open offer of encounter 27 from day 3 | A Dossier read later states a death on day 2 | The offer stays open |

These properties must also hold:

- Advancing 3 days and then 4 equals advancing 7.
- The same evidence in any order gives the same value, and importing it again changes nothing.
- Until something in this document happens after the move, the pilot has the same numbers as in ruleset 3.
- The value of one career never changes that of another.
- No text states a number, or blames a man for a loss.

## Steps

Each is a draft pull request and needs the maintainer's authorization to enter `main`:

1. This document.
2. The calculation, with the cases above, `squadron_changed` and the new ruleset. No screen changes.
3. The card, the sentences and the three encounters on screen, after his review of all the lines.

[Product Gate C](../engineering/product-gate-c-decision.md) approved the RPG without this part. After a new check of
steps 2 and 3, the maintainer [approved them too](../engineering/product-gate-c-decision.md#squadron-morale-check-of-2027-01-02) on 2027-01-02.

## Open points

1. The real files have not yet shown a transfer of the pilot, or a companion who is missing, a prisoner or wounded.
2. Victories of the companions: the application does not store them as dated facts.
3. Command and replacements: the game does not say who leads well, and the arrival of a man does not prove that he replaces another.
4. The deaths of historical aces come from the history of the war, not from the campaign, so they do not count.
5. How often the group is offered: in 12 invented careers of 90 days for each sector, with 20 companions and no answers,
   0.5 times in the usual sector and 2.0 in the hard one, of 20 and 23 offers in a career. "What happened" and Grief come first.
   The playtest decides whether that is enough.
