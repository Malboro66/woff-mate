# RPG Encounters

Status: Approved. On 2026-12-25 the maintainer authorized a test version with these rules, flight
companions included. On 2026-12-26 he approved the lines of the twenty encounters without a change.
On 2026-12-27, after testing it on Windows, he approved merging it to `main`.

Date: 2026-12-25

Owner: maintainer

Scope: step 13 of the [first version plan](rpg-first-version-plan.md). It defines when an
encounter happens, who takes part, what the player can choose and what each choice changes. It
also defines a third kind of companion, the men who fly with the pilot. It authorizes by itself no code or
schema migration. All numbers are proposed game balance.

## What it is for

Today the player reads the story and decides nothing in it after it begins. An encounter is a short
moment with one companion, with two or three answers. A good one has these properties:

- **A price.** Kindness often costs rest. A curt answer often saves it.
- **Two readings.** The same answer pleases one man and annoys another, by his Personality and Values.
- **A memory.** Some answers come back in a later encounter.
- **A condition that matters.** An exhausted or overwrought pilot meets other moments and loses some answers.

## Flight companions

The Dossier of the one real career examined details one companion. The `mission.log` of each flight
names every airman of the pilot's formation, and WoFF Mate already stores those names for the
mission report.

| Rule | Definition |
|---|---|
| Who | An airman named in the pilot's own formation, never in another one |
| Identity | The career, the squadron and the full name. Squadron and name are trimmed and case-folded, and the letter of the flight is removed, so `RFC-11-A` and `RFC-11-B` are one squadron. |
| Class | A probable deduction. The game gives him no birth date or number, so the match is by name. |
| When he becomes a companion | On the third campaign date, inside 30 days, on which he flew with the pilot after activation |
| How many | At most four who are present at the same time. The earliest to qualify comes first, then alphabetical order. A fifth waits, and is created on the first flight with the pilot on which there is a place and he again has three dates inside 30 days. The limit is only for creating: if an absent man flies again, five may be present. |
| Present | He flew with the pilot in the last 14 campaign days |

- Which career a flight belongs to is decided by the rule that the mission report already uses. An
  ambiguous flight counts for nobody. A flight that becomes ambiguous later stops counting. A man
  whose three flights stop counting is withdrawn, unless the player already answered him. His offers
  close. If he qualifies again, encounter 8 may be offered again.
- Two airmen with the same name in one formation are not counted for that flight.
- **Historical pilots are excluded.** An airman whose name ends with `(HA)` in `mission.log`, or is in the
  game's ace files for the country, never becomes a companion, because the application would then put invented words in the
  mouth of a real person. He still appears in the mission report. One real flight showed the
  mark `(HA)`, which probably means historical ace. It is not part of the name when names are compared. The flight record keeps the
  result of this check. If the files cannot be read, the flight waits, without counting, until an import can read them.
- An airman with the name of a companion that the Dossier details is not created, whatever the squadron,
  because the two files write squadrons differently.
- Once created, he stays. Files that later cannot be read, or a late flight which shows that another man
  qualified first, do not withdraw him.
- If a Dossier later details a man of the same name, the flight companion is absent from that date on and
  receives no more flights. The two are never present together. An open offer of his closes.
- A man whom a later flight marks `(HA)` is withdrawn and his offers close. If the player had already answered him,
  he stays in the story but is absent from that flight on and speaks no more.
- **He is never dead, wounded or transferred.** An airman who stops appearing is only absent. No
  text says why.
- When the pilot changes squadron, the men of the old one become absent after 14 days.

### What he owns

He has Personality, Values, Memories and a relationship with the pilot, by the
[approved rules](rpg-character-social-state.md), with these differences:

| State | Difference |
|---|---|
| Creation | On the date when he qualifies, with his own 12 stored draws. Not known at activation. |
| Relationships | Only his toward the pilot. None with other companions. |
| Familiarity | Starts at 0. +1 for each flight together on a date after his creation. No total of days. |
| Learning of an event | While present, in place of the status `in service` |
| Status, rank and promotion | Unknown, so no rule about them applies |
| The death of somebody else | He remembers it with the base strength, and his Values do not change, because he has no regard for the dead man |

One relationship each, without a total of days, keeps the ledger small: `days_together` is most of
its [estimated size](rpg-events.md#estimated-size).

### Observers

The Dossier lists the observers of the squadron apart from its pilots, with birth date and status, also in
a squadron that flies single-seaters. On 2026-12-25 the maintainer decided that they take part in the
story only while the squadron flies two-seaters.

| Rule | Definition |
|---|---|
| Who | A man in the observer records of the Dossier |
| What the squadron flies | What the pilot flew on his last mission up to that date, a deduction. The two-seaters are the aircraft of the game with a gun for an observer, without the airships. |
| When he enters | When a Dossier lists him, or at activation, if the squadron flies two-seaters then. Otherwise on the next date with a mission in one. |
| Present | In service, while the squadron flies two-seaters. Otherwise he hears of nothing, and nothing changes his regard. |
| Relationships | Only his toward the pilot, as for a flight companion |
| Familiarity | Starts at 20 if he was known at activation, otherwise at 0. +1 for each day in the squadron together. No shared missions, because the game never says who flew with whom. |
| Encounters | Those of a flier, except 5 and 17. `mission.log` never names him, and he does not choose where the machine goes. |

- Status, rank, promotion and death follow the rules of a Dossier companion.
- A story written before the observers were told from the pilots withdraws them, and they enter by this
  table. One whom the player had already answered stays.

### What must be checked first

The parser was confirmed with one real `mission.log`. Nobody has seen yet how often a name returns in the flights of
a real career. If the names change at every flight, no flight companion ever appears, and the encounters
below still work with the ground crew and the Dossier companion. Before step 14 begins, count the
repeated names in a real database. The numbers 3, 30, 14 and 4 are adjusted to what it shows.

## When an encounter happens

After each import, the rules consider every campaign date with a counted mission that was not
considered yet, in order. The state used is the one at the end of that date. A date is considered once.
A date that rule 1 excludes stores nothing, and is looked at again until a later one is considered.

1. Nothing is offered if the career ended, if the pilot is wounded, on leave or a prisoner, or if the last offer
   was on the previous date with a mission or less than 2 campaign days before.
2. The candidates are the encounters whose condition is met and whose participant exists and is
   present. Ground crew are always present. A Dossier companion is present while in service.
3. An encounter does not return before **30 campaign days and 20 counted missions**.
4. If a candidate of a group before everyday life exists, the first one in the order of the list is offered.
5. Otherwise the first draw decides. Below 5000, one everyday encounter is offered, chosen by the second
   draw. From 5000, nothing happens. After a date considered without an offer, and on the first date of a
   story, the first draw is not used: an everyday encounter is offered if there is a candidate. So the
   first flight brings somebody, and no two considered dates in a row pass in silence. The maintainer's
   first test asked for it: five flights without a conversation.
6. If several people fit, the third draw chooses among them. A man with high Sociability has weight 4,
   one with middle Sociability 2, and one with low Sociability 1.

The three draws go from 0 to 9999 and are made together. A choice adds the weights in order and takes the
first candidate whose sum is above `draw * total // 10000`. Everyday encounters are in the order of the list
and have weight 1. People are in the order of their stable identity.

Order of the groups: what happened, [grief](rpg-grief.md#the-four-encounters), [the squadron](rpg-squadron-morale.md#three-encounters), [your goal](rpg-personal-goals.md#three-encounters), a new comrade, what he remembers,
how you are, everyday life. The group Grief has encounters 21 to 24 and limits of its own. The maintainer
approved their lines on 2027-01-01. The group The squadron has encounters 25 to 27, whose lines he approved on the same date. The group Your goal has encounters 28 to 30, whose lines are drafts. A companion [in mourning](rpg-grief.md#what-it-changes-in-a-companion) is not a
candidate for everyday life.

### Offers and answers

- An offer stays open for 14 campaign days, and at most three are open. A fourth closes the oldest.
- The player may leave an encounter and return. An offer that closes without an answer changes
  nothing, is not remembered and does not count for a Trait.
- An offer also closes when the career ends, the pilot is a prisoner, or the companion is known to
  be dead or no longer in service, which includes one who
  [stayed in the old squadron](rpg-character-social-state.md#evidence-that-the-game-supplies). That of an observer also closes on the first date when the
  squadron flies single-seaters. A flight companion who is only absent does not close it.
  That of encounter 30 also closes when its [goal](rpg-personal-goals.md#three-encounters) ends, or its last day has passed.
  An offer that closed never opens again, also if the companion returns.
- While the pilot is wounded or on leave, an open offer stays closed to answers, and its days go on.
- An answer is final. Its campaign date is the latest known one when the player gives it.
- Which answers are available is decided each time the encounter is opened, until it is answered.
  A pilot who has rested finds the closed answer open again.
- No date is considered if it is before one that already was. Late evidence can therefore
  change states, but it does not insert an encounter in the past.
- If the evidence of an open offer is withdrawn, the offer closes. An answered one stays, because
  the player lived it.

## What an answer changes

| Effect | Rule |
|---|---|
| Class | Each answer is supportive, neutral or dismissive. Only this feeds Good Comrade and Aloof. |
| Regard | As listed, or the value of the exception when it applies. Always from -8 to +8. |
| Familiarity | +3 for any answer, with the man who speaks |
| Memory | Strength 60 for the answers marked M, with the pilot as its subject. Others leave none. |
| Fatigue, morale and stress | As listed, from -10 to +10 for each |

The class is not shown. The player sees the words and, afterwards, the usual causes in words.

### Condition closes answers

| Mark | Closed while | Text shown on the closed answer |
|---|---|---|
| E | Fatigue is Exhausted | `You are too exhausted for this.` |
| O | Stress is Overwrought | `Your nerves will not allow it.` |
| B | Morale is Broken | `You have no heart for this.` |

A closed answer stays visible with its reason. Every encounter has at most one marked answer, so
at least two are always open.

## The twenty encounters

In the tables, S is supportive, N neutral and D dismissive. F, m and s are fatigue, morale and
stress. "Flier" is a flight companion, a Dossier companion or an observer. The maintainer approved the
lines on 2026-12-26. `{name}` is replaced when the encounter is offered.

### What happened

An event serves once, and waits up to 14 campaign days for a date on which an encounter can be
offered. The game's files are read one by one, so a Dossier may state a death after its date was
considered. The encounter then comes with the next mission. Only encounter 5 cannot wait, because
it speaks of the same night. If several events fit one encounter, the most recent one is told and the
others are used with it. In this order:

**1. The empty bed.** A Dossier companion is known to have been killed. With: a flier, or the adjutant if there is none.
"{name} is gone. Somebody has to write the letter."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "We will write it together." | S | +8 | s +5, m +5 | O, M |
| "Let the adjutant do it. It is his duty." | N | 0 | | |
| "I would rather not speak of him." | D | -4 | s -3 | M |

Exception: with low Priority, the third answer is -8. If the adjutant is speaking, the second reads
"It is your duty, I think."

**2. Back on the field.** The pilot's status changed from wounded to in service, and he has flown again. With: the mechanic.
"It is good to have you back. I kept your place in the shed."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Show me everything that has changed." | S | +6 | F +5, m +5 | E |
| "Good. What is ready to fly?" | N | +1 | | |
| "I hope the engine was better kept than I was." | D | -4 | | |

Exception: with high Discipline, the second answer is +3.

**3. The new rank.** The pilot is promoted. With: the adjutant.
"Your papers have come. The others will be watching to see if you change."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Then tell me when I do." | S | +5 | | M |
| "I will do what the rank asks." | N | +2 | | |
| "They had better get used to it." | D | -5 | m +5 | M |

Exception: with high Priority, the second answer is +5.

**4. A hard landing.** A mission ended with a shoot-down, crash or forced landing. With: the mechanic.
"I have a machine to make ready for you, and I keep thinking of the last one. Will you go over it with me?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Every wire. Fetch a lamp." | S | +6 | F +5, s -5 | E |
| "I trust your work." | N | +2 | | |
| "Just get on with it." | D | -6 | F -3 | M |

Exception: with high Discipline, the second answer is -1.

**5. A short table.** The report says that machines probably did not return. With: a flier who was not
in the formation of that date, or the mechanic if there is none or the formation is not known.
"I am going to wait outside a while, in case somebody still comes in. Will you stay?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I will wait with you." | S | +6 | F +5, s -3 | E, M |
| "Wake me if there is news." | N | 0 | F -3 | |
| "Waiting brings nobody home." | D | -6 | F -3 | M |

Exception: with high Priority, the second answer is +2.

**6. They confirmed it.** A claim is confirmed. With: a flier.
"Your victory is official. They will want the story tonight. How will you tell it?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "As the work of the whole flight." | S | +5 | | |
| "Exactly as it happened." | N | +1 | m +3 | |
| "With a little more fire than it had." | D | -5 | m +6 | |

Exception: with high Credit, the first answer is +1 and the third is 0.

**7. The refused claim.** A claim is rejected. With: the adjutant.
"Your claim has come back refused. I must file it tonight."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "File it. It is not your doing." | S | +5 | | O |
| "Note that I disagree." | N | -1 | m +3 | |
| "Perhaps it was badly written up." | D | -6 | m +5 | M |

Exception: with high Discipline, the second answer is +2.

### A new comrade

**8. More than a name.** A flight companion was created and has not spoken yet. With: him.
"We fly together often now, and I know little more than your name."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Then sit down. We have time." | S | +6 | F +3, m +3 | E |
| "You know how I fly. That is enough." | N | 0 | | |
| "It is easier not to know people here." | D | -5 | | M |

Exception: with low Sociability, the second answer is +3. This encounter returns once for each new man, whatever
rule 3 says.

### What he remembers

These need an earlier answer marked M that is 5 to 20 campaign days old and that has not come back
yet, and the same person present. A memory brings back one encounter only. Any such memory serves, also
one that is not among the three strongest.

**9. A favour returned.** After "I will wait with you" (5) or "I will sit up with you" (19).
"You kept me company that night. Go and rest. I will see to your things."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Thank you. I will not forget it." | S | +4 | F -8 | |
| "We will do it together, then." | S | +6 | F +3, s -3 | E |
| "I can manage by myself." | D | -5 | | |

Exception: with low Warmth, the second answer is +3.

**10. What you said.** After any dismissive answer marked M, except in 17 and 18, which have their own.
"I have been thinking about what you said to me the other day."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I was wrong to say it." | S | +7 | m -3, s -3 | B |
| "It was a bad day." | N | +2 | | |
| "I meant it." | D | -7 | | |

Exception: with high Boldness, the third answer is -4, because he respects plain speech.

**11. As you told me.** After any answer in "If it comes to a fight" (17). With: the same flier.
"You told me what you wanted of me in a fight. Is it still what you want?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Yes, and I trust you with it." | S | +5 | m +3 | |
| "Tell me what you would change." | N | +3 | | O |
| "I had forgotten I said it." | D | -6 | | |

Exception: with high Discipline, the first answer is +7.

**12. Whose side.** After the first or third answer in "Between the two" (18). With: the man who was not supported.
Both men remember encounter 18. After the third answer it is the mechanic, who heard it himself, so he always uses
the second opening.
"I hear that you took a side the other day. It was not mine."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Let me hear your side now." | S | +6 | F +3 | E |
| "I said what I thought was right." | N | 0 | | |
| "It is settled. Leave it." | D | -5 | s -2 | |

Exception: with high Boldness, the second answer is +3.

### How you are

**13. Still hands.** Stress is Strained or Overwrought. With: a flier, or the mechanic if there is none.
"Your hands are not still. I will not tell anybody."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "It is worse at night." | S | +6 | s -10 | |
| "It is only the cold." | N | 0 | | |
| "Look to your own hands." | D | -6 | s -3 | M |

Exception: with high Priority, the first answer is +2.

**14. Sit down first.** Fatigue is Worn or Exhausted. With: the mechanic.
"You look worn out. Sit a moment. The machine can wait, and so can they."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Ten minutes, then. Join me." | S | +5 | F -8 | |
| "Later. Let us finish." | N | +1 | F +3 | |
| "See to the engine, not to me." | D | -6 | | M |

Exception: with high Discipline, the second answer is +3.

**15. A quiet man.** Morale is Low or Broken. With: the adjutant.
"You have been quiet lately. I notice these things. It is half my work."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I could do with someone to talk to." | S | +6 | m +8 | |
| "It will pass." | N | 0 | m +2 | |
| "Then notice something else." | D | -6 | | M |

Exception: with low Warmth, the first answer is +3.

### Everyday life

**16. What I do all day.** With: the mechanic.
"You never ask what I do while you are up there."

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Then tell me. All of it." | S | +6 | F +3 | E |
| "You wait, I suppose." | N | 0 | | |
| "As long as it flies, I need not know." | D | -5 | | M |

Exception: with low Sociability, the first answer is +3.

**17. If it comes to a fight.** With: a flier.
"If it comes to a fight, do I stay with you or go after them?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Stay with me. We go home together." | S | +5 | | M |
| "Use your own judgment." | N | +2 | | M |
| "Look after yourself. I shall." | D | -5 | | M |

Exception: with high Boldness, the first answer is -1 and the second is +6. The answer changes nothing in the game, and no text says that it does.

**18. Between the two.** With: the mechanic. The adjutant is also affected.
"The adjutant wants the forms before the engines. Will you speak to him for me?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I will. The engines come first." | S | +6 mechanic, -4 adjutant | | M |
| "Settle it between you." | N | -2 mechanic, 0 adjutant | | |
| "He is right. Do the forms." | D | -5 mechanic, +5 adjutant | | M |

Exception: if the one who gains by the answer has high Priority, he gains 2 less, because he would rather
have been obeyed than defended.

**19. Awake.** With: a flier.
"I do not sleep much. Are you awake too?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "I will sit up with you." | S | +6 | F +8, m +3 | E, M |
| "Try to think of something else." | N | 0 | | |
| "One of us should sleep." | D | -4 | F -3 | |

Exception: with high Discipline, the third answer is 0.

**20. The reports.** With: the adjutant.
"There are more reports than evening left. Could you spare me an hour?"

| Answer | Class | Regard | Pilot | Marks |
|---|---|---:|---|---|
| "Give me half of them." | S | +6 | F +6 | E |
| "Half an hour, no more." | N | +2 | F +3 | |
| "I fly. You write." | D | -6 | F -3 | M |

Exception: with high Credit, the second answer is 0.

### Rules for the lines

- A line states only what the evidence holds. It never says where, how or by whom a man was shot
  down, and never that a missing machine means a death.
- A line for a man of the game gives him no family, wound, home or past. The game may say otherwise.
- Every line, and the condition to offer it, works for every service and nation. It uses no rank or "sir".
- The screen marks an encounter as part of the WoFF Mate story, with the rule of ruled paper. A
  ground crew member keeps `created by WoFF Mate` beside his name.
- The second openings and the replies are in the next section. The maintainer approved all of them on 2026-12-26.

## Second openings and replies

The first time, an encounter uses the opening above. Every later time it uses the second one. The companion answers
with one reply. When the exception of the encounter applies, "his own way" replaces the reply to the
answer that the exception changes.

| # | Second opening | Reply to the first answer | To the second | To the third | His own way |
|---:|---|---|---|---|---|
| 1 | "I keep looking for {name} at the table. The letter is still not written." | "Thank you. I could not find the first word alone." | "Very well. I shall see that it is done." | "No. I see that." | "Then he had few friends here, it seems." |
| 2 | "There you are. Nobody else was allowed to touch your things." | "Come, then. We start with the engine." | "Come. I will show you." | "It was. You may check it yourself." | "Everything on the list is ready. I made sure of it." |
| 3 | "It is signed and stamped. Rank changes some men, and the others know it." | "I will. You may not like it, but I will." | "That is all anybody can ask." | "They will. One gets used to most things." | "Good. That is what the rank is for." |
| 4 | "I have been over the machine twice. A third time would go better with two of us." | "Good. You hold the lamp, and I will talk." | "Then I will not let you down." | "As you say." | "Trust is kind. A second pair of eyes is better." |
| 5 | "I do not feel like going in yet. Somebody may still come. Will you wait too?" | "Good. It is easier with two." | "I will." | "Perhaps not. I will wait all the same." | "Yes, one of us should be fit for tomorrow." |
| 6 | "So it counts now. They are all asking me what happened. What shall I tell them?" | "They will like that. So do I." | "That is the best way to tell it." | "It will be a good story, at least." | "Tell it as you like. I would." |
| 7 | "I am sorry. They have not allowed your claim." | "Thank you. Most people shout at me first." | "I will add a line. It will change nothing." | "I wrote what I was given." | "Then put it in proper form, and I will send it on." |
| 8 | "We have been up together a good few times now. It is odd that we never talk." | "Good. I was beginning to think you did not sit." | "Then I will learn the rest in the air." | "That may be. It is lonelier too." | "That suits me. I am no great talker." |
| 9 | "I have not forgotten that evening. Tonight it is my turn. Go to bed." | "Nor will I. Off you go." | "Two of us, then. It will not take long." | "I am sure you can. That was not the point." | "If you like. You need not make a habit of it." |
| 10 | "There is something you said that I have not been able to put down." | "Then it is forgotten. Nearly." | "We all have those." | "I thought so. Now I know." | "At least you say it to my face." |
| 11 | "About a fight, and what you asked of me. Do you still think the same?" | "Then I will hold to it." | "I will think about it, and tell you honestly." | "I had not." | "Then I will do exactly that." |
| 12 | "The other day you had to choose between two of us. I was the other one." | "It is not a long story. Thank you for asking." | "Then I know where I stand." | "As you wish." | "Good. I prefer a man who says so." |
| 13 | "You have spilled half of that cup. It is all right. Nobody saw." | "It is for most of us. Come and find me when it is." | "Yes. It must be the cold." | "I do. Every evening." | "I see. Be sure it does not follow you up there." |
| 14 | "When did you last sit down? I mean without an engine running." | "Good. The box by the wall is the best seat we have." | "As you like. Mind your hands." | "I see to both. That is the work." | "Right. The sooner done, the sooner you sleep." |
| 15 | "I have counted your words today. It did not take long." | "Then sit. The papers will not run away." | "It often does. My door is open all the same." | "I shall try. I have plenty to look at." | "I am not the best man for it. But sit, if you like." |
| 16 | "People think a mechanic sleeps when the machine is away." | "All of it? Then get comfortable." | "Mostly. It is the longest part of the day." | "It flies because somebody knows." | "There is not much to tell. But I will show you." |
| 17 | "I want to ask before we need the answer. In a fight, do we keep together?" | "Together, then. I am glad of it." | "I will try to have some." | "That is clear, at least." | "Together. If you say so." for the first answer, "Good. That is all I wanted to hear." for the second |
| 18 | "I have an engine in pieces, and the adjutant wants a form about it. Would you have a word with him?" | "Thank you. He listens to you more than to me." | "We have been settling it for a long time." | "Then he shall have his forms." | "Thank you. I would sooner he had given way by himself." |
| 19 | "I heard you turn over. I cannot sleep either." | "Good. We need not talk." | "I have tried most things." | "Then let it be you." | "You are right. It should be both of us." |
| 20 | "I have a pile here that is taller than I am. Is your evening free?" | "You are a good man. Take the thinner half." | "Half an hour is a great deal, to a pile like this." | "So I do. Every night." | "Half an hour. I see. I will note that I did the rest." |

- **More than one speaker or answer.** In 1, when the adjutant is speaking, his reply to the second answer is
  "Yes. I suppose it is." In 6, his own way answers only the third answer, and the usual reply to the first
  one stays. In 18, his own way is of the mechanic after the first answer. The adjutant does not speak in it.
- If the player leaves without answering, there is no reply.

### Words around the encounter

| Place | Text |
|---|---|
| Title of the card in Operations | `{Name} wants a word` |
| Button to open it | `Hear him` |
| Button to leave without answering | `Not now` |
| After the answer | `Go on` |
| Cause of a regard that rose or fell | `You talked on {date}.` |
| Cause of a regard of the adjutant after encounter 18 | `He heard what you said on {date}.` |
| Cause of a change of fatigue, morale or stress | `You talked with {Name} on {date}.` |
| Memory | `Your talk`. For the adjutant after 18, `What you said to the mechanic`. The date follows as usual, without `known by`. |
| Good Comrade | `By {date}, you had stood by people in most of your last ten talks.` |
| Aloof | `By {date}, you had turned people away in most of your last ten talks.` |

`{date}` is the campaign date of the answer. The name of a ground crew member is followed by his role and
`created by WoFF Mate`, as everywhere.

## Events

| Type | Key after the world and type | Produced from | Payload |
|---|---|---|---|
| `encounter_considered` | Campaign date | The rules of this document | Three draws, and the encounter with its participants and the event or answer behind it, or none. Only one with an encounter is an offer. A date that rule 1 excludes stores nothing. |
| `encounter_resolved` | The key of the offer | The player's answer | Answer, class (`choice`: `supportive`, `neutral` or `dismissive`), effects on people and on the pilot, familiarity |

- `flown_together` is a new type. Its key is the companion and the mission key, its origin a deduction, and it
  gives the +1 of familiarity. It comes after `shared_missions` in the order.
- `character_created` gains the kind `flight companion`. His flights come from a new evidence record
  with the date, time, aircraft and names of the formation. This is a schema change, in the next free version.
- `encounter_considered` is the last event of its date. `encounter_resolved` keeps its approved place.
- Like an answer, an offer depends on when the files were read: three open offers at most, and none
  in the past. These are exceptions to the rule that the order of the imports never matters. They
  are stored, so rebuilding gives the same result.
- It is a new ruleset. An active career receives it only when the player accepts the move that step 11 offers.
  Encounters then begin after the latest known campaign date, never for flights before it. The move stores one
  `encounter_considered` without an encounter on that date, as the mark of the beginning.

## What this changes in the approved contract

Approving this document approves these changes. Step 14 writes them in the definitions.

| Approved today | Proposed |
|---|---|
| A member without complete identity owns no Personality, Memory or Relationship, and a name alone never completes identity (`RPG-IDENTITY-002`, required evaluation 9, `CON-7`) | The same for the Dossier. A flight companion is a separate kind, whose identity is a probable deduction by name and squadron. |
| A deduction cannot set identity (`RPG-INFER-001`) | One exception, for flight companions. It never changes a roster, status, claim or any game record. |
| Historical pilots own nothing | Unchanged, and a new rule protects it in the formation |
| Fatigue, morale and stress have a closed list of causes | An answer is a new cause |
| Identity never attaches to a display name (`RPG-IDENTITY-001`), and display names are never part of an event key | The same exception, for flight companions only |
| `trait_changed` is always the last event of its date | `encounter_considered` comes after it |
| The order of the imports matters only in the exceptions listed with the events | The date on which something was considered, the offers that were open, and which flight companion took the last place, are new exceptions |
| An encounter receives the three strongest memories | It still does. The memory that brings back an encounter need not be one of them. |
| A member without complete identity has an empty cell and no page (`S9` of the [screens](../ui/rpg-story-screens.md)) | The same for the Dossier. Flight companions have a page and their own group in Squadron, `Men who fly with you`, on ruled paper, with the note `Known to WoFF Mate by name, from your flights`. Step 15 writes it there. |
| Encounters are undefined | This document |

## Balance check

These numbers were calculated before rule 5 ended long silences, so real careers have more encounters
and a little more repetition than the table says.

A simulation ran 600 careers of 50 missions for each line. The rates per mission are those of
the [other balance check](rpg-psychological-state.md#balance-check), rounded, and are assumptions. The squadron has
ten airmen, and three of them, chosen at random, fly with the pilot each time. This is a guess, not a
measurement. Encounters 1 and 2 were left out, and every answer was worth 6, 0 or -6.
"Mixed" gives half of the answers as supportive, a quarter neutral and a quarter dismissive.

| Pace and answers | Encounters in 50 missions, median (10th to 90th percentile) | In the first 25 | Share that repeats an earlier one | Careers where somebody left `Neutral` by mission 25 |
|---|---|---|---|---:|
| Usual sector, one mission every 3 days, mixed | 22 (20 to 24) | 11 (10 to 12) | 41% (35 to 46) | 59% |
| Usual sector, one a day, mixed | 21 (20 to 23) | 11 (10 to 12) | 30% (25 to 35) | 83% |
| Heavy losses, one every 3 days, mixed | 22 (21 to 24) | 11 (10 to 12) | 43% (38 to 50) | 63% |
| Heavy losses, one a day, mixed | 22 (21 to 24) | 11 (10 to 12) | 32% (29 to 36) | 78% |
| Usual sector, one every 3 days, always supportive | 22 (20 to 24) | 11 (10 to 12) | 41% (36 to 48) | 97% |
| Usual sector, one a day, always supportive | 22 (20 to 23) | 11 (10 to 12) | 30% (25 to 35) | 100% |

- Ten answers, the number that Good Comrade and Aloof need, come at about mission 25.

- The first flight companion appears at mission 4 (3 to 5).
- Before encounters, a separate simulation of the rules now on `main` left the band of every companion
  unchanged after 25 missions in about half of the careers of a usual sector.
- With 50 missions, a player meets about 13 to 15 of the 20 encounters.
- Repetition is what is left to improve. The second version of each opening, in step 15, makes a
  repeated encounter read differently the first time that it returns.

## Evaluation cases

Unless stated, the pilot is at 0, 75, 0, everybody has 50 in every score, regard is 50, no encounter was offered
before and the draws bring no everyday encounter. The encounters that rule 5 brings after a silence
are left out, except in cases 35 and 36.

| # | Given | Event | Expected |
|---:|---|---|---|
| 1 | An airman flew with the pilot on 2 dates | A third date, 30 days after the first | He becomes a companion on the third date |
| 2 | The same | A third date, 31 days after the first | He does not |
| 3 | The same airman, in `RFC-11-A` and then in `RFC-11-B` | The third date | One companion |
| 4 | An airman whose name is in the ace files | Ten flights together | No companion |
| 5 | Two airmen with one name in one formation | That flight | It counts for neither |
| 6 | Four flight companions are present | A fifth man qualifies, and a place is free 20 days later | He is created on his next flight, if it is his third date inside 30 days |
| 7 | A flight companion | 15 days without flying with the pilot | Absent. No status, no memory, no event |
| 8 | A flight that two careers may have made | It is read | It counts for nobody |
| 9 | A mission, shot down | The date ends | Encounter 4 is offered |
| 10 | Case 9 | Answer S | Regard of the mechanic 59: 50, +3 for the shoot-down and +6. Familiarity +3, pilot F +5 and s -5 |
| 11 | Case 9 with high Discipline | Answer N | Regard 52: 50, +3 and -1 |
| 12 | Fatigue is Exhausted | Encounter 4 is opened | Answer S is closed, with its reason. N and D are open. |
| 13 | Case 9 | A mission on the next day, with a confirmed claim | Nothing is offered. Encounter 6 waits, and comes with a mission 2 days later. |
| 14 | Encounter 4 was offered | A shoot-down 29 days and 25 missions later | Encounter 4 is not a candidate |
| 15 | Encounter 4 was offered | A shoot-down 40 days and 19 missions later | Encounter 4 is not a candidate |
| 16 | Answer D in encounter 4, and a mission 3 days later without an offer | 5 days after the answer, a date with a mission | Encounter 10 is offered, with the mechanic |
| 17 | Case 16 | The second mission is 21 days after the answer instead | Encounter 10 is not offered |
| 18 | An open offer | 15 days pass | It closes. No regard, memory or Trait changes |
| 19 | Three open offers | A fourth | The oldest closes |
| 20 | An answered encounter 4 | The mission is corrected to `Completed` | The encounter and its effects stay |
| 21 | An open encounter 4 | The same correction | The offer closes |
| 22 | 10 answered encounters, 7 supportive | The tenth answer | Good Comrade is gained |
| 23 | The pilot is on leave, wounded or a prisoner | A date with a mission | Nothing is offered |
| 24 | A stored world | It is rebuilt | The same offers, answers and states, without a new draw |
| 25 | A closed answer | The player tries it | It is refused, and nothing changes |
| 26 | Encounter 18, answer S | The effects | Mechanic 56 and familiarity +3, adjutant 46 and the same familiarity |
| 27 | A date was considered without an encounter | A Dossier read later states that a companion was killed on it | Encounter 1 is offered on the next date with a mission |
| 28 | An open offer from a Dossier companion | He is known to be dead | The offer closes |
| 29 | A flight companion created on his third flight | Two more flights together | Familiarity 2 |
| 30 | An open encounter 4 | A Dossier read later states the pilot wounded | It takes no answer until he is back in service |
| 31 | Three machines took off and only the pilot landed | The date is considered | A man of that formation does not speak in encounter 5 |
| 32 | An airman written as `Fictional Birch (HA)`, absent from the ace files | Ten flights together | No companion |
| 33 | An observer, and a squadron of single-seaters | The first mission in a two-seater | He is created on that date |
| 34 | An observer in the story | The pilot flies single-seaters again | He speaks in no encounter, and his open offer closes |
| 35 | A new story, and a draw that brings nothing | The first date with a mission | An everyday encounter is offered |
| 36 | A date was considered without an offer, and the draw brings nothing | The next date with a mission | An everyday encounter is offered |
| 37 | A Dossier companion with an open offer | The pilot is transferred, and the next Dossier details other men | The offer closes, and he speaks in no other encounter |

## Open points for the maintainer

1. The changes to the approved contract, above all the men known only by name.
2. The exclusion of historical pilots. In a famous squadron it may leave few companions.
3. If the Dossier later details a man who is already a flight companion, he becomes a new person. Joining the two needs a real case first.
