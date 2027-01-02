# Product Gate C: record for the decision

| Field | Recorded value |
|---|---|
| Decision | **APPROVED by the maintainer on 2027-01-01**, who accepted the points below. The question named C1 to C7 in short form or linked this record, which lists them with the gaps |
| Approved revision | `91574d932210fb4b9e81bafc29a9f29b4806073c` (`main`, schema 3.21, story rules 2) |
| Prepared on | 2026-12-31 |

Gate C asks whether the small social core is coherent and testable: a deterministic model, persistent
relationships and safe simulation. The core is steps 1 to 15 of the [first version](../architecture/rpg-first-version-plan.md).
A change of code after this revision is outside the approval until a check of what it affects.
Grief has its [own approval](#grief-check-of-2027-01-01), for a later revision. So does the [squadron's morale](#squadron-morale-check-of-2027-01-02).

The approval covers Gate C alone. Gate A stays [approved](product-gate-a-decision.md) for its own revision. Gates B and D stay unapproved,
and with Gate B, P1 stays unauthorized.

## Review

An independent reviewer examined the integrated social and persistence boundary, with synthetic data on Linux.

| Revision | Scope | Verdict |
|---|---|---|
| `0a419bab5828928d1219f07ef7dd96da91383ebf` | The whole social RPG | **FAIL.** One P1, four P2 and five P3 |
| `f5b810310d2eefe1f72baf1e7ed67f0af42664be` | The corrections (#328) | No defect found |
| `91574d932210fb4b9e81bafc29a9f29b4806073c` | The corrections on `main`, and the medals of the companions with schema 3.21 (#327) | **PASS only if the maintainer accepts the points below**, which happened on 2027-01-01 |

The P1: a failure of the story's rules refused the import, and WoFF writes over its Dossier, so that evidence could
be lost. It was provoked with an injected fault, and no input that triggers it is known. Now the records of
the game and the evidence are kept, and the story waits for the next import.

What the review tested:

- **Deterministic:** 400 random careers and the 20 encounters. The same evidence gives the same story in any order, after a restart and when
  the states are calculated again. What is drawn is drawn once and stored.
- **Persistent:** the migration from 3.20 to 3.21 left a story of 414 events identical, and a process killed at 26 of its 45 writes recovered each time.
- **Safe:** faults at seven points of the rules lost no record of the game. With the database locked by another program, nothing changed
  and the next reading worked. One career never changed another.
- **Long careers:** 500 missions with one companion took 0.7 to 0.9 seconds for each file and 7.6 MB, measured at `0a419ba`.

Full suites at this revision: 3905 and 1192 passed.

## What the maintainer is asked to accept

| # | Priority | What remains |
|---|---|---|
| C1 | P2, evidence gap | No real file of a completed transfer was seen. If the game dates the transfer after the first Dossier of the new squadron, a man of the new squadron can be taken for one who stayed behind, and stops talking |
| C2 | P2, evidence gap | How often the same airmen fly with the pilot in real campaigns is not known. Where they seldom do, few become companions |
| C3 | P3 | If PilotSquads does not state a transfer, a man of the old squadron can go on talking |
| C4 | P3 | When the rules fail, the story shows its last state, and the screen does not say that it waits. An answer given meanwhile is refused with a message |
| C5 | P3 | Long careers with many detailed companions import more slowly: 8 companions took 1.1 seconds for each file at 250 missions. 500 missions with 8 to 10 were not measured |
| C6 | P3 | What was drawn, the invented names and the answers exist only in the database. Without a backup, the files of the game can't bring them back |
| C7 | P3 | The numbers of the rules are a choice. The maintainer found the pace of fatigue, morale and nerves good on 2026-12-27, in one career |

Three approved behaviors can surprise: a pilot can become an Ace after his death, when a claim is confirmed late; of two
companions who die within 30 days, only one death brings a conversation; and one man can have two conversations waiting.

## Evidence gaps

- The reviewer did not use Windows or real files, and compared the texts of the screens, not their look.
- Answering a conversation was tested with invented data. In both demonstrations none was waiting.
- No test of a power failure during a migration. A killed process was tested.
- The gaps of the [threat model](../security/threat-model.md#evidence-gaps).

## Demonstration

`scripts/demonstrate_story.py` works on copies and prints counts only.

| Where | Revision | Result |
|---|---|---|
| Linux, copies of the maintainer's real files and an earlier copy of their database | The files of `91574d9` | PASS: 3 stories and their 99 events unchanged; 454 states equal when calculated again; 15 of 15 orders equal; 3 Dossiers imported while the rules failed. These stories had just begun, without flights, so this run proves little about a long one. No conversation was waiting |
| The maintainer's Windows computer, own campaign and database, Python 3.10.11, 2027-01-01 | `91574d9` | PASS: 4 stories and their 1469 events unchanged; 865 states equal when calculated again; 20 of 20 orders equal; 2 Dossiers imported while the rules failed in the 2 stories whose files still exist; no conversation after the death that ended 1 story; files of the game unchanged. No conversation was waiting, so none was answered |

The maintainer also played with the story in a French career, from 2026-12-25 to 2026-12-27, before this revision. The
mechanic came to talk, and a flight companion was shot down. Their verdict was that everything worked.

## SEC-GATE

1. The threat model was reviewed for this revision. The social RPG adds no network use, credential or new place to write. The review
   added what the story keeps, and that a failure of its rules must not cost a record of the game.
2. The privacy tests, `test_security_governance.py` and `test_dependency_policy.py` passed at this revision. The
   latest `Dependency audit` run (2026-12-28, at `31d4939d`) passed; no dependency changed after it.
3. No finding with `priority:P0` or `priority:P1` is open. The open issues are #101 (P2), #131 (P3) and #155 (P3).
4. The gaps are listed above.

Passing `SEC-GATE` approves no Product Gate. The maintainer's explicit approval does.

## Grief: check of 2027-01-01

Grief (#331 to #334, and the correction #337) came after the approved revision. This section records the check of that part, and extends the decision above to it. A later change of code is outside the approval until a check of what it affects.

| Field | Recorded value |
|---|---|
| Decision | **APPROVED by the maintainer on 2027-01-01**, who accepted the points below. The question named G1 to G7 in short form and linked this record |
| Approved revision | `1068ff009ec78ea241d1494b753006f6539938c8` (`main`, schema 3.22, story rules 3) |
| Scope | The [rules of grief](../architecture/rpg-grief.md), their four encounters, the move of a story to these rules, and whatever else changed in the story since `91574d9` |

The same reviewer examined the five revisions, with synthetic data on Linux.

| Revision | Scope | Verdict |
|---|---|---|
| `8de62c13b5b4cd081292028bc409554a8756dd61` | Grief on `main` | **PASS only if accepted**, with one P2: when the pilot and a companion changed status on one date, grief depended on random ids |
| `0ad59615404022233d7665278fec230943d0f0e2` | The corrections | The rules passed. One P2 in the demonstration, which failed with two active careers |
| `b39cf839a917d12f284db40c01f28c4a01fe52fe` | The corrections on `main` (#334) | **PASS only if the maintainer accepts the points below.** No P0, P1 or P2 |
| `882f0d2a3434a35931a8063ae36a1b443a33b309` | The retry of a story without flights (#337) | No defect. Seven invented databases failed the demonstration before and pass now |
| `1068ff009ec78ea241d1494b753006f6539938c8` | What #336 (refused careers, pages of companions) changes for the story | **PASS only if the maintainer accepts the points below.** No change to grief; G7 is a P2 of the import. The maintainer accepted them on 2027-01-01 |

What the review tested:

- **The right grief:** 147 griefs of 28 random careers equal an independent calculation.
- **Nothing else moved:** 300 random careers gave the same condition, grief and news before and after the corrections, and 160 gave the
  same story in `91574d9` where no death under the new rules is involved.
- **Any order:** 800 careers, most with the pilot and a companion changing on one date, gave the same grief, deaths, news and encounter 21 under three orders of ids.
- **The move:** 42 stories of rules 1 and 2 moved with their old events intact. Migrating 10 databases from schema 3.21 changed no row of the story. #330 touches no rule of it.
- **Safe:** a process killed at 68 writes, 69 write faults and 60 faults of the rules were all recovered, and one career never changed another.

- **The other changes of `main`:** of 1089 pairs of ranks, only 9 changed, all Belgian, so no older career gets another promotion. #336 writes
  nothing to the story.

Full suites at the tree of `1068ff0`: 4042 passed in `woff/tests` and 1227 in `tests`. The 12 checks of GitHub passed for #337, also on Windows.

### What the maintainer accepted for grief

| # | Priority | What remains |
|---|---|---|
| G1 | P2, evidence gap | No real file of a missing, captured, wounded or hospitalized companion was seen. If the game writes other words, the story does not understand them |
| G2 | P3 | With morale near 0, a death and good news on one date can leave a different morale according to random ids: at most 5 points, 1 in the tests. This is older than grief |
| G3 | P3 | If the Dossier states a man killed, then missing, then killed again, the pilot mourns him twice |
| G4 | P3 | Many deaths still cost time. With 8 detailed companions, 5 deaths and 500 missions, a file took 0.9 to 1.6 seconds before #334 made that part faster; the whole import was not measured again |
| G5 | P3 | The sizes and days are a choice that the maintainer approved on paper. No loss was played yet |
| G6 | P3 | A story that accepts these rules can't go back to the older ones |
| G7 | P2, conditional | Since #336, a career that is not Belgian stops reading its changed Dossiers if a companion was stored with a broken accent in his name, so a death would not arrive. None of the maintainer's seven current Dossiers has such a name. Draft #339 corrected it, and was merged after the decision as `82cd68a` |

### Demonstration of grief

`scripts/demonstrate_story.py` now also moves older stories to these rules in its copy, and invents the death of a friend there. If a story had
evidence waiting, its states are not compared after the move, so a wrong date would pass there; the report says how many were compared.

| Where | Revision | Result |
|---|---|---|
| Linux, copies of the maintainer's real files and an earlier copy of their database | `b39cf83` | PASS: 3 stories moved from the older rules, their 99 events and all their states unchanged; 454 states equal when calculated again; an invented loss in the 1 story that goes on gave 20 days of grief and a lower morale that came back |
| The maintainer's Windows computer | `b39cf83` | **FAIL in one check.** 5 stories and 1492 events unchanged, 959 states equal, 25 of 25 orders equal, and an invented loss in 4 stories gave 20 days of grief. With the rules made to fail, a career without flights was not repaired by the next import: a defect of the application, corrected by #337 |
| Linux, copies of the files of the maintainer's seven pilots | The tree of `1068ff0` | PASS: 5 stories, repaired in all of them; an invented loss in the 5 gave 20 days of grief |
| The maintainer's Windows computer | `1068ff0` | **PASS.** 5 stories and 1492 events unchanged; 1 older story moved with its states equal; 959 states equal when calculated again; 25 of 25 orders equal; the 3 stories whose rules were made to fail were repaired; an invented loss in 4 stories gave 20 days of grief. No conversation was waiting, so none was answered |

### SEC-GATE for grief

1. The threat model was reviewed for this revision. #336 and #337 add no network use, credential, dependency or table. Grief adds no network use, credential, file or table. It adds one stored event, the
   move of a story to new rules, which the threat model already covers as part of the story.
2. `test_security_governance.py` and `test_dependency_policy.py` passed at this revision. The latest `Dependency audit` run (2026-12-28,
   at `31d4939d`) passed, and no dependency changed after it.
3. No finding with `priority:P0` or `priority:P1` is open. The open issues are #101 (P2), #131 (P3) and #155 (P3).
4. The gaps are the points above, and those of the first record.

## Squadron morale: check of 2027-01-02

The morale of the squadron (#342 to #344) came after the revision approved for grief. This section records the check of that part, and
extends the decisions above to it. A later change of code is outside the approval until a check of what it affects.

| Field | Recorded value |
|---|---|
| Decision | **APPROVED by the maintainer on 2027-01-02**, who accepted the points below. The question named S1 to S6 in short form and linked this record |
| Approved revision | `7b8730a153ccd9ddb5854c523fc4a352651341c1` (`main`, schema 3.22, story rules 4) |
| Scope | The [rules of squadron morale](../architecture/rpg-squadron-morale.md), their three encounters, the move of a story to these rules, and whatever else changed in the story since `1068ff0` |

The same independent reviewer examined it, with synthetic data on Linux: **PASS only if the maintainer accepts the points below**, which
happened on 2027-01-02. No P0 or P1, and no P2 defect.
What the review tested:

- **The right value:** 380 readings of random careers equal an independent calculation, with all four words and 166 answers that move the
  squadron. Three orders of files and ids gave the same.
- **Nothing else moved:** 120 careers without any effect of the squadron have the events, condition, grief, news, offers and memories of
  `1068ff0`. 36 databases made by `1068ff0` opened without a changed row.
- **The move:** 36 stories moved to rules 4 with their old events intact. Rules 1 and 2 were simulated. The schema is the same.
- **Safe:** a process killed at 88 points and 31 faults of the rules were all recovered, and one career never changed another.
- **What the player reads:** 280 readings have no number except dates, no man twice, and a cause for every word but Steady.
- **Cost:** with 500 missions, a flight or a Dossier takes at most 0.04 seconds more in the database. One whole import took 0.72 seconds
  against 0.42, measured once with other programs running.
- **The other changes of `main`:** #338, #340, #341 and #345 write nothing to the story.

The suites at this revision: the 12 checks of GitHub passed for #344, also on Windows.

### What the maintainer accepted for the squadron

| # | Priority | What remains |
|---|---|---|
| S1 | P2, evidence gap | No real file of a transfer of the pilot, or of a missing, captured or wounded companion, was seen. These now move the squadron too |
| S2 | P3 | The sizes, the days and the frequency of the three encounters are a choice that the maintainer approved on paper. Nobody has played them |
| S3 | P3 | Only the men that the Dossier details count, so a squadron with few of them hardly feels a loss |
| S4 | P3 | A career that is not Belgian can refuse later Dossiers if a companion with a broken accent was stored first between #336 and #339, less than two hours apart. #339 corrected the older databases (G7). None of the maintainer's seven Dossiers had such a name on 2027-01-01 |
| S5 | P3 | A transfer dated before the move to these rules does not take away what the answer to encounter 21 gives the squadron |
| S6 | P3 | A story that accepts these rules can't go back to the older ones |

C1 to C7 and G1 to G6 stay as they are.

### Demonstration of the squadron

`scripts/demonstrate_story.py` now also checks that the invented loss takes the defined amount from the squadron, and that nothing of it is left 40 days later.

| Where | Revision | Result |
|---|---|---|
| Linux, copies of the maintainer's real files and an earlier copy of their database | The application of `7b8730a` | PASS: 3 stories moved from the older rules, their 99 events and all their states unchanged; 454 states equal when calculated again; the invented loss in the 1 story that goes on lowered the squadron, which came back |
| The maintainer's Windows computer | The application of `7b8730a` | **PASS.** 7 stories and 1568 events unchanged; 7 older stories moved with their states equal; 1549 states equal when calculated again; 35 of 35 orders equal; the 5 stories whose rules were made to fail were repaired; the invented loss in 6 stories gave 20 days of grief and lowered the squadron, which came back. No conversation was waiting, so none was answered |

### SEC-GATE for the squadron

1. The threat model was reviewed for this revision. This part adds no network use, credential, dependency, file or table. It adds one event
   type, the transfer of the pilot, and one amount in the stored answers, which the threat model already covers as part of the story.
2. `test_security_governance.py` and `test_dependency_policy.py` passed. The latest `Dependency audit` run (2026-12-28, at `31d4939d`)
   passed, and no dependency changed after it.
3. No finding with `priority:P0` or `priority:P1` is open. The open issues are #101 (P2), #131 (P3) and #155 (P3).
4. The gaps are the points above, and those of the earlier records.
