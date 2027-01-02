# Operations Room screens: shell, OPR-01, DOS-01 and MIS-01

Status: Implementation specification for the fixture-backed desktop

Date: 2026-12-23

This document turns the maintainer-approved proposal into buildable screens. It applies the [UI V2 visual system](ui-v2-visual-system.md), the [state matrix](screen-state-matrix.md) and the [application contracts](application-contracts.md) without changing them. It covers synthetic data only. Live data still depends on Product Gates A and B.

## 1. Decisions

The maintainer (Sebastian) approved the proposal on 2026-12-23, with all interface text in **English** and First World War aviation as the only theme. Three items go beyond UI V2 and were approved with it:

| Addition | Limit |
|---|---|
| Generic biplane technical drawing | Only in empty space on Operations (`ready`) and in `error`. It never represents the pilot's aircraft. |
| Source Serif 4, OFL, for headings | Also statistic values and mission titles, as in the approved images. |
| Lighter control border `#7E8C84` | 3.75:1 on felt and 4.60:1 on the shell. Not used on paper, where it reaches only 2.50:1. |

Where the approved images and a contract disagree, the contract wins:

| Image | This specification | Reason |
|---|---|---|
| "Where this career stands now." | "Where this career stands." | The view can be stale. |
| "Every recorded flight" | "Recorded flights" | The list holds only what the source supplied. |
| `—` for an unknown count | `Unknown`, `Hidden` or `N/A` | A dash hides the difference between them. |
| "Returned with one claim" | "Returned. 1 claim, 0 confirmed." | `result` is free text and cannot be woven into a sentence. |
| Paper fibers darken the surface by about 10% | At most 4% | UI V2 material limit. |
| Diary excerpt in serif | `type.body` sans | UI V2 uses sans for long text; one font file is enough. |

## 2. Tokens

Put every token in **`woff/ui_theme.py`**, module `presentation` in `docs/architecture/project-graph.yaml` (add it to that module's `paths`). Both desktop windows may import it; the preview must not import `p0_desktop`.

- It imports nothing from Qt or from the rest of `woff`. The text `PySide6` must not appear in it, even in a comment, because a test rejects it in `woff/*.py`.
- It holds the UI V2 tokens under their existing names, the additions below, and a function that returns the shared stylesheet text for given font families.
- Neither `window.py` keeps a color, font size or spacing literal.
- Fonts, painting and the biplane need Qt and stay in `woff/p0_desktop/`. The preview adopts tokens and stylesheet only: flat paper, no drawing.

| New token | Value | Use |
|---|---|---|
| `color.border.control` | `#7E8C84` | Buttons and selectors on felt or shell. |
| `color.selection.paper` | `#7D5A18` | Selected-row marker; same value as `color.focus.inner`. |
| `color.decor.line` | `#5E6E65` | Biplane on Operations. In `error` use `color.border.dark`. |
| `color.surface.paper-dim` | `#DCCBA6` | The band of a month in the mission log and in the War Diary. |
| `color.paper.confirmed` | `#24502F` | The answer "Confirmed" on paper. |
| `color.paper.rejected` | `#8A2B1D` | The answer "Rejected" on paper. |
| `color.map.airfield` | `#2F5B7C` | The star of the airfield on the Campaign Map. |
| `color.wood.dark` | `#271911` | Grain of the wooden rail, with the next two. |
| `color.wood.mid` | `#2A1B13` | |
| `color.wood.light` | `#301F16` | |
| `color.wood.text` | `#D8CBB4` | Destinations on the wood that are not open. |
| `color.brass.rim` | `#8B7341` | Edge of the brass plate. |
| `color.brass.shadow` | `#6B5733` | Rivets and divider of the plate, rim of the pins, edge of the rail. |
| `color.decor.rule` | `#DED3BA` | Lines of the ruled paper, in the [squadron story](rpg-story-screens.md) only. |
| `size.rule` | 28 | Distance between those lines. |
| `border.marker` | 3 | Left edge of navigation, notices and the selected row. |
| `size.control`, `size.nav`, `size.row` | 40, 44, 48 | Minimum heights. |

| Type | Size / line height | Weight | Intended use |
|---|---:|---:|---|
| `type.day` | 44 / 48 | 600 | The day in the margin of the War Diary. |
| `type.entry` | 22 / 30 | 600 | Title of a diary entry; name on the pilot card. |
| `type.plate` | 15 / 20 | 700 | The brass plate. |
| `type.stamp` | 13 / 20 | 700 | Stamps. |

Text on screen must reach its token size: body text is 16 logical pixels, not the 12 produced today when the shell font size does not reach child labels. Headings use Source Serif 4 SemiBold, then Georgia, then the system serif. The plate and the stamps use Roboto Slab Bold, then Rockwell, Georgia and the system serif; `woff/assets/fonts/` holds both files with their licenses. Other text uses Segoe UI, then the system sans-serif. A missing font never stops startup.

### Materials (one decision each, following #131)

| Material | Decision |
|---|---|
| Paper | Procedural: a seamless 256-pixel tile, fixed seed, generated once per run. Every pixel, fibers included, stays within 4% of the relative luminance of `color.surface.paper`. |
| Felt | Flat `color.surface.felt`. |
| Brass | Flat `color.accent.brass`. |

No raster file is added. At the 4% limit, muted ink on paper keeps 5.19:1. Canvas and wood are not used now.

### Biplane drawing

Front view, line only, drawn by the toolkit; no caption, marking, nationality or type. It ignores the pointer, takes no focus and is absent from the accessibility tree. Draw it only when at least 360 x 220 is free below the content. It never creates scrolling and is the first thing removed when space is short.

## 3. Shell (`APP-00`)

**Question:** which career am I looking at, and where can I go?

```text
+-----------+--------------------------------------------------+
| WoFF Mate | Career [ name, service, squadron (WoFF Pilot 2) ] |
| Operations|                       Synthetic data, read-only   |
| Dossier   |--------------------------------------------------|
| Missions  | Title                                            |
| Squadron  | Purpose                 Coverage and observation |
| War Diary | Notice, when there is one                        |
| Reports   | Content                                          |
| Data &... |                                                  |
+-----------+--------------------------------------------------+
| OPR-01 · Synthetic · pilot-ready · ready · current   [state]  |
+--------------------------------------------------------------+
```

- **Rail:** 256 wide, dark wood drawn with a gradient and a brass edge, items `size.nav` high with 20-pixel icon and text. The current item has a brass marker, the color of the page behind it, filled icon and weight 600.
- **Context bar:** felt, padding `space.3` by `space.8`. The selector shows `{display_name}, {service}, {squadron} (WoFF Pilot {source_slot})` from `CareerOption`; its value is `pilot_id`. The part in parentheses appears only when another career has the same name; if the slot is then unavailable, end with `(career {pilot_id})` so that namesakes stay distinct. Omit an unavailable service or squadron here; the Dossier explains it.
- **Brass plate**, for a stored career: at the right of the context bar, the last base that the game stated and the day of the career, `Bailleul | 15 August 1917`. Only the day without a base, nothing without a day. The region is left to the service record. The compact bar leaves the plate out. While the campaign is being read, `Reading your campaign…` stands beside it. A bar without room for all of it drops that note first, then the base, which stays in the tooltip.
- **Purpose of a stored career:** on the line of the title where it fits, otherwise below it.
- **Page header:** `type.display` title, then `type.small` purpose. On Operations and Missions the coverage line sits at the right of the purpose.
- **Demonstration strip:** full width under rail and content, graphite, `type.small`, 32-pixel selector. Text: `{screen ID} · Synthetic · {case ID} · {state} · {freshness}`. It keeps the selector labelled `P0 FIXTURE STATE` and replaces the line under the title and the second row of the context bar. It is visible in every state.
- **Page spacing:** margins `space.8`, gaps `space.6`, card padding `space.6`, radius `radius.card`. Opening size 1440 x 900, limited to the available screen.

**Coverage line** (`envelope.completeness`, `envelope.observed_at`): `Complete record.` or `Partial record.`, then `Observed 1 Jan 2026, 11:59 UTC.` or `Observation time unknown.` Omit it in `loading`, `missing` and `error`, and in `stale/unavailable` when no record is retained: there is nothing that could be complete.

### Focus and keyboard

Tab order: skip to content, career, six destinations, Data & System Status, fixture state, page controls in reading order, exceptional actions. This keeps the order that the adoption probe checks.

- `Skip to content` stays first and is painted only while focused, over the brand row. It takes no layout space and moves focus to the page heading.
- Up and Down move within the rail; Space activates. Escape closes a selector.
- Navigation, career change and `Retry view` move focus to the page heading once. Changing the fixture state keeps focus on that selector.
- One exception: when a return to a page restores a scroll position that hides the heading, focus goes to the scroll area instead, named `{title} content`, so that the outline stays on screen.
- A link that opens one record (`Open mission`, `Open diary entry`) moves focus to that record instead of the heading.
- Focus is a 2-pixel outline: `color.focus.outer` on dark, `color.focus.inner` on paper. It is separate from the selected-row marker.
- Keep the existing accessible names, including `Select synthetic career` and `P0 fixture state`. Each field reads as `{label}: {value}`.

### Narrow windows and 200%

Widths are logical. "Content" is the window minus rail and margins.

| Condition | Change |
|---|---|
| Window under 1000 | Rail 184 or the brand width if larger; margins `space.6`; the system item wraps to two lines; the closed selector shows only `{display_name}`, with `(WoFF Pilot {slot})` for namesakes, its list shows everything; the bar drops `Synthetic data, read-only`, which the strip still states; the strip may take two rows. |
| Content under 1056 | Dossier statistics in 3 columns; mission panel below the table. |
| Content under 944 | Operations of a stored career in one column. |
| Content under 720 | One column; statistics in 2 columns; portrait 104 x 130; `In the air` and `Claims` columns hidden; the months of the War Diary hidden; each of the last flights on three lines. |

At 680 x 520 the page scrolls vertically, never horizontally. A word wider than its column breaks inside the word. Nothing is inserted into the text, so reading, selecting and copying stay exact. At 200%, a 1920 x 1080 display gives 960 x 540, so the narrow layout applies.

## 4. Showing values

Zero, unknown and unavailable are three different messages.

| `FieldValue` | Text | In a table count or result |
|---|---|---|
| Known, including `0` | The value | The value |
| `UNKNOWN` | `Unknown` | `Unknown` |
| `SOURCE_CONFLICT` | `Unknown — source conflict` | `Unknown` |
| `REDACTED` | `Hidden` | `Hidden` |
| `NOT_SUPPLIED` | `Not available` | `N/A` |
| `UNSUPPORTED`, `UNREADABLE`, `TRUNCATED` | `Not available — unsupported`, `— unreadable`, `— incomplete` | `N/A` |

A shortened cell carries the full text as accessible text and tooltip. The panel also shows it in full. Unavailable statistics use `type.body`, not `type.stat`.

- **Dates:** `17 Apr 1917` and `06:10`, English month names regardless of system language. Mission times are shown as supplied, never converted to local time.
- **Flight time:** 0 is `0 min`, 45 is `45 min`, 65 is `1 h 5 min`, 90 is `1 h 30 min`.
- **Claims phrase:** `1 claim, 0 confirmed`; plural `2 claims`. If either count is unavailable: `Claims: {text}. Confirmed: {text}.`
- **Service** (`affiliation`): `RFC` is `Royal Flying Corps (RFC)`, `RNAS` is `Royal Naval Air Service (RNAS)`, `RAF` is `Royal Air Force (RAF)`. With a nation but no service, the caption is **Country** and the value `Germany`. With neither: `Unknown`. An unsupported nation: `Not available — unsupported`. Never print `None`.

## 5. State notices

One notice per page, directly below the header: felt, `border.marker` edge, 24-pixel `ui_state_*` icon, `type.heading-2` title, `type.small` body. Its text stays selectable and its frame keeps the object name `notice`. Icon and edge share one color; the title always states the condition.

Body lines are the contract messages (`warnings[].message`, `failure.message`), each once and verbatim, followed by the extra line below when there is one.

| State and reason | Color, icon | Title | Extra line | Actions |
|---|---|---|---|---|
| `loading` | info, `information` | `Loading {view}.` | None | None |
| `ready`, no warnings | No notice | | | |
| `ready`, `source_conflict` | warning, `partial` | `Sources disagree` | None | `View data status` |
| `ready`, `partial_record` | warning, `partial` | `Partial record` | None | `View data status` |
| `ready`, `redacted_fields` | info, `information` | `Some details are hidden` | None | None |
| `ready`, `freshness_unknown` | warning, `stale` | `Age of this record unknown` | None | None |
| `empty` | info, `information` | `{empty text}` | `The source was read and returned no records.` | None |
| `missing`, `career_not_selected` | info, `information` | `Select a career` | `Choose a career above to open this view.` | `Select career`, focuses the selector |
| `missing`, `source_missing` | warning, `information` | `No source for {view}` | `This synthetic career has no source for this view.` | `View data status` |
| `source_unavailable` | warning, `stale` | `{View} not available` | `No current value is inferred.` | OPR-01: `Retry view`; all: `View data status` |
| `source_truncated` | warning, `partial` | `{View} incomplete` | None | Same as above |
| `source_unsupported` | warning, `information` | `{View} format not supported` | None | Same as above |
| `source_unreadable` | error, `error` | `{View} could not be read` | None | Same as above |
| `snapshot_expired` | warning, `stale` | `This is an older record` | `Observed 31 Dec 2025, 12:00 UTC.` | Same as above |
| `error`, `query_failed` | error, `error` | `The {view} could not be loaded` | `Your records were not changed.` | `Retry view`, `View data status` |
| `error`, `request_timeout` | error, `error` | `The {view} took too long to load` | `Your records were not changed.` | Same as `query_failed` |
| `error`, `request_cancelled` | info, `information` | `Loading was cancelled` | None | `View data status` |

If a ready view has several warnings, use the first matching title in the order above and list every message. A retained `source_unavailable` record also shows its observation time.

| | `{view}` | `{empty text}` |
|---|---|---|
| OPR-01 | `operations overview` | `No operations recorded in this synthetic view.` |
| DOS-01 | `pilot dossier` | `No pilot dossier entries recorded in this synthetic view.` |
| MIS-01 | `mission log` | `No missions recorded in this synthetic view.` |

SQD-01, RPT-01 and SYS-01 keep their content; JRN-01 follows [War Diary](#war-diary-jrn-01). All four keep their empty texts and use the same notice with `squadron roster`, `war diary`, `report library`, `data status`.

- Actions share one left-aligned row, at natural width. They follow the notice when there is no content and follow the content when a record is retained.
- Announce title and body once when the state changes, without moving focus.
- `Retry view` replaces `Retry fixture view`. In this demonstration it opens the ready example; its accessible description says so. It never repairs data.
- `loading`, `missing` and `error` show no value from the previous view. SYS-01 never offers `View data status`, and its `source_missing` line is `This synthetic view has no source.`

## 6. Operations (`OPR-01`)

**Question:** where does this career stand? **Next:** open the latest mission. **Purpose text:** `Where this career stands.`

```text
[ Latest mission            | Career identity               ]
[ Dawn patrol               | Pilot      Synthetic Pilot... ]
[ 17 Apr 1917 at 06:10. ... | Squadron   Synthetic Squad... ]
[ Open mission              | Status     Active             ]
[ Missions | Flight time | Claims | Confirmed victories     ]
                    (biplane, if space)
```

| Order | Content | Source in `OperationsSnapshot` |
|---|---|---|
| 1 | Latest mission: title `type.display`; `{date} at {time}. {result}. {claims phrase}.` | `recent_missions[0]`: `title`, `occurred_at`, `result`, `claims`, `confirmed_victories` |
| 2 | Pilot, Squadron, Status | `pilot.display_name`, `pilot.squadron_label`, `pilot.status` |
| 3 | Four statistics, `type.stat` over `type.small` | `statistics.missions`, `flight_minutes`, `claims`, `confirmed_victories` |

The paper card splits 3 to 2. `Latest mission` and `Career identity` are small labels above each side. Omit any block whose contract object is `None`.

**No recent mission** (`recent_missions` empty, view `ready`): title `No recent mission in this overview`, `type.heading-2`; body `The mission log may still list earlier flights.`; link `Open mission log`. Do not say that no mission was flown: the statistics may show otherwise. This is what the current catalog shows. In `empty`, show only the supplied identity.

**Open mission** goes to MIS-01 with that `mission_id` selected, visible and focused. It is the interim route until MIS-02 exists. Match by ID only. If a log with records lacks that ID, whether `ready` or retained in `stale/unavailable`, select nothing and show a warning notice with the `information` icon: `Mission not found in the log`, body `The overview lists it, but this log does not.`, action `View data status`. Never select another mission in its place. If the log has a state notice of its own, its title and lines follow as body lines of this same notice. A log without records keeps its normal state notice.

**Showing the filled case:** the catalog and `fixtures.py` stay unchanged. Tests pass `P0Window(fixtures=...)` an object with the same `careers` and `snapshot(screen, career_id, state)` interface that returns in-memory contracts with synthetic missions. Captures use the same object with case ID `in-memory-demo`, still labelled Synthetic. The normal application does not.

### Operations of a stored career

The synthetic catalog keeps the layout above. A stored career shows, in this order:

```text
[ Latest mission, its facts | map of the flight ] [ photo, name, rank ]
[ Open mission report       |                   ] [ four statistics   ]
[ o Last flights                              o ] [ How you are       ]
[ 15 Aug 05:30 Line Patrol  Completed 1 h 12 min] [ bearing up        ]
[ Open the mission log                          ] [ Who wants a word  ]
```

- **Latest mission:** title, day and time, result, then aircraft, time in the air, airmen who flew with the pilot and claims. The airmen are left out when no file named them: that is not a count of zero. The map is the one of the Campaign Map, still, with the airfield, the planned route, the target and the front line. The simulator's picture is read after the page is on screen. A flight without a place shows the biplane drawing.
- **Pilot:** the photo chosen in the game or the neutral tile, name, rank, squadron and status. A dead or retired pilot keeps the same card.
- **Last flights:** the five newest on a pinned board. The name opens the report. A result that tells a loss is colored; the words already say it. A stamp repeats the answer of headquarters.
- **How you are bearing up:** only with the squadron story, on its ruled paper, with whoever wants a word below. Without it the board takes the whole width. The offers of the story and what changed since the last flight stay below.

## 7. Pilot Dossier (`DOS-01`)

**Question:** who is this pilot, and what does the record confirm? **Next:** open the latest mission. **Purpose text:** `Who this pilot is and what the record confirms.`

```text
[ portrait | Career identity                               ]
[ 200x250  | Synthetic Pilot Aster                         ]
[          | Service            | Squadron                 ]
[          | Status             |                          ]
[          | Complete record. Observed ...                 ]
[ Missions | Flight time | Claims | Confirmed | Skill | Reputation ]
[ Latest mission                        | Decorations      ]
```

| Order | Content | Source |
|---|---|---|
| 1 | Name `type.display`; Service, Squadron, Status | `PilotDossierSnapshot.pilot`: `display_name`, `affiliation`, `squadron_label`, `status` |
| 2 | Portrait, 4:5, sharp at the screen's pixel ratio | Asset mapping only: the exemplar for `pilot-ready`, otherwise the neutral tile with `Portrait unavailable` |
| 3 | Six statistics, in the order drawn | `PilotDossierSnapshot.statistics` |
| 4 | Latest mission and `Open mission` | `OperationsSnapshot.recent_missions[0]` |
| 5 | Decorations | No contract |

- **Latest mission** is not in the Dossier contract. Read the Operations snapshot for the same `pilot_id`, only when both are `ready` and both owners equal the active career. Otherwise omit the block; Operations explains the gap.
- **Decorations** appears once: `Not available. The current source does not provide this record.` It stays because a player expects medals here, and silence would read as "none". Do not add blocks for rank, aircraft or career events, and never write `None recorded` for any of them. A stored career ([career desktop](career-desktop.md)) lists its imported awards here, or says `No decoration in the imported record.`
- Decorations and Latest mission appear only in `ready`. If one is omitted, the other takes the full width. `empty` shows only the identity card.
- **The pilot's papers**, for a stored career: the birth and the document of the pilot stand between Squadron and Status, and the biography is a card of its own under the identity. A link opens the page where the player writes them, in place of the dossier. A window that cannot write has no link. See [the pilot's papers](../pilot-papers.md).
- Portrait accessible name: `Portrait of {display_name}` or `Portrait unavailable`. The portrait is not a focus stop.

## 8. Missions (`MIS-01`)

**Question:** what happened on each flight? **Next:** pick a flight and read its details or diary entry. **Purpose text:** `Recorded flights, newest first.`

```text
[ Date | Time | Mission | Result | In the air | Claims ] [ map of the flight ]
[ April 1917                      2 flights, 2 h 5 min ] [ Dawn patrol       ]
[ 17 Apr  06:10  Dawn patrol  Returned  58 min  None   ] [ Result ...        ]
[ 16 Apr  15:40  Line patrol  Returned  1 h 7 min  None] [ From the war ...  ]
```

| Column | Width | `MissionSummary` field |
|---|---:|---|
| Date, without the year | 84 | `occurred_at` |
| Time | 60 | `occurred_at` |
| Mission, `type.heading-2` | Rest, at least 200 | `title` |
| Result | 122, so that the recorded `Completed` fits | `result` |
| In the air, for a stored career | 96 | The recorded duration of the flight |
| Claims | 126 | `claims`, `confirmed_victories` and the claims book |

**Table.** One native table view over a read-only model that holds `MissionsSnapshot.missions`. No widget per row or cell, fixed row height `size.row`, fixed column widths, nothing measured from all rows. Cells use `type.body`; unavailable counts and results, and every cell under 720 except the title, use `type.small` so that no word is cut. Keep the contract order; headers do not sort. The selected row has raised paper, a marker and weight 600. Cell padding is `space.2`, and `space.4` before the date. Under 720, Date, Time and Result become 72, 56 and 96, the Mission minimum no longer applies, and a line below the table says `Claims are shown below for the selected mission.` A title stays on one line, supplied line breaks included; a long one ends in an ellipsis and appears in full in the panel. A selected row that is on screen stays on screen when the window is resized.

**Months.** The first row of each month is taller by `size.nav` and draws the band of the month above itself: `August 1917` and `9 flights, 10 h 15 min`. The time is left out unless every flight of the month states its own. The band is no row: neither the keys nor the counts know it.

**Claims.** `None`, a stamp such as `1 confirmed` or `1 rejected`, or `1 waiting`. While no answer of the career is known, only `1 claim`. A flight with two different answers has them in words, whole in the tooltip and in the panel. A result that tells a loss uses `color.paper.rejected`.

**Days without flying.** Between two missions, before the first one or after the last one, one row over all columns for each period on which the simulator cancels operations and no flight is recorded: `type.small` italic in the muted ink, the days, then `No flight.` and the simulator's own words. It is not a mission: the keys pass over it, a click does nothing, and the table name does not count it. A leave has the same row, with `On leave for 48 hours. Back on 24 Jul 1916.`, or `Went on leave.` when its end is not known.

**Selection.** The first row starts selected, without taking focus. Selection is a `MissionId` held by the view, not a row number: two missions may share date, time and title. Leave the contract's `selected_mission_id` empty, because it means a detail view. A new snapshot of the same career keeps the ID if present, otherwise the first row. Changing career clears it.

**Keyboard.** Tab enters the table once and leaves it once. Up, Down, Page Up, Page Down, Home and End move the row and update the panel at once. Enter does nothing in this phase. Table name: `Mission log, {n} missions`. Each cell is read with its column header.

**Panel.** Paper card, 350 wide beside the table, or full width below it with a table of up to six rows. Accessible name `Selected mission: {title}, {date} at {time}`. It shows the map of the flight when it has a place, the title (`type.heading-1`), date and time, `Aircraft`, `Result` and `Flew with you`; under 720 also `In the air` and `Claims`. Its last link is `See it on the campaign map`, or `Open the campaign map` for a flight without a place. With nothing selected: `Select a mission to see its details.` It updates without an announcement, since the row is already read.

**War diary excerpt: included.** `DiaryEntryView` already carries `mission_id` and `pilot_id`, and `WarDiarySnapshot` rejects entries from another owner, so no new contract is needed. Rules:

1. Read `JRN-01` for the active career once per mission snapshot, only in `ready`, and index its entries by `mission_id`.
2. Use it only if the diary's `pilot_id`, the log's `pilot_id` and the active career are equal, and the diary is `ready` or `empty`.
3. Match by `mission_id` only. Never match by date, time or title.

| Case | Text under `From the war diary` | `Open diary entry` |
|---|---|---|
| Entry with narrative | First 280 characters after any leading blanks and the date that the first line repeats, cut at a word with `…` | Yes |
| Entry, narrative unavailable | The section 4 text | Yes |
| No entry for this ID | `No diary entry is linked to this mission.` | No |
| Diary in another state, or owners differ | `The war diary is not available.` | No |

If several entries match, use the lowest `diary_entry_id`. The link opens JRN-01 with that entry visible and focused.

MIS-02 is outside this specification.

### War Diary (`JRN-01`)

- Purpose line: `Your days, newest first.` All entries of a page stand on one sheet of plain paper, with a band where another month begins; ruled paper stays for the story that WoFF Mate tells.
- The margin holds the day and the weekday, once for all entries of a day. The entry has the mission type (`Career event` without a mission), the text and `Open mission report`. An entry without a date says so in the margin, under `Date unknown`.
- The first line of a stored text is left out only when it is exactly the date in the margin. The stored text never changes.
- Stamps repeat the claims book: `Claim confirmed`, `Claim rejected`, or `2 claims confirmed`. A claim without an answer has no stamp.
- A list of all months, each with its number of entries, stands at the left, stays in sight and marks the month being read. A list taller than the window scrolls on its own and follows that month. A month opens the page where it begins and focuses its first entry. Below 720 px the list is hidden, the first month has its band too, and the pages remain.

### Squadron (`SQD-01`) of a stored career

- Purpose line: `The men of {squadron} in {Month Year}.`
- A pinned board holds one card for each man, two to five in a row: portrait, name, rank and what the record counts. The groups are `In your career`, with the career's own pilot first in a brass frame, `Historical pilots of the squadron` and `Observers`.
- A companion's status appears only when he is not in ordinary service. The rest of his record, such as the day he was born, is in the tooltip and in the accessible description.
- A man without a photo has the neutral tile. The whole card opens his page or profile, and his name is its one keyboard stop.
- `Squadron history`, below, has the emblem, the base and the aircraft; `Read the squadron history` shows the rest in place. For a squadron in the project's own record ([rules](../squadron-past.md)) it also shows `In the real war, up to {day}`, with one card for each name of the squadron. The card of the day has a brass border and its last commander and base in bold. The cards are stacked when there is less than 240 px for each.

## 9. Acceptance criteria

**Shared**

- A1. Token values exist only in `woff/ui_theme.py`; importing it loads no Qt module, and the project-graph validation passes.
- A2. Rendered body labels are 16 logical pixels and small labels 14.
- A3. For every reason in section 5, the notice shows the stated title, each contract message once, and the stated actions and color.
- A4. After `Retry view`, focus is on the page heading. After a fixture state change, it is still on the state selector.
- A5. At 680 x 520, 1000 x 700, 1200 x 850 and 1440 x 900, and at scale factors 1, 1.25, 1.5 and 2, no page scrolls horizontally and no label is clipped, apart from the elided mission titles.
- A6. The strip shows `Synthetic`, screen ID, case ID and state on all seven screens and in all six states.
- A7. Every pixel of the paper tile is within 4% of the base relative luminance, and opposite edges join without a seam.
- A8. The biplane appears only on ready Operations and in `error`, has no accessible node, and is absent at 680 x 520.
- A9. A German or French affiliation never renders `None`.
- A10. With the serif font missing, the window opens and uses a fallback.

**OPR-01**

- O1. With an in-memory mission, the card shows the text of section 6, and `Open mission` selects and focuses the row with the same `MissionId`, even when another row has the same date, time and title.
- O2. With the catalog, the no-recent-mission text and `Open mission log` appear.
- O3. An ID absent from a ready or retained log selects nothing and shows the specified notice.

**DOS-01**

- D1. The six statistics show `0` for a known zero and `Unknown` for unknown.
- D2. `Decorations` appears once in `ready` and nowhere else.
- D3. Latest mission is omitted when the owners differ or there is no mission.
- D4. Switching to the namesake removes portrait, name fields and statistics.

**MIS-01**

- M1. The number of child widgets is the same for 20 and for 2,000 missions, and opening 2,000 asks the model for display text only for visible rows and a small constant margin. Record the opening time, excluding contract construction, in the run log; the target is under 100 ms, not a CI limit.
- M2. Two missions on the same day show different times and stay separately selectable; with identical titles and times the panel follows the ID.
- M3. The keys in section 8 move the selection; Tab leaves after one press.
- M4. All four diary cases show the stated text, including a diary from another owner, whose narrative never appears.

## 10. Implementation constraints

1. **Archived adoption evidence covers only the tested window.** `tests/test_ui_adoption.py` checks `woff/p0_desktop/` and `scripts/ui_adoption_probe.py` against the revision that integrated the #177 archive (`f394ece`), and every other input against the working tree. The archive does not describe the current window. Do not edit or regenerate it. `woff/ui_theme.py` is not yet a recorded input of the adoption bundle; add it before the next physical Windows check.
2. **Fonts.** The maintainer asked for the proposed screens, lettering included, on 2026-12-31. The files are in `woff/assets/fonts/`, apart from `woff/assets/ui/`, where new files fail the archive check. `p0_desktop.spec` and `pyproject.toml` are frozen and do not bundle them, so a packaged build still falls back to Georgia; the application run from its folder has them.
3. **Expected test edits:** `Retry fixture view` becomes `Retry view` in `tests/test_p0_desktop.py` and `scripts/ui_adoption_probe.py`; the label `CAREER` becomes `Career`, still named `muted`. Everything else asserted there stays, including `Latest mission`, `Career identity`, the empty texts and the 256 and 184 rail widths.
4. `p0-functional-desktop.md` says scenario IDs sit under the heading. Update that sentence with the code. Keep new captures out of existing evidence folders.

Not covered: checks on physical Windows with Segoe UI, a screen reader and high contrast; a date-only mission, which `occurred_at` cannot mark and which must be solved before live data; and the other four screens beyond shell and notices.
