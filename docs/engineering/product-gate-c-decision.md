# Product Gate C: record for the decision

| Field | Recorded value |
|---|---|
| Decision | **APPROVED by the maintainer on 2027-01-01**, who accepted the points below. The question named C1 to C7 in short form or linked this record, which lists them with the gaps |
| Approved revision | `91574d932210fb4b9e81bafc29a9f29b4806073c` (`main`, schema 3.21, story rules 2) |
| Prepared on | 2026-12-31 |

Gate C asks whether the small social core is coherent and testable: a deterministic model, persistent
relationships and safe simulation. The core is steps 1 to 15 of the [first version](../architecture/rpg-first-version-plan.md).
A change of code after this revision is outside the approval until a check of what it affects.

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
