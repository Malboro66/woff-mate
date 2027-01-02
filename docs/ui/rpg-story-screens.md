# Social RPG on the career window

Status: Approved by the maintainer on 2026-12-24. Built as step 11 of the [plan](../architecture/rpg-first-version-plan.md)

Date: 2026-12-24

Scope: it says how the first version of the
[RPG domain contract](../architecture/rpg-domain-contract.md) appears in the
[career window](career-desktop.md). By itself it authorizes no code, schema migration or issue, and it
approves no Product Gate. It covers the first use of the social RPG, which is the step that
adds activation, states, companions and Traits to the screen. Conversations are a later step,
and section 9 describes them.

## 1. Decisions

| Date | Decision of the maintainer |
|---|---|
| 2026-12-24 | The RPG appears inside the existing screens, not in a screen of its own. He chose it from two drawings. |
| 2026-12-24 | In the first version, a story that has begun cannot be stopped. The player is told before it begins. |
| 2026-12-23 | The window shows nothing that does not matter to a player. |
| 2026-12-23 | Interface text is in English. |
| 2026-12-24 | The application never generates text with AI. Its sentences are fixed and ship with it. |
| 2026-12-24 | Claude drafts the lines of the conversations, and the maintainer reviews them before they are used. |

These rules come from the contract and bind every screen below:

- The player reads words, never the numbers of a simulated state. Dates and counts of real
  flights are allowed.
- Simulated state is never presented as a game record.
- A fictional person is identified as created by WoFF Mate wherever the name appears.
- The window shows states and causes that it receives. It never calculates, ranks or infers them.

The [drawing](https://claude.ai/artifact/9BbFDn6Mi5aZS7P41szzjy) shows the intended look with an
invented career. Where the drawing and this document differ, this document wins.

| Drawing | This specification | Reason |
|---|---|---|
| "Three flights in three days" | "3 flights since 11 Apr 1917." | The count and the date come straight from the causes |
| Advice, such as "A day on the ground will help" | Left out | The window would be inferring a recovery |
| Links to a conversation | Left out until conversations exist | A button must not promise a missing function |
| Ground crew marked once, above the list | Marked with the name in every place | The contract requires it |
| "Being shot down cost you some heart" under `Steady` | No cause under a band at rest | The band does not need an explanation |
| Rank of a companion on ruled paper | On plain paper, above it | Rank is a game record |

## 2. One mark for the story: ruled paper

Plain paper holds what the game recorded. **Ruled paper**, like a page of a notebook, holds the
WoFF Mate story. Color alone never carries the difference.

| Token to add in `woff/ui_theme.py` | Value | Use |
|---|---|---|
| `color.decor.rule` | `#DED3BA` | Horizontal lines, 1 pixel, on `color.surface.paper-raised` |
| `size.rule` | 28 | Distance between lines, and line height of all text on ruled paper |

- Muted ink reaches 6.02:1 on the raised paper and 5.11:1 on a line. Ink reaches 13.32:1 on
  the paper.
- **Exception to UI V2:** a line is about 16% darker than the paper, beyond the 4% limit for paper
  texture. The lines are a mark with a meaning, not texture. The approval of this document
  covers the exception. A line within 4% would be almost invisible.
- Each story card ends with one line in `type.small`: `Part of the WoFF Mate story, not a game record.`
  It is text, so a screen reader reads it too. The cards of sections 4 and 8 and the error line of
  section 11 do not need it, because they speak of the story themselves.
- In high contrast mode the lines disappear and the text line stays.

## 3. Data that the window needs

The closed contracts in `woff/ui_contracts.py` do not change. As with decorations and squadron
members, new immutable views in `woff/career_views.py` carry what those contracts have no field
for. Names are indicative.

| View | Holds |
|---|---|
| `StoryStatus` | The activation date, or the one that would be used, and one of: career ended before the story, no campaign date, can begin, active, active with a newer ruleset available, ended after it began, unreadable |
| `PilotCondition` | For fatigue, morale and stress: the band and its causes, in order |
| `StoryChange` | One change since the last flying day: the subject, the band before, the band now, and one cause |
| `HeldTrait` | The Trait, the campaign date when it was gained, and its cause |
| `CompanionStory` | Stable identity, name for ground crew, whether fictional, role, the date when the relationship was frozen, if it was, up to two descriptors, regard band and causes, familiarity band, up to three memories |

- **Causes** come from `top_contributors` of the [trace](../architecture/rpg-domain-contract.md#explainability),
  already in order. Each one holds its kind, whether it raised or lowered the value, a date, the
  people of its event, the Trait when it is one and whether it is still held, and, for missions, how many and since when. The
  rules steps must supply this. The window only chooses the sentence for the kind.
- In `PilotCondition` and `CompanionStory`, the causes supplied for a band are only those that explain it: the ones that raised regard for
  `Friendly` and `Close`, that lowered it for `Cold` and `Hostile`, and none for `Neutral`. In the
  condition, `Rested`, `Steady` and `Calm` have none, `High` has those that raised morale, and every
  other band has those that made it worse. In `StoryChange`, the cause is the one that moved the
  value most in the direction of the change, whatever the band. If that was recovery or the return
  of regard to rest, the kind is recovery.
- A row of the members list and a `CompanionStory` are joined only by the stable identity of the
  member, never by name. `CareerMember` does not carry that identity today and must receive it.
- Every view belongs to one career and one Campaign World. A view with another owner is
  rejected, as in the closed contracts.
- Bands arrive as names, not numbers. No simulated number reaches the window, not even in a
  tooltip, an accessible name or a log.
- Reading stays read-only. Only the two actions of sections 4 and 8 and the answers of section 9 write, and they go through
  an application service, never through the connection that reads.

## 4. Beginning the story

**Question:** what is this, and do I want it? **Where:** Operations, below the statistics. Only
`woff_mate.py` shows it. `woff_desktop.py` stays read-only, so it shows a story that has begun
and offers neither this card nor the one of section 8.

```text
( ruled paper )
  Begin the squadron story
  After 6 Jan 1917, your companions remember what happens and form
  their own opinion of you. Your mechanic and the squadron adjutant
  join them. WoFF Mate creates those two, because the game does not
  record ground crew.
  Missions up to that date stay in your record, but nobody will
  remember them.
  Once begun, the story stays with this career.
  [ Begin the story ]  [ Not now ]
```

The date is the activation date that the service would use, the latest known campaign date.

In the first version the player cannot stop the story of a career after it begins, and the card
says so before the press.

| Situation | What appears |
|---|---|
| Can begin | The card above |
| `Not now` | The card closes for this career and does not return by itself. The Pilot Dossier shows the link `Begin the squadron story`, which opens the same card there. |
| No known campaign date | No card. The Dossier shows `The squadron story can begin after WoFF Mate reads a campaign date for this pilot.` |
| Career ended before the story began | Nothing, in any screen |
| While it begins | Both buttons are disabled, and the first reads `Beginning…` |
| It worked | The card is replaced by `The story has begun. Missions after {date} will count.` Focus moves to this text. |
| It failed | The card stays, with `The story did not begin. Your records were not changed.` Focus moves to this text, and `Begin the story` can be pressed again. |

- Beginning needs one press. It does not change any imported record.
- Nothing begins without the press. Opening the window, importing a mission or closing the card
  never activates a career.
- The choice `Not now` is a preference of the window, kept in a small file beside the database. It
  is not an RPG event.
- `{date}` is the activation date. A mission on that date itself does not count.

## 5. Operations: since your last flight

**Question:** what did that flight change? **Next:** open the Dossier or the companion.

```text
( ruled paper )
  Since your last flight
  Your nerves are uneasy   You are tired            Harold Finch is friendly now
  You were shot down on    You flew on 13 Apr 1917. You were shot down and
  13 Apr 1917. Before,     Before, you were         survived. Before, he
  you were calm.           rested.                  was neutral toward you.
  See how you are bearing up
  Part of the WoFF Mate story, not a game record.
```

- **What is compared:** the state now, and the state just before the latest campaign date with a
  counted mission. All flights of that date count together. Recovery in between is included.
- **Causes** on this card come only from the days compared. A flight before them is never counted.
- **What appears:** only changes of band, and Traits gained or lost. If nothing changed, the card
  is absent. No text says that nothing changed.
- **Order and limit:** the end of a goal, then Traits, then stress, morale and fatigue, then the squadron, then companions in the order of the
  Squadron screen. At most three. A link, `See 1 more change` or `See {n} more changes`, opens the rest in the same card.
- The card stays while the comparison shows a change. A later campaign date may remove it, because
  recovery counts. It is not a notification, has no counter and is not marked as read.
- **Recovery:** when time moved the value most, the cause is `This changed with time.`
- **After the career ends** the card is absent, whatever the last flight changed.
- A companion who died is never listed as a change of regard.

| Change | Title | Sentence after the cause |
|---|---|---|
| Fatigue | `You are {tired}` | `Before, you were {rested}.` |
| Morale | `Your spirits are {low}` | `Before, they were {steady}.` |
| Stress | `Your nerves are {uneasy}` | `Before, you were {calm}.` |
| Squadron | `The squadron is {subdued}` | `Before, it was {steady}.` |
| Goal | `You did what you set out to do.` or `You did not do what you set out to do.` | The goal, and no cause |
| Regard | `{Name} is {friendly} now` | `Before, he was {neutral} toward you.` |
| Trait gained | `New reputation: {Ace}` | None |
| Trait lost | `Reputation lost: {Braggart}` | None. The title stands alone, without a cause. |

For ground crew the name is followed by the role and origin in `type.small`:
`Your mechanic, created by WoFF Mate`. The name of a companion links to his page in Squadron. The
biplane drawing is absent while this card or the one of section 4 is present.

## 6. Pilot Dossier: condition and reputation

**Question:** how is my pilot, and what is he known for?

```text
[ identity card, plain paper, as today                             ]
[ statistics, as today                                             ]
( ruled paper )
  How you are bearing up
  Body                     Spirits                  Nerves
  Rested TIRED Worn        Broken Low STEADY        Calm UNEASY Strained
  Exhausted                High                     Overwrought
  2 flights since                                   You were shot down on
  12 Apr 1917.                                      13 Apr 1917.
  What you are known for
  Ace                      Veteran
  By 2 Apr 1917, five      You flew your fiftieth
  victories of this story  mission of this story
  had been confirmed.      on 21 Mar 1917.
  Part of the WoFF Mate story, not a game record.
[ latest mission, decorations, as today                            ]
```

**The scale in words.** All bands of a state appear in their fixed order. The current one is in
`type.heading-2` with a 3-pixel underline in `color.selection.paper`; the others are muted, in
`type.small`. The player sees how far the pilot is from the next band without a number or a bar.
The order comes from the [bands](../architecture/rpg-psychological-state.md#common-rules).

- At most two causes under each scale, one sentence each. With no cause, no sentence.
- While the pilot mourns, `You are mourning {name}.` comes first below `Spirits`, also in Operations and besides the two causes.
  The [rules of grief](../architecture/rpg-grief.md#on-screen) say whom it names.
- When he does not mourn and is not wounded, `The spirits of the squadron weigh on you.` or `The spirits of the squadron lift you.`
  takes that place while the squadron is not steady.
- **Traits** appear with the sentence of their cause. Without any Trait, the heading and the
  section are absent.
- When a career ends, `How you are bearing up` disappears, because a dead, captured or retired
  pilot has no condition to follow. `What you were known for` stays.
- Companions have no condition on screen in the first version.

**The goal** has a card of its own on ruled paper, below the condition, with the texts of the [personal goals](../architecture/rpg-personal-goals.md#on-screen).

- Without a goal, it lists the possible ones, as radio buttons with the last day beside each, or below it when space is short. `Set this goal` needs one marked.
- With a goal, it says how far he is, in words. `Give it up` asks once more in the same card, where `Keep it` goes back.
- While the choice is being kept, the buttons are disabled. Then the focus goes to the card, or to the sentence that says it failed, which also
  waits for the next visit when the player left the page.
- The mark stays when an import draws the page again. It goes when the player leaves the page.
- `woff_desktop.py` shows an open goal without buttons, and neither the list nor a goal that closed. The card is absent after the career has ended, and while the pilot is a prisoner.

## 7. Squadron: people and what they think

**Question:** who are these people to me?

```text
[ Squadron members, plain paper ]      [ Harold Finch. Lieutenant. ]
[ Name  Rank  Victories  Toward  ]     ( ruled paper: Reserved and methodical. )
[                        you  About ]  Toward you
[ Finch ...              Friendly   ]  Hostile Cold Neutral FRIENDLY Close
[ Ground crew, ruled paper       ]     You know each other well.
( Tom Birch             Friendly )     Why he is friendly
( Your mechanic,                 )     - You both lost Edward Marsh.
( created by WoFF Mate           )     - You were shot down and survived.
( Henry Lowe            Neutral  )     What he remembers
( Squadron adjutant,             )     The death of Edward Marsh     Vivid
( created by WoFF Mate           )       known by 28 Mar 1917
                                       The day you were shot down    Vivid
                                         13 Apr 1917
```

**List.** The existing list gains one column, `Toward you`, only while the story is active, or ended
after it began. Below the list, one line says
`Toward you is part of the WoFF Mate story, not a game record.`

| Person | `Toward you` |
|---|---|
| Companion with complete identity | The regard band |
| Career pilot, historical pilot | Empty, and nothing is read |
| Member without complete identity | Empty. He has no page. No text explains it. |
| Dead companion | Empty in the list. His page says `Toward you, until {date}` above the last band, with the date when his death became known. If his first known status was already dead, his page shows only the game records. |

**The squadron as a whole** has a card on ruled paper below the members: `The squadron is {subdued}.` and at most three causes, by the
[rules of squadron morale](../architecture/rpg-squadron-morale.md#on-screen).

**Ground crew** has its own card, on ruled paper, below the members. Each row has the name, then
`Your mechanic, created by WoFF Mate` or `Squadron adjutant, created by WoFF Mate`. They never enter the members list or a count.

**Page of a companion.** It opens from the name, as the profile of a historical pilot does today,
and has the same link `Back to the squadron`. In order:

1. On plain paper, the name and rank from the Dossier, or `Not available` without a rank, and the rest
   of his record there, with his badge and paper below. Without a story the page ends here. For ground
   crew this part is on ruled paper, with the role and origin of the list. What follows is on ruled
   paper for everyone, and starts with the descriptors: `Reserved and methodical.` With one,
   `Reserved.` With none, nothing. While he mourns somebody, `He is mourning {name}.` comes below them.
2. `Toward you`, with the scale in words of section 6.
3. While the relationship can still change, familiarity as a sentence: `You barely know each other.`, `You know each other.` or
   `You know each other well.`
4. `Why he is {friendly}`: at most three causes. Without a cause, the heading is absent. Once the
   relationship has stopped changing, `Why he was {friendly}`.
5. `What he remembers`: at most three memories, strongest first, with `Vivid`, `Clear` or
   `Faint`. A forgotten memory never appears. For a dead companion the block is absent.
6. The line of section 2.

The Values of a companion are never named or hinted at in a label. When the Traits of the pilot
change his regard, the cause is `Your reputation counts with him: {Ace}.` or
`Your reputation counts against you: {Braggart}.` If the pilot no longer holds the Trait but its effect
remains, the cause is `Your past reputation still weighs: {Braggart}.`

The page replaces the list at every width, as the historical profile does. The scale of a pilot
whose career ended has the same heading as that of a dead companion: `Toward you, until {date}`.

## 8. Moving to newer rules

When a newer ruleset exists for an active career, Operations shows a card on ruled paper:

| Part | Text |
|---|---|
| Title | `The squadron story has new rules` |
| Body | `WoFF Mate can replay your story with them. What happened stays the same, but your condition and what your companions think of you may change. A backup is made first.` Then `From now on, losing a companion who was close to you weighs on you for longer. Others mourn him too, and may come to talk to you about him.` and `From now on, the squadron has spirits of its own. Losses lower them, victories raise them, and some of what you say to the men counts too.` and `From now on, you can set your pilot a goal. What comes of it counts for his spirits.` A story reads only about the rules that it does not have yet. |
| Actions | `Use the new rules`, `Keep the current rules` |
| It worked | `Your story now uses the new rules.` |
| It failed | `The rules were not changed. Your story is as it was.` |

`Keep the current rules` closes the card until another ruleset appears. The Dossier then keeps the
link `Use the new story rules`. The change never happens by itself. While it is made, the first
button reads `Changing…`. Until then the screens show the stored states, without
`Since your last flight`, because the day before cannot be calculated with other rules.

## 9. Encounters

Built as step 15 of the plan, by the [definition of the encounters](../architecture/rpg-encounters.md),
which holds every rule and line. The maintainer approved the lines on 2026-12-26, and a
test keeps the ones that ship equal to the definition.

**Operations.** One card on ruled paper, before `Since your last flight`, says who waits: `{Name} wants a word`,
at most three, the oldest first, each with the button `Hear him`. The mechanic and the adjutant keep
`created by WoFF Mate` below the name. The page of a companion has the same button while he waits.

**Everywhere else.** While somebody waits, the navigation reads `Operations (1)`, with the number of men, and
its accessible name says who. The report of a mission, which opens by itself after a flight, has the same card
above it. When somebody new waits, the taskbar button of the window asks for attention once.

**Page of an encounter.** It replaces the content of the screen that opened it.

```text
( ruled paper )
  Tom Birch
  Your mechanic, created by WoFF Mate

  "His opening"
  Your answer is final.
  [ "First answer" ]
  [ "Second answer" ]
  "Third answer"
  You are too exhausted for this.
  Not now
  Part of the WoFF Mate story, not a game record.
```

| Situation | What appears |
|---|---|
| An answer that the condition closes | Its words in muted ink, without a button, and the reason below |
| While the answer is kept | The buttons are disabled, and `He is listening…` replaces `Your answer is final.` |
| Kept | The answer under `You`, his reply under his name, and `Go on`. Focus moves to the reply. |
| Not kept | `Your answer was not kept. Your records were not changed.` Focus moves to this text, and he can be answered again. |
| `Not now` | Back to the screen below. He still waits. |
| The offer closed meanwhile | The screen below, without him |
| Pilot wounded or on leave | No card. It returns with him, if the offer is still open. |
| `woff_desktop.py`, or a story with older rules | No encounter |

The window never says what an answer will change. Afterwards, the usual causes do.

**Men who fly with you.** One card in Squadron, below the ground crew, only when there is somebody. Below
the title, `Known to WoFF Mate by name, from your flights`. Those of the last 14 days come first. The
others stay, with `You have not flown together lately.` From the date on which a Dossier details the
same name, only the man of the Dossier appears. His page has no rank and no plain paper.

## 10. Sentences

The sentences are fixed and ship with the application. None is generated while it runs. A sentence
states only what its event holds: no place, enemy, manner or witness.

The game does not date a wound, a death or most decisions. Their event has the date when the fact
was first known, so their sentence says `by {date}` and never `on {date}`.

| Kind of cause | For the pilot's condition | For a companion's regard | As a memory |
|---|---|---|---|
| Missions, one | `You flew on {date}.` | | |
| Missions, several | `{n} flights since {date}.` | | |
| Dangerous task | `You flew a dangerous task on {date}.` | | |
| Shot down | `You were shot down on {date}.` | `You were shot down and survived.` | `The day you were shot down` |
| Crash landing | `You crashed on landing on {date}.` | | |
| Forced landing | `You were forced to land on {date}.` | | |
| Aircraft damaged | `Your aircraft was damaged on {date}.` | | |
| Enemy contact, certain | `You met the enemy on {date}.` | | |
| Enemy contact, probable | `You probably met the enemy on {date}.` | | |
| Machines that did not return | `Probably not every machine of your formation came back on {date}.` | | |
| Claim submitted | `You claimed a victory on {date}.` | | |
| Claim confirmed | `Your victory had been confirmed by {date}.` | `Your victory was confirmed.` | `Your confirmed victory` |
| Claim rejected | `Your claim had been rejected by {date}.` | `Your claim was rejected.` | |
| Companion killed | `{Name} had been killed by {date}.` | `You both lost {Name}.` | `The death of {Name}` |
| Companion missing | `{Name} was missing by {date}.` (squadron) | | |
| Companion captured | `{Name} had been captured by {date}.` (squadron) | | |
| Companion wounded | `{Name} had been wounded by {date}.` (squadron) | | |
| Victory of the formation | `Your formation reported a victory on {date}.` (squadron) | | |
| Pilot wounded | `You had been wounded by {date}.` | `You were wounded.` | `Your wound` |
| Pilot promoted | | `You were promoted.` | |
| Another companion wounded | | | `The wound of {Name}` |
| Own wound | | | `His own wound` |
| Own promotion | | | `His promotion` |
| Simulated minor injury | `You were bruised on {date}.` | | |
| Aftermath, by draw | `You slept well after {date}.`, `You slept badly after {date}.`, `Good news after {date}.`, `Bad news after {date}.`, `{date} came back to you.` | | |

- `You were promoted.` serves both when it raised and when it lowered his regard. The window never says
  that he was not promoted, because a missing rank proves nothing.
- The date of a memory appears after its text, in muted ink: `13 Apr 1917` for the day the pilot was
  shot down, and `known by 28 Mar 1917` for the others.
- Dates follow the format of the window, `13 Apr 1917`.
- `{n}` counts every flight since that date, also one that did not change that state.
- Causes or memories that would read the same are told once.
- A kind without a sentence is a defect. The window leaves that cause out and logs the kind. It
  never shows an internal name.

| Trait | Shown as | Cause |
|---|---|---|
| Veteran | `Veteran` | `You flew your fiftieth mission of this story on {date}.` |
| Ace | `Ace` | `By {date}, five victories of this story had been confirmed.` |
| Survivor | `Survivor` | `By {date}, you had survived five hard landings in this story.` |
| Hardened | `Hardened` | `By {date}, dangerous tasks made up at least half of your last ten flights with a known task.` |
| Braggart | `Braggart` | `By {date}, most of your last five decided claims had been rejected.` |

"Of this story" is needed because only events after activation count, and the statistics above show
the whole career. The sentences of Good Comrade and Aloof, and those of a talk as a cause or a memory, are in the [definition of the encounters](../architecture/rpg-encounters.md#words-around-the-encounter).

## 11. States of the screen

| Situation | What appears |
|---|---|
| Loading, missing or failed screen | The notices of [Operations Room screens](operations-room-screens.md), and no story card |
| Story active, no counted flight yet | The states as calculated: at rest if nothing happened, but a Dossier may already have changed them. No `Since your last flight`. |
| Pilot status unknown | The states as calculated. No text about the status is added. |
| Story could not be read | One line on ruled paper in place of the first story card of each screen: `The squadron story could not be read. Your records were not changed.` with `Try again`. The game records above stay visible. |
| Story being rebuilt by an import | The last complete state. A half-built one is never shown. |
| Career without the story | The window is as it is today, apart from section 4 |

## 12. Keyboard, screen reader and narrow windows

- A story card is a group whose accessible name is its title. Reading order is the order above.
- The scale in words is **one** item: `Body: Tired. Second of four, from Rested to Exhausted.` The
  other words are not read one by one, so the current state cannot be mistaken.
- `Toward you` reads as `Toward you: Friendly`. Empty cells are skipped.
- Tab order: existing controls, then the links and buttons of the story card in reading order.
  Opening a companion moves focus to the page. `Back to the squadron` returns it to the same name.
- Nothing is announced by itself when a refresh changes a story card.
- Under 1056 of content width, the three states stack in one column. Under 720, `Toward you` moves
  to the second line of each person. Scales may wrap between words, never inside one.
- At 680 x 520 and at 200% there is no horizontal scrolling.

## 13. Acceptance criteria

| ID | Criterion |
|---|---|
| S1 | A career without the story renders the same widgets as before, apart from the card, link or text of section 4. |
| S2 | No path other than `Begin the story` creates a world. A failed attempt leaves the database unchanged. |
| S3 | No visible text, tooltip, accessible name or log line contains the value of a simulated state. |
| S4 | Each story card, apart from those that section 2 exempts, has the line of section 2 exactly once. |
| S5 | Wherever the name of the mechanic or the adjutant appears, `created by WoFF Mate` is part of the same block. They appear in no count, member list or statistic. |
| S6 | With no change of band and no Trait change, `Since your last flight` is absent. With five changes, three appear and the link says `See 2 more changes`. With four, `See 1 more change`. |
| S7 | Two flights on one date are compared with the state before that date. |
| S8 | For each band of each state and of regard, exactly one word is marked, in the fixed order. |
| S9 | A member without complete identity has an empty cell and no page. |
| S10 | After the pilot dies, is captured or retires, the condition block and `Since your last flight` are absent and the Traits remain. |
| S11 | A view that belongs to another career or world is rejected and never drawn, including for two pilots of the same name. Two companions of the same name each show their own regard, causes and memories. |
| S12 | Every cause kind and Trait of the ruleset, apart from those of encounters, has a sentence. An unknown kind is left out and logged. |
| S13 | A failure to read the story leaves every game record of the screen visible. |
| S14 | Contrast on ruled paper is at least 4.5:1 for all text, including where a line passes. |
| S15 | The accessible name of a scale states the band, its position and both ends. |
| S16 | A wound first stated by a later Dossier never produces a sentence with `on {date}`. |
| S17 | A pilot shot down and captured is never said to have come back. |

Captures use an invented career. No capture with real data enters the repository.

## 14. Open points

| Point | Who decides |
|---|---|
| Titles and names of the ground crew for each service. "Mechanic" and "adjutant" are used here in English. The titles and names are in [RPG Ground Crew](../architecture/rpg-ground-crew.md). | Approved by the maintainer on 2026-12-24 |
| The two actions that write need Gates A and B or an explicit exception. | The maintainer gave the exception on 2026-12-24, for step 11 of the plan only. Gate A was approved on 2026-12-31; Gate B is not approved. |
| Pronouns in the sentences follow the contract, which calls companions "he". | Maintainer |
| Reading these screens with a screen reader and in high contrast on Windows was not tested. | Check in the playtest |

The War Diary, Missions and Reports do not change with this document. `woff-query` and
`diagnostico.py` show the same states in words, without their causes.
