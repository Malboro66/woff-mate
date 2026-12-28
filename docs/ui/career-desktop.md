# Experimental career window

`woff_desktop.py` opens the desktop window over the local WoFF Mate database instead of the synthetic catalog.

**Status:** experimental. The maintainer asked on 2026-12-23 to start connecting the new window to real data. That request approves no Product Gate, does not complete P1 and authorizes no release, launcher or installer. The P0 command (`python -m woff.p0_desktop`) and its bundle stay synthetic.

## Run everything with a double click

`WoFF Mate.cmd`, in the source folder, starts `woff_mate.py` without a terminal, once the project is installed in `.venv`. The maintainer asked for it on 2026-12-24. It is not an installer and approves no gate.

- It uses `config.json` of the same folder. Without that file, it looks for the installed game and creates one, as `woff-watchdog` does. While no pilot is found, the waiting window names the folder being read and the `config.json` that chooses it. When a Dossier is there but was refused, it says so and names the log.
- One watchdog runs in a background thread and reads the campaign files; it never writes to them. The window opens as soon as one career is stored, and follows every later change within a few seconds.
- A refresh redraws the page only when the record of the career changed. It keeps the career, the selected mission, the diary page, the scroll position and the focused control. An open mission report is redrawn in the same way. A medal card or a historical profile stays open until the reader goes back.
- After a flight, its mission report opens by itself, in the career that flew it, so it is there when the player comes back from the game. This happens only when exactly one new mission was stored after the first reading ended, it is the newest of its career, and the window is not the active one. The window never comes to the front by itself. While the reader is using the window, the page stays and the new mission is only added to the log.
- When the campaign cannot be read, or its files are refused for more than ten seconds, every page except an open card or profile says so, and the import tries again by itself. Two copies of the same pilot's file inside the watched folder have this effect. A Dossier that is refused for its content is only written to the log while other careers are open. A campaign folder that appears later is noticed. When the database cannot be opened, nothing is tried again, because that could repeat a failed migration.
- Closing the window stops the import. Flights made meanwhile are read at the next start.
- A second copy over the same database is refused. A separate `woff-watchdog` over that database is not detected; run only one of them.
- Messages go to `woff_mate.log` beside the database, with at most two files of 1 MB.

## Run it from a terminal

From the source folder, in the project's virtual environment:

```powershell
pip install -e ".[ui]"
woff-watchdog --config config.json
python woff_desktop.py --config config.json
```

`woff-watchdog` imports the campaign files and keeps running. It can stay open in another terminal or be closed with Ctrl+C. `--db` opens a database file directly. `--game-data` names the simulator's `CampaignData` folder; without it, the window looks for `Squadrons` at or beside the watched folders of `config.json`. The window needs at least one imported career.

## Data path

`window -> CareerQueries -> CareerReader -> SQLite (mode=ro)`

- `woff/repositories/career_reader.py` holds the SQL. It only reads.
- `woff/career_queries.py` turns rows into the snapshots of `woff/ui_contracts.py`. Each request opens the database, reads one consistent generation and closes it.
- `woff/career_views.py` carries mission reports, decorations and squadron members, which the closed contracts have no field for.
- `woff/story_queries.py` turns the stored social RPG of a career into the words and causes that the window shows. It writes nothing. `woff/story_service.py` holds the only two actions of the window that write: beginning the story of a career, and moving it to newer rules after a backup. Each one opens the database for itself, in another thread. Only `woff_mate.py` offers them.
- `Not now` and `Keep the current rules` are remembered in `<database>.choices.json`, beside the database. Deleting the file only makes the cards return.
- `woff/squadron_history.py` reads the simulator's own squadron record when the Squadron view opens: the file of the squadron in `CampaignData\Squadrons`, or others with the same number until one matches, and the `<Nation>Aces.txt` that names its pilots, and their victories, ranks, photos and biographies in `CampaignData\Aces`. It also ranks the career's pilot among the aces when Reports asks for it. It only reads; nothing is stored or copied.
- `woff/p0_desktop/book_pdf.py` lays out and writes the career book to the file that the player chooses. It is the only file that these views write; the database is only read.
- `woff/war_news.py` reads, when The War This Week opens, the stories in `CampaignData\News\News<year>.txt`, their pictures in `News\Pictures` and the page of the nation's newspaper. Nothing is stored or copied.
- `woff/campaign_map.py` reads, when the Campaign Map opens, the simulator's map picture (`uires\map\Map_Background.bmp`), the airfields in `CampaignData\Targets` and the front lines in `missions\frontlineperiod`. Nothing is copied or written. What cannot be read is left out of the map.
- `woff/pilot_pictures.py` reads the photo and the medal pictures when the Pilot Dossier opens, and the card of a medal when its caption is clicked. It lists the game folders and compares names, so stored text never becomes a path. The career book reads the photo the same way. The other views never read game files.

With `woff_desktop.py`, opening a view again shows what the watchdog imported since, and the list of careers is read once, when the window opens. `woff_mate.py` refreshes both. The War Diary shows 50 entries at a time.

SQLite may create its own `-shm` and `-wal` files beside the database while it is read. The database file is not changed.

## What the player reads

The maintainer decided on 2026-12-23 that the window shows nothing that does not matter to a player. Where a value comes from and how complete the record is belong in this document; Data & System Status shows the newest update of all careers. Here this rule takes precedence over the "Partial record" notice of `ui-v2-visual-system.md` and `ui-v2-reference.md`. A missing value still says so in its own place, and failures, conflicts and missions that cannot be listed still have their message. The synthetic catalog of P0 keeps its own wording.

## What each value means

| Value | Source |
|---|---|
| Newest career update, in Data & System Status | When any career was last updated in the database. Whether the game has moved on since is unknown. |
| Flight time | Sum of the stored mission durations. Unknown unless every mission counted by the Dossier is stored with a duration. |
| Claims | Number of stored claim records. Unknown while the Dossier counts more claims or victories than the records hold. |
| Claims and confirmed, per mission | Claim records linked to the mission. Zero needs evidence: both are unknown when the records do not cover the Dossier counters, the mission reports more claims, or a claim without a mission may belong to it. An undecided claim leaves the confirmations unknown. |
| Missions without a complete date and time | Not listed, because the closed contract orders by time. Operations and Missions say how many. No latest mission is named while one of them may be newer. |
| Mission report | Opens from "Open mission report" beside the log. Target, airfield, region and the simulator's own text come from the pilot's log; "Not recorded" means that the stored mission lacks them, as in a database whose log was not read since schema 3.8. The kind of target is shown only for the simulator's words that are known (`railyards`, `frontsectors`, `troops`). The claims are the records linked to the mission; "No decision yet" also covers a decision that could not be read. |
| Claims book | Opens from the Pilot Dossier and from the claims of a mission report. The claims are the stored records, newest first. The witness and the account come from the text of PilotClaims, and the account is what the player wrote. The day of the answer comes from the confirmation in the pilot's log; the game does not date a rejection, so it says "Not recorded", as it does when equal claims of one mission were confirmed on different days. "No answer yet" also covers a decision that could not be read. The enemy's airman is stored but not shown. The view says when the Dossier counts more claims than are stored. |
| Service record | Opens from the Pilot Dossier. One sheet for each stay in a squadron, newest first, from every stored record of PilotSquads. The base is the last one stated there. "Withdrawn" records are about the squadron's aircraft and are not shown; any other sentence that is not understood appears in the game's own words. The game dates no promotion in the files seen: its day is the first campaign day on which a Dossier or a Squads record states the higher rank. Missions and victories of a single squadron are the Dossier's counts. With several squadrons they are counted from the records by date and time, and only while the records cover those counts. Nothing after the day of death is shown, except a medal. No real file with a transfer has been seen. |
| Among the Aces | Opens from Reports. The confirmed victories are the Dossier's count, on the day used for the Squadron view. The aces come from `<Nation>Aces.txt` and their dated lists in `CampaignData\Aces`; one without a readable dated list is left out, which is most of the lesser-known ones, and the view says that only dated victories count. Equal scores share a place, and the pilot is written first among equals. An airman whom two nations claim, with the same list of victories, counts once, for the nation of the career if it is one of them. A list that two aces of one nation share by mistake counts only for the one after whom the file is named; without such an owner it counts for nobody. A death is shown when it happened by that day. The list shows the first ten and those around the pilot, and counts the others. Without one of the needed nation files the view says that the list could not be read, rather than show a wrong place. |
| The War This Week | Opens from Reports, on the week of the day used for the Squadron view, and never shows anything after that day. The stories are the game's own words and the same for every nation; only the name of the newspaper changes, and there is none for the United States. The largest story is the one whose headline names a listed airman, otherwise the newest. "Fallen this week" lists the airmen of `<Nation>Aces.txt` who died in those days: the German ones for a German career, those of all Allied nations for the others. The game does not record the cause, so the page does not say "shot down". An airman whom two nations claim counts once. "Your squadron" lists the companions whose death a Dossier stated, on the campaign day of that Dossier; no real file with such a death has been seen. Few deaths are dated before 1917, and a week without any has no list. |
| Campaign Map | Opens from Missions, and shows only the flights whose target position is stored and readable; the page says how many are missing. The route is the planned one, not the one flown. When it ends at the airfield but its first stored point is already in the air, the line starts at the airfield. The front line is the simulator's latest one up to the day of the flight. An airfield is looked for only in the region of the flight, and is left out when its name fits two places there. A front line with an unreadable point is left out whole, as the one of 1914 is in the installation examined. The simulator's picture draws some towns, mostly in the east, up to about 10 km from their coordinates, so a target can appear beside its town. |
| Career Book | Opens from Reports. The PDF holds the same records as the other views, read when it is saved, in the order of their days. The chapters are the player's choice; the memorial always closes the book of a pilot who died. A mission without a readable date is counted, not placed. If any part cannot be read, no book is saved. A book replaces an existing file only when it is complete. The photo comes from the installed game and is left out when there is none. |
| Flew with you | In the mission report: the other airmen of the pilot's formation and their aircraft, from the `mission.log` of that flight. The game keeps only the last one, and in the folder `Logs`, which must be in `watch_paths`; the card is missing for flights that WoFF Mate did not read in time, for solo flights, and when two careers could have made the same flight. Other formations of the same mission are not listed. |
| Your orders, Planned route | In the mission report, from the same `mission.log` and with the same limits as "Flew with you". The orders are the game's own words. The route is what was planned, not what was flown: one line for each point whose kind is known, with its height, which is left out over the airfields. |
| Weather, beside the date of a mission report | The weather that the game prepared at the airfield where the formation lands, from the file `weather\OFFDynamicMissionWeather.xml` of the installed game. It is missing when that file is newer than `mission.log`, because it then belongs to a later flight. The word comes from the names of the cloud files and of the precipitation, of which one real file was examined; the orders may use other words for the same day. |
| Decorations | Awards imported from the Dossier, each with the picture `CampaignData\Medals\(<Country>) <Name>.bmp`. Only the exact name in the pilot's own country counts. A medal with a bar or palms (`… with the 1st bar`, `… avec 2 Palmes d'argent`) has no such file in the installation examined, so it shows the picture of the medal itself beside its full name. These names follow the game's own file names; no Dossier with one was examined. Without a match, a neutral outline takes its place. |
| Medal card | Opens from the medal's caption, which turns bold under the pointer. The picture `CampaignData\Medals\(<Country>) <Name> and Info.jpg` shows the medal, bars and palms included, and the game's text about it. Only the whole name in the pilot's own country counts; without such a file the caption is plain text. The text is part of the picture, so a screen reader hears only the name of the card. |
| Pilot photo | `CampaignData\PilotPhotos\<Country>\Pilot<number>.bmp`, with the number that the Dossier records. The maintainer confirmed on 2026-12-23 that this is the photo shown by the game. Without an exact match the view says "Portrait unavailable". |
| Squadron members | One list: the career's pilot, the companions that the Dossier details and are not retired, then the simulator's historical pilots of the period. The order gives no one a role in the squadron. The Dossier may list only part of the squadron, and the view does not say so. |
| Companion | Rank, status, missions, birth date and biography from the Dossier. Victories are not available, because that count is not stored, and `squad_members.flminutes` is not shown, because its meaning is not confirmed. |
| Historical victories | Victories dated up to the day used for the squadron history. Not available when `CampaignData\Aces` has no readable dated list, unless the total of the war is zero. |
| Historical rank | The rank dated for that day in `CampaignData\Aces\Ranks`, which covers few pilots. Otherwise the single rank of the `<Nation>Aces.txt` file, which may be later; the view does not mark it. |
| Historical profile | Opens from the pilot's name, which turns bold under the pointer. Photo and biography come from `CampaignData\Aces`; the biography tells the whole life, beyond the date of the career. The view says when none can be shown. |
| Statistics, in Reports | The stored missions grouped by aircraft, type and result, and the claim records by decision. A flight time is unknown when one mission of the group has no duration. Claim results need records that cover the counters of the Dossier and of the missions; without any record the view says "No claims recorded." "Without a decision" covers pending claims and decisions that could not be read. The view says when the Dossier counts more missions than are stored. Without a stored mission it says "No reports yet." |
| Confirmation rate | Confirmed claims among the decided ones. |
| In memoriam | Shown in the Pilot Dossier while its status says that the pilot died. The date of the last flight is given as the date of death only when the result of that flight reports the death; the age needs it too. Otherwise the first and last flights are named only when every mission that the Dossier counts is stored with a date. Every sentence is a fixed text filled with stored values. When it cannot be read, the view says so in its place. |
| Squadron name, beside the emblem | The one that the career states, while it is a name of the squadron that the period belongs to: its full or short name in any period, as units were renamed, or the name of its file. Otherwise, as after a transfer that the Dossier does not state yet, the full name in the period. Without a period, always the one that the career states. |
| Emblem | The picture that the squadron period names in `CampaignData\Squadrons`, or else the one installed for the same unit: `N 31.bmp`, `SPA 31.bmp` or `SOP 28.bmp` for a French escadrille, by the name that it has in the period, `94th Aero.bmp` for an American squadron, or the one named after the squadron file. Without any of them, no picture is shown. |
| Squadron history | The period of the simulator's squadron file that holds the current campaign date, or the last flight when it is later or the pilot died. It ships with the game and is the same in every campaign, so it says nothing about what happened to these pilots in this one. The view does not explain this. |

The game identifies a squadron by the name of its file (`RFC-11`, `Esc 57`, `94th`, `Jasta 2`), so the file named after the squadron of the career is used first, also for the periods in which the unit had another name (Jasta 2 became Jasta Boelcke). PilotLog and PilotSquads write that name, but the Dossier writes the one of the day (`11 RFC`, `Esc N 57 GC 11`, `9me Escadrille`), and a career keeps whichever was read last. For the name of the day, the file of the squadron in the career's last mission and those with the same number are tried, and one is used only when its own record repeats that name. A squadron whose two names share no number is therefore found after the first flight in it. Belgian units can share a name of the day (`2me Escadrille`), so a pilot who moved between two of them is seen in the earlier one until that flight. The layout was confirmed in five files of one installation; training units use another one and show no history. The view says whether the game folder, a readable file or a matching period is what is missing. An identifier that the simulator gives to two pilots is counted, never named.

`pilots.flminutes` is not shown. Databases from earlier versions keep the seconds of the campaign clock there; see `docs/compatibility.md`.

## Not included

Editing and any control of the game are outside this window. The conversations of the social RPG do not exist yet.

## The squadron story

The social RPG appears inside Operations, Pilot Dossier and Squadron, on ruled paper, as the [screen specification](rpg-story-screens.md) says. It is off for every career until the player presses `Begin the story`. `woff_desktop.py` shows a story that has begun and cannot begin one.

## Checks

`tests/test_career_queries.py` covers the queries with a fictional database: homonyms, unknown values, failures, and an unchanged database file. `tests/test_p0_desktop.py` opens the window over the same database. `tests/test_woff_mate.py` covers the background import, the refresh and the double-click file. `tests/test_story_desktop.py` covers the squadron story on the screens.
