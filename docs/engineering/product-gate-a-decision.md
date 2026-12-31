# Product Gate A: record for the decision

| Field | Recorded value |
|---|---|
| Decision | **APPROVED by the maintainer on 2026-12-31**, who accepted the points below. The question named A1, N8, N9 and the three tests that nobody ran, and linked this record, which lists the other risks and gaps |
| Approved revision | `47f6c9fb38ed9f5edc4be3f4d629f3d95e2a15cf` (`main`, schema 3.20) |
| Prepared on | 2026-12-31 |

Gate A asks whether the data that WoFF Mate keeps can be trusted. A change of code after this
revision is outside the approval until a check of what it affects.

The approval covers Gate A alone. Product Gates B, C and D stay unapproved, and with Gate B, P1 stays unauthorized.

## Repeated R1

The [repeated R1](r1-integrity-baseline-repeat.md) failed at `0ca056b`. The same independent reviewer checked
the corrections on integrated `main`, with synthetic data on Linux:

| Revision | Scope | Verdict |
|---|---|---|
| `34649044ae0b0b874dd1da58e14245bd9650ce65` | The corrections of N1 to N6 and N11, and what they could break | **PASS.** Full suites: 3810 and 1157 passed |
| `47f6c9fb38ed9f5edc4be3f4d629f3d95e2a15cf` | The new screens (#321), and the pilot's papers with schema 3.20 (#324) | **PASS only if the maintainer accepts A1 below**, which happened on 2026-12-31. No defect in migration, atomicity, identity or privacy |

At the second revision, 1027 failures were injected into the migrations of 18 schemas and 90 processes were killed in them.
An import was killed at each of its 76 writes. No result was wrong. A program of schema 3.19 refuses a 3.20 database and leaves it intact.

## What the maintainer accepted

| # | Priority | What remains |
|---|---|---|
| A1 | Decision | The Pilot Dossier shows a brevet number and date that WoFF Mate works out, as [documented](../pilot-papers.md), and only the page that edits them calls them a suggestion. The reviewer counts an invented value shown as a fact as a P1 defect. The maintainer asked for realistic numbers and approved the drawing. The value is not stored, and the player can change or clear it |
| N8 | P3 | `mission.log` names no career: two careers at the same minute in one squadron can exchange companions |
| N9 | P3 | Observers that the simulator leaves in the Dossier of another career of the same nation enter the squadron |
| A2 | P3 | A new pilot with the name and slot of an old one is told apart only if `PilotSquads` is on disk before his Dossier. In every set of the maintainer's real files seen, the last write of `PilotSquads` is older than that of the Dossier; the order at the first write was not observed |
| A3 | P3 | A note without the words `Final Status:` is still stored as `Completed`. No real file has shown one |
| A4 | P3 | In a career from schema 3.4 or older, a companion who is already dead in the first new Dossier gets no diary entry |
| A5 | P3 | The demonstration sees papers that were erased, not papers whose text was replaced. On Windows a temporary copy can stay in the user's temporary folder if a file is still open |

## Evidence gaps

- No test of a power failure, a full disk or a real database older than schema 3.5.
- Native Windows is covered by the CI and by the demonstration below, not by the reviewer.
- The gaps of the [threat model](../security/threat-model.md#evidence-gaps).

## Demonstration

| Where | Revision | Result |
|---|---|---|
| Linux, copies of the maintainer's real files and a real 3.18 database | `47f6c9f` | PASS: 4 pilots, 16 flights and 3 claims; 6 of 6 interrupted imports recovered; nothing lost of 237 records |
| The maintainer's Windows computer, own campaign and database, Python 3.10.11, 2026-12-31 | `47f6c9f` | PASS: 3 pilots, 14 flights and 3 claims; 6 of 6 interrupted imports recovered; nothing lost of 2488 records |

## SEC-GATE

1. The threat model was reviewed for this revision. The review added the player's own texts and the copies that the demonstration makes.
2. The privacy tests, `test_security_governance.py` and `test_dependency_policy.py` passed at this revision. The
   latest `Dependency audit` run (2026-12-28, at `31d4939d`) passed; no dependency changed after it.
3. No finding with `priority:P0` or `priority:P1` is open. The open issues are #101 (P2), #131 (P3) and #155 (P3).
4. The gaps are listed above.

Passing `SEC-GATE` approves no Product Gate. The maintainer's explicit approval does.
