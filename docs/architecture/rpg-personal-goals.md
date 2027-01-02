# RPG Personal Goals

Status: Rules approved by the maintainer on 2027-01-02, with the [details that the proposal did not have](#details-that-the-proposal-did-not-have). The calculation of step 2 is programmed, in `woff/rpg_goals.py`. The card and the sentences of step 3 are programmed too. All the lines and sentences are drafts until he reviews them.

Date: 2027-01-02

Owner: maintainer

Scope: the third part of the second version of the social RPG. It defines the goals that the player can set for the career pilot,
how the evidence of the game decides them, what they do to the pilot and the squadron, and three encounters. It follows the
[RPG domain contract](rpg-domain-contract.md). It authorizes no code or schema migration. All numbers are proposed game balance, not historical claims.

## What it is for

[Grief](rpg-grief.md) and [squadron morale](rpg-squadron-morale.md) react to what the war does. Until now the player only chooses answers in
conversations. With these rules he decides what his pilot wants, sees how far he is, and hears from his companions when it is over.

A goal is a choice of the player, never an opinion of the pilot, an order or a record of the game. It changes no flight, mission or record.
It is not a [Trait](rpg-character-social-state.md#pilot-traits): a Trait is earned without being chosen, and no goal gives or removes one.

## Choosing

- There is **one goal at a time**, chosen on a card in the Pilot Dossier. The card shows only the goals that are possible at that moment.
- **The date of the choice** is the latest known campaign date. Pending files are read first. Only evidence dated after it counts, for
  the same reason as [at activation](rpg-events.md#what-counts-from-activation).
- **The last day** is the date of the choice plus the term. Each day on which the pilot is wounded or on leave adds one day. The
  status at the start of a day decides, as in [recovery](rpg-psychological-state.md#recovery).
- **Changing his mind:** on the date of the choice itself, giving the goal up costs nothing, and he may choose again.
- **Repeating:** a goal returns to the card 30 campaign days after it ended. Each line of the table below is a goal of its own. One given up
  on the date of its choice does not wait.
- No goal can be chosen while the pilot is wounded, on leave or a prisoner, or after his career has ended.

## The goals

| Goal | Term | Size | Met when |
|---|---:|---|---|
| One confirmed victory | 30 days | Within reach | 1 claim is confirmed |
| Three confirmed victories | 60 days | Demanding | 3 are |
| Five confirmed victories | 90 days | Demanding | 5 are |
| A medal | 90 days | Demanding | A Dossier states a medal that none stated up to the date of the choice |
| A promotion | 90 days | Demanding | `rank_changed` is a promotion |
| No companion lost, 15 days | 15 days | Within reach | Every man of the goal is known to be alive at the end |
| No companion lost, 30 days | 30 days | Demanding | The same |
| His own machine home | 45 days | Within reach | 10 flying days in a row |
| The whole formation home | 45 days | Demanding | 10 flying days in a row |

### Victories

- The date of the **mission** must be after the choice and not after the last day. The decision may be dated up to 30 days after the last day.
- The goal is met on the date of the `claim_decided` that completes the number.

### Medal and promotion

- The game dates neither well, so the date is that of the Dossier that first states it. The first Dossier on or after the last day that states his rank, or
  his medals, still counts, up to 30 days after it, because what it states may have happened before.
- The medal is any one. The game does not tell the application what is missing for a given one.
- A promotion follows the [rank order](rpg-rank-order.md). The goal is not offered when the rank is unknown, or when no list of his nation
  has a higher one. If his rank changes to one that cannot be compared, as from the RNAS to the RAF, the goal closes without effect.

### Companions

- **Who counts** is the same as for [squadron morale](rpg-squadron-morale.md#what-moves-it). The goal keeps the men in service on the date of the
  choice, and is offered only if there are at least three. Who arrives later does not count.
- **A man is lost** when `status_changed` takes him to killed, missing or prisoner. The goal then closes without effect, also if he is
  found alive later. A wound is not a loss. `retired` and `transferred` are neither a loss nor a proof of life.
- **Met** when, for each man, a Dossier dated on or after the last day states him in service, on leave or wounded. The date is that of the
  Dossier that completes them. Once a man is proved alive in this way, a later loss of his does not count.
- A man who is no longer in the Dossier proves nothing. He is neither alive nor lost.

### Flying days in a row

Each date with a mission is good, bad or silent. A good one adds 1, a bad one returns the count to 0, and a silent one does nothing.

| | Good | Bad |
|---|---|---|
| His own machine | The report says that he landed at the home field | Shot down, crash landing or forced landing |
| The whole formation | At least two machines took off, and as many landed safely | Fewer landed safely than took off |

- These are silent for both goals, whatever the table says: a mission that `Never Got Going`, and, for the formation, one of a single machine. So is anything else, as wording that is not recognized or a missing count.
- A date with several missions is bad if one is bad, and otherwise good if one is good.
- Test Flight and Free Flight are ignored, as [quiet tasks](rpg-psychological-state.md#deductions). A date with only these is not even silent.
- The goal of the formation is offered only after a report of this story stated both counts. It never says that a man was lost, because a machine may have landed elsewhere.

## How a goal ends

| End | When |
|---|---|
| **Met** | The condition is complete |
| **Missed** | The term is over, and the evidence shows that the condition was not met |
| **Given up** | The player says so, after the date of the choice |
| **Closed** | Without effect, in the cases below |

**A goal is never missed for lack of a record.** When the last day has passed, a goal that is not met:

| Goal | Waits, for at most 30 days after the last day | If nothing came, it closes. Otherwise it is missed |
|---|---|---|
| Victories | While the claims without a decision, or whose mission is unknown or in doubt, of dates in the term, could still complete the number | The same claims are still undecided |
| Medal, promotion | Until a Dossier dated on or after the last day states his medals, even if none, or his rank | There was none |
| Companions | Until every man is known to be alive | One is still unknown. This goal is never missed. |
| In a row | It does not wait | It closes if the silent dates, counted as good, would have completed ten in a row |

It is missed on the first known campaign date after the last day, on which the wait is over. For a medal or a promotion it is the date of that Dossier, which may be the last day itself.
A goal that waited in vain closes on the first known campaign date more than 30 days after the last day. That limit holds: what is dated after it changes nothing.
One that does not wait closes on the first known campaign date after the last day.

**The first end by date is the only one.** On one date, any closing comes first, then met, then missed, then given up. Only the closing by a newer choice comes after all of them. So if a late file shows that
a goal was met before the player gave it up, it was met, and giving it up has no effect. The player may also give up a goal that waits.

**A goal also closes:**

- when the pilot is a prisoner or his career ends. His last status of a date decides, as in [grief](rpg-grief.md#the-pilot);
- for the companions and the formation, when PilotSquads dates a [transfer](rpg-squadron-morale.md#transfer-of-the-pilot). A British squadron that only
  took its RAF name is no transfer. The other goals go on;
- when corrected evidence reopens an earlier goal after the player chose another: if it then has no other end up to the date of the newer choice, it closes on that date.

## What it does

| End | Morale of the pilot | Squadron |
|---|---|---|
| Met, within reach | +5 | 0 |
| Met, demanding | +10, and he is **lifted** | +4 for the companions and the formation, otherwise 0 |
| Missed or given up, within reach | -3 | 0 |
| Missed or given up, demanding | -8 | 0 |
| Closed | 0 | 0 |

- **Lifted:** for the 10 daily steps from the date of the end, his morale returns to 85 instead of [75](rpg-psychological-state.md#recovery). A new lift starts the 10 again and does not add to the first.
- **With the squadron:** in high spirits it adds nothing to a lift, because only the larger counts. Shaken or Subdued, its 10 or 5 is taken from the 85,
  and the second step of a day on leave still [does not lower](rpg-squadron-morale.md#what-it-does-to-the-pilot) his morale.
- **With grief:** while he mourns, the lift has no effect, and its days go on. The +10 itself stays.
- **Wounded:** his morale does not return to anything, as today.
- **Nothing counts twice.** A confirmed victory already raises the pilot and the squadron, so the goal gives the squadron nothing more. A loss
  already weighs on both, so it only closes the goal.
- **Giving up costs what missing costs.** If it cost less, one would always give up on the eve of the last day.
- Fatigue, stress and the companions do not change, except by the encounters.

From morale 75 with a steady squadron, a demanding goal shows `High` on 11 dates. Missing one leaves him `Steady`, at 67.

## Three encounters

They form a new group, **Your goal**, after [The squadron](rpg-squadron-morale.md#three-encounters) and before "A new comrade". The approved rules for offers, answers,
draws and repetition apply, with these additions:

- Encounters 28 and 29 serve each end once, and wait up to 14 campaign days, like "What happened".
- None is offered while the pilot mourns. They leave no memory.
- An offer of encounter 30 closes when its goal ends, or its last day has passed.
- A goal that closed or was given up brings nobody.

S, N and D, and the marks E and B, have the [approved meaning](rpg-encounters.md#condition-closes-answers). The openings were in the proposal. All the lines
are drafts until the maintainer reviews them in step 3.

**28. So you did it.** A goal was met. With: a flier who is not mourning, or the mechanic if there is none.
"So you did it. We had begun to wonder if you would."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I did not do it alone." | S | +5 | | |
| "So had I." | N | +1 | m +2 | |
| "You should have known better." | D | -5 | | |

Exception: with high Credit, the third answer is 0.

**29. A hard thing.** A goal was missed. With: the mechanic.
"You set yourself a hard thing. Nobody here thinks less of you."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "That is good to hear. Thank you." | S | +5 | m +3 | B |
| "I do, a little." | N | +1 | | |
| "Nobody here was asked." | D | -5 | | |

Exception: with high Discipline, the second answer is +3.

**30. Worth the trouble.** At least half of the days from the choice to the last day have passed, the last day has not, and the goal is open. Once for each goal. With: the adjutant.
"I hear you have set yourself something. Is it still worth the trouble?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "It is. Ask me again when you like." | S | +5 | m +3 | B |
| "I will tell you when it is over." | N | 0 | | |
| "That is my affair." | D | -5 | | |

Exception: with low Sociability, the second answer is +3.

### Second openings and replies

| # | Second opening | Reply to answer 1 | Reply to answer 2 | Reply to answer 3 | When it meets his character |
|---:|---|---|---|---|---|
| 28 | "You have done what you set out to do. Again." | "No. But it was you who wanted it." | "Then we were both wrong. I am glad of it." | "Perhaps. I will say nothing next time." | 3: "I should have. I would say the same in your place." |
| 29 | "It did not come off. That happens to better plans than ours." | "It is only the truth." | "Then you are the only one." | "No. I said it all the same." | 2: "Good. Then you will go about it better next time." |
| 30 | "You have that look again. Are you still set on it?" | "I will. I like to see a thing finished." | "As you wish. I shall wait." | "So it is. I have papers enough of my own." | 2: "That suits me. Tell me then." |

## On screen

Drafts until the maintainer reviews them. Counts and dates of real flights are allowed, and no amount of morale is shown.

| Place | Text |
|---|---|
| Pilot Dossier, a card on ruled paper, without a goal | `What do you want to do?`, then each possible goal with `Last day: {date}`, of which he marks one, and `Set this goal` |
| The same card, with a goal | `What you have set yourself`, the goal and its last day, the progress, and `Give it up` |
| With either of them, for a goal of the companions | `These men count: {names}.` In the list, only while that goal is marked |
| Below `Give it up`, before it is confirmed | On the date of the choice, `You have only just chosen it. You may choose again.` Later, `This will weigh on you as if you had missed it.` Then `Give it up` and `Keep it` |
| Progress of victories | `None so far.`, `One so far.`, and `One claim is still waiting.` or `{Two} claims are still waiting.`, up to `More than ten claims are still waiting.` |
| Progress of flying days | `None so far.`, `One flying day so far.` or `Six flying days in a row.` |
| Progress of the companions | `Nobody lost so far.` A medal and a promotion have no progress |
| While it waits after the last day | `The last day has passed. The records are not complete yet.` |
| `Since your last flight` | `You did what you set out to do.`, or `You did not do what you set out to do.`, and the goal below it |
| As a cause below the spirits | `You met your goal on {date}.`, `You missed your goal on {date}.` or `You gave up your goal on {date}.` |
| When it closed | The goal and `This goal was closed. It does not count against you.`, until the next choice |
| The choice was not kept | `Your goal was not set. Your records were not changed.` or `Your goal was not given up. Your records were not changed.` |
| The card that offers the new rules | `From now on, you can set your pilot a goal. What comes of it counts for his spirits.` |

- The goals read `One confirmed victory`, `Three confirmed victories`, `Five confirmed victories`, `A medal`, `A promotion`, `No companion lost for 15 days`,
  `No companion lost for 30 days`, `Home in your own machine, ten flying days in a row` and `Every machine home, ten flying days in a row`.
- When no goal can be set, as while he is wounded or on leave, the card is absent, or only tells of the goal that closed.
- The card carries the line `Part of the WoFF Mate story, not a game record.`
- `woff_desktop.py`, which only reads, shows an open goal without buttons, and nothing else of this card. After the career has ended the card is absent.

## Events and rules in use

- It is ruleset 5. A new story uses it from its activation. An active one receives it only by the `rules_changed` that the player accepts, and until then has no goals.
  A story of an older ruleset also receives what came between, on the terms of those documents.

| New event type | Key after the world and type | Origin | Payload |
|---|---|---|---|
| `goal_set` | Pilot, date, number of the choice on that date | Player choice | The goal, its term, and the men of the companions' goal |
| `goal_given_up` | The key of `goal_set` | Player choice | None |
| `medal_received` | Pilot, name of the medal | WoFF, from the Dossier records | The name |
| `goal_ended` | The key of `goal_set` | Rule | Met, missed or closed, why, and the events or evidence records that decided it |

- `goal_ended` is calculated and compared like `trait_changed`, but from the events and the evidence records together: a Dossier that repeats a status
  gives no event, and only the mission record has the landings. So it is recalculated with each import, and so late evidence corrects it by a revision.
  A goal once missed can then be met, and the morale of the past is rebuilt. An answer that the player gave stays.
- `goal_set` and `goal_given_up`, like an answer, are never withdrawn by evidence.
- **Order on one date:** `medal_received` comes after `rank_changed`. `goal_given_up`, `goal_ended` and `goal_set`, in this order, come after `trait_changed` and before `rules_changed`.
  A `goal_given_up` names its `goal_set` by the key, so it also cancels one of the same date. A goal chosen after the move to ruleset 5, still on the date of the move, is valid.
- The last day is not stored. It is calculated from the term and the statuses.
- **Evidence:** the dated Dossier record keeps the medals since [schema 3.23](../database-migrations.md#schema-323-medals-in-the-dossier-history). The counts of the
  formation and the landing at home are already in the mission record, and `mission_flown` does not change.
- A medal stated by the first record that keeps medals is known, not new. So a goal of a medal is offered only after there is such a record.

## Details that the proposal did not have

The maintainer approved these with the document:

1. On the date of the choice, giving up is free, and he may choose again.
2. A claim that is still undecided 30 days after the last day closes the goal without effect, if it could have decided it.
3. The first Dossier on or after the last day still counts for a medal or a promotion.
4. The companions' goal follows the men of the date of the choice. Who arrives later does not count, and a wound is not a loss.
5. A date with several missions counts once, and a bad mission decides it.
6. The +10 stays during a grief. Only the longer effect is lost.
7. A goal that is given up brings no encounter, and none is offered to a mourning pilot.
8. The first end by date is the only one, and a late file can turn a goal given up into one that was met.
9. Test flights are ignored, and a goal in a row closes without effect only if the silent dates could have completed it.
10. The answers of the encounters, with their regard, marks and morale.

## What this changes in the approved rules

The approved documents have these changes.

| Approved today | With this document |
|---|---|
| Goals are listed in the contract and not defined | This document. Goals of the companions stay undefined |
| The morale of the pilot returns to 75 less the larger of grief and squadron, or to 80 | Also to 85, less the weight of the squadron, while he is lifted and does not mourn |
| What moves the morale of the pilot | Also a goal that is met, missed or given up |
| The player chooses only answers | And goals |
| What moves the squadron | Also two demanding goals, +4 |
| Seven groups and twenty-seven encounters | Eight groups and thirty encounters |
| Fifteen event types | Nineteen |
| `trait_changed` comes after all the others except `encounter_considered` | `goal_given_up`, `goal_ended` and `goal_set` come after it |
| When an open offer closes | That of encounter 30 also closes when its goal ends, or its last day has passed |
| The Dossier record keeps mission count, status and rank | And the medals of the pilot |

## Balance check

A simulation of 4,000 attempts at each goal in each sector. The rates are assumptions, not measurements of the game. The pilot flies on 60% of the days, once. A victory is
confirmed on 1 in 25, 12 and 8 of his flying days in the three sectors. A companion is lost every 60, 20 and 7 days. His own landing is bad in 3%, 7% and 12% of the
flights, and that of the formation in 5%, 10% and 20%. Every report states what is needed.

| Goal | Calm | Usual | Hard |
|---|---:|---:|---:|
| One victory | 52% | 79% | 91% |
| Three victories | 17% | 58% | 83% |
| Five victories | 7% | 47% | 83% |
| No companion lost, 15 days | 77% | 46% | 10% |
| No companion lost, 30 days | 60% | 21% | 1% |
| His own machine home | 99% | 90% | 77% |
| The whole formation home | 96% | 83% | 45% |

There is no basis to estimate a medal or a promotion. If only half of the reports state the counts, the formation goal falls from 83% to 46% in the usual sector.

## Evaluation cases

Unless stated, the goal is chosen on day 0, the pilot is in service at morale 75, the squadron is steady at 70, nobody mourns, and only the effect of the goal counts. The
numbers were calculated from the rules above and the functions in `woff/rpg_condition.py`.

| # | Given | Event | Expected |
|---:|---|---|---|
| 1 | One victory | A claim of day 10 is confirmed on day 12 | Met on day 12 |
| 2 | One victory | A claim of day 0 is confirmed on day 3 | Nothing. The mission is not after the choice |
| 3 | One victory | A claim of day 30 is confirmed on day 41 | Met on day 41 |
| 4 | One victory | A claim of day 31 is confirmed on day 31 | Missed on day 31 |
| 5 | One victory, and a claim of day 20 without a decision | Campaign dates up to day 60 | It waits |
| 6 | Case 5 | Campaign date 61 | Closed, without effect |
| 7 | Case 5 | The claim is rejected on day 40 | Missed on day 40 |
| 8 | Three victories, one confirmed, and one claim without a decision | Campaign date 61 | Missed on day 61, because two would not be enough |
| 9 | One victory | The pilot is wounded from day 5 to day 15 | The last day is day 40 |
| 10 | A medal | The Dossier of day 92 is the first after day 89, and states a new one | Met on day 92 |
| 11 | A medal | The Dossier of day 92 states none | Missed on day 92 |
| 12 | A medal | The Dossier of day 5 states only the one that that of day 0 stated | Nothing |
| 13 | A promotion | The rank goes from Flight Lieutenant to Captain | Closed, without effect |
| 14 | A promotion | The rank goes to a lower one of the same list | Nothing |
| 15 | No companion lost in 15 days, three men | The Dossier of day 16 states the three in service | Met on day 16 |
| 16 | The same | That Dossier states two, and the third is in none up to day 46 | It waits until day 45, and closes on day 46 |
| 17 | The same | One is killed on day 9 | Closed on day 9. Only the approved effects of a death |
| 18 | The same | One is wounded on day 9, and all are alive on day 15 | Met on day 15 |
| 19 | The same | A man who arrived on day 3 is killed on day 9 | The goal goes on |
| 20 | Two men in the Dossier | The card | The companions' goals are not offered |
| 21 | His own machine, 9 good dates | A forced landing | The count is 0, and the goal goes on |
| 22 | The same | `Never Got Going`, then a good date | Met on the second |
| 23 | The same | A date with a good mission and a crash landing | The count is 0 |
| 24 | His own machine | Ten test flights, and campaign date 46 | Missed on day 46. They are ignored, not silent |
| 25 | His own machine, 6 good dates and no silent one | Campaign date 46 | Missed on day 46 |
| 26 | His own machine, 6 good and 4 silent dates | Campaign date 46 | Closed, without effect |
| 27 | The whole formation | Three took off and three landed safely | 1 |
| 28 | The whole formation | One took off and one landed safely | Silent |
| 29 | No report of the story stated both counts | The card | The formation goal is not offered |
| 30 | | A goal within reach is met | 80 on day 0, 75 from day 5 |
| 31 | | A demanding one is met | 85 on days 0 to 10, 84 on day 11, 75 on day 20 |
| 32 | Case 31, by a victory, with its approved +3 | | 88 on day 0, 85 on days 3 to 10 |
| 33 | | A demanding one is missed | 67 on day 0, 75 on day 8 |
| 34 | | One within reach is missed | 72 on day 0, 75 on day 3 |
| 35 | The squadron at 86 | A demanding one is met | As case 31 |
| 36 | A man who was an acquaintance is killed on day 0 | A demanding goal is met on the same date | 77 on day 0, 80 on day 3, 85 on day 10, 75 on day 20 |
| 37 | A friend is killed on day 0, a grief of 20 | A demanding goal is met on day 3 | 73 on day 3, 64 on day 10, and then as without the goal |
| 38 | | The pilot gives up a demanding goal on day 1 | 67 on day 1 |
| 39 | | He gives it up on day 0 and chooses another | No effect. The second one counts |
| 40 | | He is a prisoner on day 9, and a claim is confirmed on day 9 | Closed, without effect |
| 41 | The companions' goal, 30 days | PilotSquads states a transfer on day 9 | Closed, without effect |
| 42 | Three victories | The same | The goal goes on |
| 43 | The companions' goal, 30 days | It is met | The squadron goes from 70 to 74 |
| 44 | Case 4, and a late PilotClaims | It states a claim of day 30, confirmed on day 33 | `goal_ended` revision 2: met. The state is as if it had been known |
| 45 | One victory met on day 12 | The card on days 13 and 42 | That goal is absent on day 13 and offered on day 42 |
| 46 | A goal of 30 days, and an open offer of encounter 30 | The goal is met | The offer closes |
| 47 | A medal | The first Dossier after day 89 is that of day 125, and states a new one | Closed on day 125, because day 120 was the limit |
| 48 | A medal | The Dossier of day 92 does not state the medals, and that of day 95 states none new | Missed on day 95 |
| 49 | One victory, given up on day 20 | A late file states a confirmation of day 12 | Met on day 12. Only the effect of meeting it |
| 50 | The whole formation, 9 good dates | The tenth, on the date of a transfer | Closed, without effect |
| 51 | Case 16, but only up to the Dossier of day 16 | The Dossier of day 20 states one of the two killed, and the third in service | Met on day 20 |
| 52 | A lifted pilot at 88 on leave, with the squadron Subdued | One day | 87 |
| 53 | The player accepts ruleset 5 on day 0 and chooses on day 0 | | The goal is valid |
| 54 | The companions' goal, 30 days, given up on day 9 | A Dossier of day 9, read later, states one of the men killed | Closed on day 9, without effect |
| 55 | One victory, missed on day 31, and another goal chosen on day 31 | A late file shows that the first was met on day 31 | The first is met on day 31, and the second goes on |
| 56 | One victory, missed on day 31, and another goal chosen on day 35 | A late file states a claim of day 20 without a decision | The first closes on day 35, without effect, and the second goes on |

These properties must also hold:

- The same evidence in any order, with the same choices and the same first observed dates, gives the same latest `goal_ended`. Changed records are read in the same order.
- A story without a goal has the same numbers as in ruleset 4.
- No goal changes a record of the game, a Trait or another career.
- No text blames a man for a loss, or says that the pilot failed anybody.

## Steps

Each is a draft pull request and needs the maintainer's authorization to enter `main`:

1. This document.
2. The calculation, with the cases above, the four event types, the medals in the Dossier record and the new ruleset. No screen changes.
   It should enter `main` with step 3: until the player accepts the new rules, an active story waits, and only step 3 tells him what they bring.
3. The card, the sentences and the three encounters on screen, after his review of all the lines.

[Product Gate C](../engineering/product-gate-c-decision.md) does not cover this part. It needs a new check after step 3.

## Open points

1. Only one medal was seen in real files, and the formation counts in one real report.
2. How long the game takes to decide a claim is not known. The wait of 30 days is a choice.
3. Files that WoFF has written and the application cannot read at the moment of the choice may hold a goal that is already met.
4. Avenging a companion is left out, because the game does not say who shot him down, and dangerous tasks are left out, because Hardened covers them.
