# Changelog

All notable user-facing changes to WoFF Mate should be documented in this file.

The project is currently under active development. Until a formal release cadence is established, this changelog records the repository's public application version and major development themes without treating every merged issue as a published release.

The format is inspired by [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Your pilot can set himself a goal in the squadron story, one at a time and with a last day: victories, a medal, a promotion, no companion lost, or ten flying days in a row with his machine, or every machine, back home. The Pilot Dossier lists the possible goals and tells how far he is, from the files of the game. Meeting a goal lifts his spirits, missing it or giving it up lowers them a little, and the men may come to talk about it. A story in progress gets this with the new story rules, which the window offers.
- The squadron has spirits of its own in the squadron story: losses lower them, victories raise them, and three new encounters let you help or make things worse. Squadron says how the men are and why, and Operations says when it weighs on your pilot or lifts him. A story in progress changes only when you accept the new rules.
- Squadron, in the experimental window, shows the insignia of each member's rank: small on his card, and large on the page of a companion, an observer or a historical pilot. Eight ranks that only historical pilots hold have new drawings, such as Offizierstellvertreter and Adjudant-Chef. A few rare ones, such as generals, stay in words.
- The squadron history of the French escadrille 112, in Squadron of the experimental window, also tells what the squadron did in the real war, up to the day of your campaign: its names, its work and aircraft, its commanders and its bases, with their dates, and a drawing of its two red bands in place of the game's picture. What the game records for your campaign stays apart. The other squadrons stay as they were.
- The Pilot Dossier, in the experimental window, shows the insignia of your pilot's rank beside his name, with the rank below it, for the ranks that the game gives to British, American, French, Belgian and German pilots, those of the two naval services included. The stars of the British naval flight and squadron commanders appear in June 1917.
- Squadron, in the experimental window, shows the medals of the best known historical aces, under the portrait and, with the day of each, in the profile: Boelcke has the Pour le Merite from 12 January 1916. The game lists none for them, so the list is WoFF Mate's own, with its sources. It covers German, British and French aces, and only medals whose date is known.
- An officer of the Royal Flying Corps who trained from May 1916 has his graduation certificate in the Pilot Dossier, filled in with his name, rank, date and number.
- Every companion in Squadron, in the experimental window, has a page, also in a career without a squadron story: click his card to read his rank, status, missions, birth, medals with their pictures, and biography. A pilot also shows his badge and his paper, filled in with what the game says of him; the date and the number stay blank, because the game does not give them.
- The death of a companion weighs by how close he was to your pilot in the squadron story: your spirits take up to three weeks of the campaign to recover from the loss of a friend. Companions who knew him well mourn him too. Operations and the page of a companion name the man who is mourned, and four new encounters are about him: a few words in the evening, his things, his glass and his name. A companion whom the Dossier reports missing is not mourned until his death is stated. A story in progress receives these rules only when you accept them, and what had already happened in it stays the same.
- The Pilot Dossier, in the experimental window, shows the badge with which your pilot began and the paper that made him one, filled in with his name, birth, date and number. Click the name of the paper to read it. The Belgian and American booklets carry the photo you chose in the game. Some pilots have only one of the two: the French metal badge appears in September 1916, and a sergeant of the RFC has only his wings. A German pilot gets the Prussian or the Bavarian badge from his first squadron, and you can choose the other one with his papers. The database moves to schema 3.22.
- Squadron, in the experimental window, shows the medals of each companion under his portrait, and those of your pilot, with the pictures of the installed game. The name appears when the mouse is over a medal. The game does not say when a companion received one. The database moves to schema 3.21.
- The Pilot Dossier, in the experimental window, shows when and where your pilot was born and the document that made him a pilot: a French brevet or a British certificate with a number that fits its date, or the German, Belgian or American equivalent. You can change or clear them, and write a biography, which also goes in the career book. Nothing in the squadron story depends on them.
- The experimental window has a new look: a wooden menu, a brass plate with your base and the day of your campaign, and period lettering that now comes with the application. Operations shows the map of the latest flight, your pilot, the last five flights and how you are bearing up. Missions groups the flights by month, with time in the air and stamped claims. The War Diary is one continuous sheet with the days in the margin, the answers to your claims and a list of months. Squadron is a wall of portraits.
- Missions, in the experimental window, has a quiet row for each leave of the pilot, with its length and the day he was back. When the game's files tell only the day he left, the row says just that. It does not count as a mission. The Dossier keeps only the last leave, so earlier ones do not appear. The database moves to schema 3.19.
- When two flights of your squadron take part in the same mission, the mission report of the experimental window says which flight was yours and lists the airmen of the other one. The game keeps these names only until the next flight, so they appear from now on, starting with the last flight.
- Missions, in the experimental window, has a quiet row for the days between two flights on which the game's weather calendar cancels operations and you did not fly, with the game's own words. It does not count as a mission.
- Reports, in the experimental window, opens "Among the Aces": your place by confirmed victories among the historical aces of your nation or of all nations, on the day of your campaign, and who is next ahead of you. Only aces whose victories the game dates are counted.
- Conversations start sooner in the squadron story: the first flight always brings somebody, and two flying days in a row never pass in silence when somebody could speak. While somebody waits, the navigation says `Operations (1)`, the report of the flight shows who it is, and the taskbar button asks for attention.
- The squadron list says who is an observer. The Dossier lists the men of the second seat of the two-seaters apart from the pilots, and until now both looked the same. In the squadron story they talk to you only while your squadron flies two-seaters. The database moves to schema 3.18. The list shows the observers after every pilot.
- The squadron story has encounters: twenty situations in which a companion talks to you, with two or three answers that change his regard, your condition and what he remembers. The men who fly beside you on three dates inside 30 days become companions too. In the window, Operations says who wants a word, his page asks and answers, and Squadron lists the men who fly with you. The database moves to schema 3.16. A story that began before keeps its rules until you accept the new ones.
- Reports, in the experimental window, opens "The War This Week": the game's own newspaper, one week at a time up to the day of your campaign, with the airmen of your side who died that week and the companions you lost. The news is the same for both sides, as in the game.
- Missions, in the experimental window, opens "Campaign Map": the target of each flight on the simulator's own map, with your airfield, the planned route and the front line of the day. The target's position is stored from now on, and is added to earlier missions when the game's log is read again. Free and test flights have none.
- Reports, in the experimental window, opens "Career Book": choose the chapters and save the career as a PDF, in A4 and ready to print, with cover, service record, missions and diary, claims, figures and, for a pilot who died, a memorial. The book is saved on your computer and nothing is sent.
- The Pilot Dossier of the experimental window opens a service record: the squadrons of the career, newest first, with base, dates, missions and confirmed victories, and under each one the enlistment, the aircraft allocated to you, promotions, decorations and the end of the service.
- `woff-query` and `diagnostico.py` show the squadron story of a career that has one, in words. The other careers keep the values they had.
- The experimental window has a claims book, opened from the Pilot Dossier or from a mission report: every victory claimed, the answer, the day of each confirmation, the witness, the enemy unit and your own account.
- The squadron story, in the window that `WoFF Mate.cmd` opens. For a career where you press "Begin the story", your companions, a mechanic and an adjutant remember what happens and form their own opinion of you, your pilot tires and recovers, and he can earn a reputation. Everything is shown in words, with its causes, apart from the game's records. It is off until you begin it, counts only the missions after that day, and cannot be stopped in this version.
- The mission report of the experimental window shows your orders, the planned route and the weather of the flight. The game keeps them only until the next flight, so they appear from now on, starting with the last flight, when the game's `Logs` folder is in `watch_paths`.
- With `WoFF Mate.cmd` open while you play, the report of the mission you have just flown opens by itself, in the career that flew it. It never moves a window that you are using.
- The mission report of the experimental window lists the airmen who flew in your formation and their aircraft. The game keeps these names only until the next flight, so they appear from now on, starting with the last flight, when the game's `Logs` folder is in `watch_paths`.
- In the experimental window, "Open mission report" shows one mission in full: target, airfield, flight time, claims, the game's whole report and the diary. The target, the airfield and the end of long reports are stored from now on, and are added to earlier missions when the game's log is read again.
- In the experimental window, Reports shows the missions by aircraft, type and result, with flight times and claim results, and the Pilot Dossier shows a memorial for a pilot who died.
- The Squadron view of the experimental window lists the squadron members in one table: the career's pilot, the companions detailed by the Dossier and the simulator's historical pilots, with rank and the victories of that day. A historical pilot's name opens a profile with photo and biography. It also shows the emblem, base, aircraft and condition that the simulator records for the squadron on the pilot's date.
- The Pilot Dossier of the experimental window shows the photo chosen in the game and the picture of each medal, read from the installed game (#235). A medal with a bar or palms shows the picture of the medal itself. The medal's caption opens the information card of the game.
- `WoFF Mate.cmd` opens everything with a double click: one program imports the campaign, shows the career window and refreshes it when new flights are stored. The same from a terminal: `python woff_mate.py`.
- An experimental, read-only window shows the careers stored in the local database: `python woff_desktop.py --config config.json`.
- Stable snapshot ingestion and bounded retry foundations.
- Open-source project documentation, including contribution and security guidance.
- Discovery logs are limited to 10 MiB with rotation, and repeated previews are recorded once per segment (#48).

### Changed

- The War Diary, in the experimental window, reads as a diary: the day in the margin, a list of the months that leads to each of them, a stamp where a claim was confirmed or rejected, and a link to the mission report. The date is no longer repeated in the text; the stored entries do not change.
- The database moves to schema 3.21 on first start, after a backup, and older versions of the application no longer open it.
- Each Dossier now leaves a dated record of the status, rank and mission count of the pilot and of the companions that it details. Nothing shows this history yet. (Schema 3.7.)
- Squadron data is stored in half the space (schema 3.6), also after a backup (#46).
- A mission diary names the enemy aircraft of the claims submitted in that mission. A stored entry is updated only while it still holds the exact generated text (#43).
- New diary entries are written in English. Entries already stored are not changed.
- The first import of a career now writes the pilot's arrival in the diary, dated with the enlistment. Careers already stored are not changed (#76).
- The journal editor keeps the edited text file, and shows its path, when the import is not completed.
- Every newly imported mission now gets a diary entry, saved together with the mission. Missions already stored without one are not changed (#146).
- Command-line output, the journal editor, the extraction report and log messages are in English. Diary text files and discovery logs created by earlier versions are still accepted.
- README presentation now uses English as the primary project language.
- Project-facing documentation identifies the product as **WoFF Mate**, with the watchdog described as an application subsystem rather than the product name.

### Fixed

- A career whose companion has a name with broken accents, stored by an earlier version, keeps being updated. The accents are mended in Belgian careers and where the name was refused before. British careers of a naval squadron shown as "3 Naval" or "203 RAF" are read again with naval ranks.
- Careers that the application refused without a word are imported: every Belgian one; those of the RNAS home flights such as Yarmouth, of the British home defence squadrons and of the Australian ones; and those of the German Navy from September 1915 on. A career was also refused, in any nation, when the game had put a stray TAB in the birthplace of a companion, as in "Lubbock, TX, USA", or given him a birthday that never existed, such as 29 February 1890. A pilot of an RNAS home flight gets the eagle of the RNAS and the letter of the Royal Aero Club.
- A fault in the squadron story can no longer stop the import of a mission or a Dossier: the story waits, and the next import brings it up to date. When you are transferred, the companions of the old squadron stop talking to you, and so does an observer as soon as you fly single-seaters.
- A companion's death has the day of the Dossier that reports it. When the window was opened after the flight, the day of an earlier flight was taken, in the diary and in "The War This Week". The newspaper corrects the days already stored; diary entries stay as they are.
- A career that began before schema 3.5 goes on importing. The companions stored without a birth date or place refused every later Dossier.
- The game's correction of your last flight no longer replaces a diary entry that you edited.
- A change to a lower rank is no longer written in the diary as a promotion.
- A flight whose end the game describes in words that WoFF Mate does not know has no result, instead of "Completed", and the diary does not say that you landed safely. Flights already stored keep "Completed".
- The return of a two-seater is understood ("Your Observer is relieved"), with its damage, and so is the commander's report of a French career.
- Missions does not show a leave that a recorded flight contradicts.
- Missions also shows the days without flying before your first flight and after the last one. The first mission of a career, called off because of the weather, was missing from the list.
- A career is read again when the game leaves in its Dossier the observers of another career, of another nation, played in the same session. WoFF Mate refused the whole Dossier, so the squadron, the pilot's rank and state and the campaign date stopped changing. Now only those observers are left out.
- The report of the mission you have just flown opens by itself also when the database is busy or out of reach at that moment: WoFF Mate tries again. Before, that report could be left unopened.
- One promotion makes one diary entry. Opening WoFF Mate again could take the pilot back to an old rank, squadron or aircraft of the service file, and the next Dossier then wrote the same promotion once more. Entries already repeated stay in the diary, where you can delete them, and a career that an earlier version took back can still get one more.
- An import waits for a database in use by another program: up to five seconds in each of its four tries. Before, it gave up in less than one second, and the file waited for the next flight or start.
- A new pilot with the same name and in the same slot as the last one starts a career of his own, even when you replaced the pilot with WoFF Mate closed. Before, he inherited the missions and the squadron of the old one. The date and time of the enlistment tell them apart, so two pilots enlisted at the same moment of the game still look like one. Careers that an earlier version joined stay joined.
- When the memorial of a pilot who died cannot be read, the Pilot Dossier says so and offers "Try again". Before, the memorial was missing without a word.
- After a transfer, the title of the Squadron view names the squadron of the emblem below it. Before, it could keep the name of the earlier squadron until the Dossier was updated.
- "Among the Aces" and the Squadron view open without delay when a file of the game that lists the aces is missing or cannot be read. Before, the other lists were read again for each ace.
- When the career book cannot be made because of a failure in WoFF Mate, the page says so. Before, it blamed the folder and asked for another one.
- The Squadron view finds a French squadron that the Dossier writes in full, such as "Escadrille N 112", and the squadron of a pilot who has not flown yet, or not since a transfer. Before, its emblem, base and aircraft were missing.
- The claims book fits a narrow window without scrolling sideways, whatever the font of the system.
- A claims book, or a medal, opened while "Begin the story" is still working no longer closes by itself.
- The witness of a claim is the one named in the player's words. Before, the enemy's unit and airman were stored as the witness. Stored claims are corrected when the database is updated.
- A claim whose text has semicolons keeps its decision and its whole text.
- The Squadron view finds the squadrons of British, French, Belgian and American careers, with the emblem, the base, the aircraft and the historical pilots. Before, only German squadrons and some Belgian ones were found.
- Careers in the numbered RFC squadrons are imported, also after they become RAF in April 1918. Only 2, 13 and 16 RFC were recognized, and the Dossier of any other one was refused.
- The mission report finds the airmen, the orders, the route and the weather of a flight also when the game's two files name its aircraft or squadron differently, as in British careers. What was already stored appears without another flight.
- A mission that the game describes as "Still at home field - you never really got going" is no longer stored as completed. Reading the log again corrects the stored mission.
- A mission that the game describes as "you never really got going" is no longer stored as completed, and its damage is recorded. The diary no longer says that the pilot landed safely. Reading the log again corrects the stored mission.
- The journal editor keeps the diary entries that were stored or completed while the text file was open. They were deleted or replaced by the older text. When the player edits the same entry, the player's text still wins (#272).
- `woff-report` stops at once, with the reason, when the current folder refuses new files. On Windows it could stay stuck. An interruption no longer leaves a temporary file (#259).
- The game folders found automatically are used even when `config.json` cannot be saved, and a failed save no longer leaves an incomplete file (#252).
- A mission read from `mission.log` is no longer shown as completed only because the simulation ended; the result stays unknown when the file does not state it.
- A watched file above 32 MiB is refused before its content is read, so an unexpected file can no longer use up the memory (#147).
- A `mission.log` that begins with engine log lines is read again, also in the source preview (#237).
- Flight minutes are the sum of the imported mission durations, or `Unknown` while a flight is missing. The value shown before was the seconds of the campaign clock.
- The arrival entry of a newly imported career is dated with the enlistment instead of the current campaign date. Entries already stored are not changed.
- A claim the game rejected is stored as not confirmed instead of undecided. Claims already stored are corrected when the Claims file is read again.
- Squadron files are cataloged from the simulator's `Squadrons` folder. Only a `Scratchpad` folder was looked for before. Files that did not change since the last start are not read again.
- Discovery logging recovers from an interrupted write of a session header, refuses symbolic links in place of its numbered and temporary files, and on POSIX systems keeps the log's permissions in new segments. On Windows, new segments inherit the folder's permissions (#48).
- Combat stress can no longer become negative, and a rank read for the first time is no longer narrated as a promotion (#76).
- A database error while live imports are being recovered no longer stops the monitoring or passes as a finished recovery; it is retried (#142).
- Databases created by a version from 2026-07-30 to 2026-08-04 open again; the missing link between wingmen and pilots is added after a backup. Some upgraded databases from that period are still rejected; see `docs/database-migrations.md`.
- A pilot's death is recorded: the Dossier status `Deceased` is recognized, and missions in which the pilot was shot down or died are no longer stored as `Completed` or, in newly generated diary entries, narrated as a safe landing. Being shot down now adds stress like a crash. Diary entries already written for earlier missions are kept.
- Dossiers whose unused observer slots hold the simulator's blank record are no longer rejected as `invalid-roster`.

## [3.2.0]

The application currently declares `3.2.0` as its canonical package/runtime version in `woff/version.py`.

For detailed implementation history before a formal release changelog was adopted, see the repository's [pull requests](https://github.com/Malboro66/woff-mate/pulls?q=is%3Apr+is%3Aclosed) and [issues](https://github.com/Malboro66/woff-mate/issues?q=is%3Aissue+is%3Aclosed).
