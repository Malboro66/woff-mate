# RPG Grief

Status: Approved by the maintainer on 2027-01-01, with the code of steps 2 and 3. On the same day he approved the lines of the four
encounters and the sentences on screen without a change.

The calculation is in `woff/rpg_grief.py`. The effect on the pilot is in `woff/rpg_condition.py`, the four encounters are in
`woff/rpg_encounters.py`, and their lines are in `woff/p0_desktop/encounter_lines.py`.

Date: 2027-01-01

Owner: maintainer

Scope: the first part of the second version of the social RPG. It defines what the death of a companion does
to the pilot and to the other companions, and what happens when the game states something other than death.
It follows the [RPG domain contract](rpg-domain-contract.md). It authorizes no code or schema migration. All
numbers are proposed game balance, not medical or historical claims.

## What it is for

Today every death weighs the same. The pilot loses 8 of morale, gains 10 of stress, and is himself again in
about a week, whether he lost a friend or a man who had just arrived. After "The empty bed"
([encounter 1](rpg-encounters.md#what-happened)) nobody shows that he is missed.

With these rules the loss of a friend lasts about three weeks of the campaign, the other men feel it too, and
talking about the dead man costs something now and helps later.

Grief is a period of the story. It is never called an illness, and nothing here is a diagnosis.

## What the game states about a companion

Checked in the real files read up to 2027-01-01:

| Fact | Stated | Use |
|---|---|---|
| He was killed | Yes, as the Dossier status. Seen once, as `Killed In Action`. | Direct |
| He is missing, a prisoner, wounded or in hospital | Not seen yet. The story already groups the words for a prisoner and for a wound. It has no group for missing, which step 2 adds. | Direct when stated |
| Where he came down, and on which side of the front | No. PilotLog states it only for the career pilot. | Nothing is deduced |
| Whether his body was found | No | Never mentioned |

The target of the mission is not evidence of the side on which a man fell, because he may have come down on the
way. Until a real file shows the wording, `Missing`, `Missing In Action` and `MIA` are the words of the new group `missing`.
`RPG-INFER-001` stays as it is: no rule deduces a death, a capture or a wound.

| Dossier status of an identified companion | What happens |
|---|---|
| Killed | Grief begins, and the squadron holds a farewell |
| Missing | Nobody knows if he is dead or a prisoner. He speaks in no encounter and his open offer closes. Grief begins only if a later Dossier states his death, on the date of that Dossier. |
| Prisoner | No grief. He speaks in no encounter. |
| Wounded or in hospital | No grief. The [approved effects](rpg-character-social-state.md#regard) apply, and he speaks again when he is back in service. |
| Not listed any more | Nothing, as today. A missing row is not proof. |

**News of a missing man.** When the status of a companion changes from missing to prisoner, wounded, leave or in
service, the morale of the pilot rises by 5, if the man knew him well or was
friendly to him, by the same two limits of 60 as below. It is an effect of that change of status, applied once.

**Burial.** There is none. It needs a file of the game that states where a companion fell, and then its own rule.

## Who mourns

A death counts when `status_changed` takes an identified companion to killed from another known status, as in
the approved rules. Flight companions are never known to be dead, and ground crew do not die.

### The pilot

The pilot has no opinions of his own in this RPG, so his grief uses what the dead man felt for him. Both values
are read as they were before the date of the death.

| The dead man | Evidence | Size of the grief |
|---|---|---:|
| An acquaintance | Neither of the two below | 0, no grief |
| A comrade | His Familiarity with the pilot was 60 or more, or his Regard for the pilot was 60 or more | 10 |
| A friend | Both | 20 |

A pilot whose career has ended, or who is a prisoner, is told nothing: as today, the death has no effect on him. No grief
begins, and there is no news of a missing man either. A grief that began before his capture goes on losing its days.
When his own status changes on the date of a death or of news, the last status of that date decides, in whatever order the
events come: a pilot captured on that date is told nothing, and one who returned on it is told. The dates before these rules
keep what they had.

### The companions

A companion mourns when his Familiarity with the dead man was 60 or more and he
[learned of the death](rpg-character-social-state.md#common-rules).

| His Warmth | Size of the grief |
|---|---:|
| Low | 5 |
| Middle | 10 |
| High | 20 |

Flight companions and observers have a relationship only with the pilot, so they never mourn. The mechanic and the
adjutant may.

## How grief passes

- **Size and days are one number.** On the date of the death, what remains is the size. It falls by 1 for each
  campaign day, whatever the status of the mourner, and the grief ends at 0. A grief of 20 lasts 20 days.
- **Several griefs do not add up.** Each runs by itself, and the largest remainder counts. Without this limit, a
  sector with many losses would keep the pilot broken most of the time.
- **Answers shorten it.** An answer marked G takes 5 from what remains of the grief for the man it is about, on
  the date of the answer, never below 0. On one date, the deaths count before the answers marked G, so an answer given on
  the day of the death is not lost.
- **It ends early** if a later Dossier states that the man is in service, on leave, wounded or a prisoner. Another status, such as
  missing, does not end it. The open offers of the four encounters about him close. If a correction withdraws the death, the
  grief never existed. The answers that the player gave stay.
- It has no random draw.

### What it changes in the pilot

The approved effect of the death stays: morale -8 and stress +10. Grief only lowers the value to which morale
returns, which is 75 without it.

- For the step from one day to the next, the resting morale is 75 less the grief that remains on the first of the two.
- Morale then moves toward it by the approved [recovery](rpg-psychological-state.md#recovery), from above or below.
- **Leave:** the second step of a day on leave is not applied to morale if it would lower it during a grief. Otherwise
  a rest would make the pilot worse.
- **Wounded:** morale does not move, as today. The days of the grief pass all the same.
- Fatigue and stress do not change.
- Since ruleset 4 the [squadron](rpg-squadron-morale.md#what-it-does-to-the-pilot) also has a weight. Only the larger of the two counts.

### What it changes in a companion

- He begins no [everyday encounter](rpg-encounters.md#everyday-life) while his grief lasts. If nobody else can, the
  day passes in silence, also where rule 5 of the encounters would bring somebody.
- He still speaks in every other group.
- His memory of the death, his Values and his Regard follow the approved rules.

## The four encounters

They form a new group, **Grief**, placed after "What happened" and before "A new comrade". The approved rules for
offers, answers, draws and repetition apply, with these additions:

- Each comes at most once for the same dead man. In this group a death serves each encounter by itself, also when
  encounter 1 has already used it.
- Two offers of this group are at least 5 campaign days apart, so that the other subjects have room.
- Each considers only the men who meet its own condition and for whom it has not come yet. Among them it names the one of the largest remaining grief of the mourner required below, then the latest death, then the
  order of the stable identity.
- None leaves a memory, so none comes back in "What you said".
- G shortens the grief of the pilot and, if he is mourning the same man, that of the companion who speaks.

The maintainer approved the lines on 2027-01-01, with the second openings and replies. A change needs his review. The [rules for the lines](rpg-encounters.md#rules-for-the-lines) apply. In
particular, no line mentions a grave, a coffin, a body or the place where the man fell.

**21. A few words.** A Dossier companion is known to have been killed in the last 14 campaign days. With: a flier, or the
adjutant if there is none. It does not need anybody in mourning. A death of which the pilot was told nothing does not count. If there are several dead, it is about the latest.
"We are saying a few words for {name} tonight. Will you speak?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Yes. Somebody should." | S | +5 | F +3 | E, G |
| "I will stand with you, but I have no words." | N | +1 | | |
| "Say them without me." | D | -5 | s -3 | |

Exception: with low Sociability, the second answer is +3.

**22. His things.** The pilot is mourning. With: the adjutant.
"{name}'s things are on my table, and the list is not finished. You knew him. Would you go through them with me?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Yes. Let us do it properly." | S | +6 | s +5 | O, G |
| "Finish the list. I will sign it." | N | 0 | | |
| "Not that table. Not today." | D | -3 | s -3 | |

Exception: with high Priority, the second answer is +2.

**23. His glass.** With: a flier or the mechanic, in mourning.
"Nobody has moved {name}'s glass. I think they are waiting for one of us."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Then fill it. We will drink to him." | S | +6 | F +5 | E, G |
| "Leave it where it is for tonight." | N | +2 | | |
| "It is only a glass." | D | -6 | | |

Exception: with low Warmth, the third answer is 0.

**24. His name.** With: a flier or the mechanic, in mourning for a man who died at least 5 campaign days ago.
"I called somebody by {name}'s name today. He answered, too. He was kind about it."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I still listen for him as well." | S | +6 | s +5 | O, G |
| "Give it time." | N | +2 | | |
| "You need to keep your mind on the work." | D | -6 | | |

Exception: with high Discipline, the third answer is +2.

### Second openings and replies of grief

As in the [approved encounters](rpg-encounters.md#second-openings-and-replies): the second opening comes every time after the
first, always about another man, and the last column replaces a reply when the answer meets the exception.

| # | Second opening | Reply to answer 1 | Reply to answer 2 | Reply to answer 3 | When it meets his character |
|---:|---|---|---|---|---|
| 21 | "We have to find the words again, for {name} this time. Will you say them?" | "Thank you. They will listen to you." | "Then stand beside me. That will be enough." | "As you wish. They will notice, that is all." | 2: "Nor have I. We can be silent together." |
| 22 | "I have another list to make. {name}'s things are on my table, and I would rather not do it alone." | "Thank you. You call them out, and I will write them down." | "Very well. It will be ready in the morning." | "No. I will see to it myself." | 2: "Good. Then it will be done tonight, and done properly." |
| 23 | "There is a glass on the table that nobody will touch. It was {name}'s." | "To him, then. And to the rest of us." | "Yes. Tomorrow is soon enough." | "It was his glass." | 3: "So it is. Somebody had to say it." |
| 24 | "I turned round to tell {name} something today. I was half way through it." | "Then it is not only me. Thank you." | "People keep telling me so. Perhaps they are right." | "I know what I need." | 3: "You are right. The work is still there." |

## On screen

No new screen. Two sentences enter places that exist, in words and without a number or a count of days:

| Place | Text |
|---|---|
| Operations and the Pilot Dossier, first below the scale of the spirits | `You are mourning {name}.` |
| Page of the companion, below his description | `He is mourning {name}.` |

Each shows the man of the largest remaining grief, and disappears when the grief ends. Neither is shown once the career
of the pilot is over, and the page of a companion who is missing or a prisoner says nothing of his grief, which goes on all the same.

The card that offers the new rules to a story in progress says: `From now on, losing a companion who was close to you weighs on
you for longer. Others mourn him too, and may come to talk to you about him.`

## Events and rules in use

- Grief is a projection of `status_changed`, the relationships before that date and the answers. It can be deleted and
  calculated again, and it stores no text.
- `encounter_resolved` also names the dead man and always keeps 5 for an answer with G. What the grief really loses is calculated each time,
  so late evidence never leaves an old number.
- It is ruleset 3. A new story uses it from its activation. An active one receives it only when the player accepts the
  move, as happened with the encounters.
- The move stores one event of a new type, `rules_changed`. Its key is the number of the ruleset, its date the latest known
  campaign date, and it has no effect of its own. Only deaths and changes of status after that date follow this document, so the past
  of the story does not change.
- On its date, `rules_changed` comes after `trait_changed` and before `encounter_considered`.

## What this changes in the approved rules

Step 2 updated the approved documents with these changes.

| Approved today | Proposed |
|---|---|
| Morale always returns to 75 | To 75 less the largest remaining grief |
| Two recovery steps a day on leave | The second does not lower morale during a grief |
| The states of the companions do not change fatigue, morale or stress | Familiarity and Regard of a dead companion decide the size of the grief of the pilot |
| Five groups and twenty encounters. The first four groups come before everyday life. | Six groups and twenty-four encounters. The first five do. |
| An event serves one encounter | In the group Grief, a death serves each of the four by itself |
| Missing is one of the other stated values, in the words of the Dossier | Missing is a status of its own |
| Thirteen event types | `rules_changed` is the fourteenth |
| An everyday encounter always comes after a silence if there is a candidate | A companion in mourning is not a candidate |
| Causes of a change of morale | News of a missing man is a new one |
| Grief is listed and undefined in the contract | This document |

## Balance check

The single loss is exact. The rest comes from a simulation of 400 invented careers of 120 campaign days for each pace, without its first 20
days. It used the rates of the [other balance check](rpg-psychological-state.md#balance-check), and its rates of deaths and
friendships are assumptions, not measurements of the game. It has no answers, no leave and no news of missing men.

| Pace | Days with morale Low or Broken, today | With grief |
|---|---:|---:|
| One mission every 3 days, one death a month | 0% | 1% |
| One mission a day, one death a month | 6% | 9% |
| One mission a day, heavy losses, three deaths a month | 66% | 75% |

In the last row, the days at Broken rise from 11% to 19%. One loss alone never takes a rested pilot out of Steady.

## Evaluation cases

Unless stated, the pilot is Active, starts at morale 75 and flies nothing, and the man is killed on day 0. "Friend" and
"comrade" are the sizes 20 and 10. The morale was calculated from the rules above.

| # | Given | Event | Expected |
|---:|---|---|---|
| 1 | An acquaintance | He is killed | Morale 67 on day 0 and 75 on day 8, as today. Since ruleset 4 the squadron delays it to day 10. |
| 2 | Familiarity 60 and Regard 50 | He is killed | Grief 10. Morale 66 on days 1 and 2, 69 on day 5, 75 on day 11 |
| 3 | Familiarity 20 and Regard 60 | He is killed | The same as case 2 |
| 4 | Familiarity 60 and Regard 60 | He is killed | Grief 20. Morale 65 on day 1, 60 on day 6, 64 on day 10, 75 on day 21 |
| 5 | Case 4 | Day 19, then day 20 | 1 remains, then the grief is over |
| 6 | Case 4 | An answer with G on day 4 | 11 remain on day 4. Morale 62 on day 4, 63 on day 5, 75 on day 17 |
| 7 | Case 4 | Answers with G on days 4 and 9 | 1 remains on day 9. The grief ends on day 10. |
| 8 | Case 4 | A comrade is killed on day 12 | 10 remain on day 12, not 18. Morale 58 on day 12 and 68 on day 22 |
| 9 | Case 4, on leave from day 0 | Day 6 | Morale 60, the same as in case 4 |
| 10 | Case 4, wounded from before day 0 to day 8 | Day 8 | Morale 67, and 12 remain |
| 11 | A companion of middle Warmth, Familiarity 60 with the dead man | He is killed | He mourns for 10 days |
| 12 | Case 11, but he was wounded on that date | He is killed | He does not mourn |
| 13 | Case 11 with Familiarity 59 | He is killed | He does not mourn |
| 14 | A flight companion | A Dossier companion is killed | He does not mourn |
| 15 | The only possible speaker is in mourning, and the last date brought nobody | A date with a mission | No everyday encounter |
| 16 | A friend | The Dossier states him missing | No grief, and his open offer closes |
| 17 | Case 16 | A Dossier of day 9 states his death | Grief 20 from day 9 |
| 18 | Case 16 | A later Dossier states him a prisoner | Morale +5, and no grief |
| 19 | A friend in service | The Dossier states him a prisoner | No change of morale, and no grief |
| 20 | A friend in service | The Dossier states him in hospital | No grief. The approved effects of a wound apply. |
| 21 | Case 4 | The Dossier of day 0 is corrected, and he is in service | Morale 75 on every day, as if he had never been dead |
| 22 | Case 4 | A later Dossier states him in service on day 7 | The grief ends on day 7. The effect of the death stays. |
| 23 | Encounter 21 is offered on day 2 | A mission on day 4, with encounter 22 possible | Encounter 22 waits until day 7 |
| 24 | An acquaintance is killed | A date with a mission that can bring encounter 21 | It is offered. The first answer changes regard and fatigue, and there is no grief to shorten. |
| 25 | A story of ruleset 2 with a death on day 0 | The player accepts ruleset 3 on day 5 | No grief, and no morale of a past day changes |
| 26 | Case 25 | A friend is killed on day 8 | Grief 20 |
| 27 | A first known status of killed | It is read | No grief |
| 28 | A friend's name leaves the Dossier without a status | It is read | Nothing |
| 29 | Case 4 | An answer with G on day 0 | 15 remain on day 0. Morale 66 on day 1 |
| 30 | The pilot is a prisoner | A friend is killed | Nothing, also after the pilot returns |
| 31 | Case 16, stated as `Missing` | A later Dossier writes `MIA` | No change of status |
| 32 | Case 22 | An open offer of encounter 22 about him | It closes |
| 33 | A friend in service | One Dossier states him killed and the pilot a prisoner | Nothing |
| 34 | The pilot is a prisoner | One Dossier states a friend killed and the pilot in service | As case 4 |

These properties must also hold:

- Advancing 3 days and then 4 equals advancing 7, during a grief too.
- Importing the same evidence again, or in another order, gives the same grief.
- A story without a death or news of a missing man after the move has the same numbers as in ruleset 2.
- No text states where, how or by whom a man was killed, or that he was buried.

## Steps

Each is a draft pull request and needs the maintainer's authorization to enter `main`:

1. This document.
2. The calculation, with the cases above, `rules_changed` and the new ruleset. No screen changes.
3. The sentences and the four encounters on screen, after his review of all the lines. With them go the new words of the card that offers new rules to a story
   in progress, and the sentence for news of a missing man, `You knew by {date} that {name} was alive.`

[Product Gate C](../engineering/product-gate-c-decision.md) approved the RPG without grief. After a new check of
steps 2 and 3, the maintainer [approved them too](../engineering/product-gate-c-decision.md#grief-check-of-2027-01-01) on 2027-01-01.

## Open points

1. Real files of a companion who was wounded, missing, captured or taken to hospital. Only the words of the file can
   confirm that the application reads them.
2. Grief for flight companions, whose death the game does not state.
3. A memorial of the dead and a burial need their own definitions. [Squadron morale](rpg-squadron-morale.md) has one.
