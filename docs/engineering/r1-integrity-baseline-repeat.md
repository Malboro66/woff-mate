# R1 repeated: Integrity Baseline (2026-12-31)

| Field | Recorded value |
|---|---|
| Review checkpoint | R1, repeated for the scope affected since the [first one](r1-integrity-baseline.md) |
| Audited integrated revision | `0ca056b5dee3cbff3e78754377a0b41d6f4fca39` (`main`) |
| Verdict | **FAIL: two P1 defects of data safety** |
| Product Gate A | **NOT APPROVED** at this audit; [decided later](product-gate-a-decision.md) |

An independent reviewer audited that revision with synthetic data, on Linux with Python 3.10. The
corrections below came later, with this record. The verdict does not change with them: they need
a check on integrated `main` before a Gate A decision.

## Findings of the first R1

The corrections of R1-001 to R1-008 and R1-010 to R1-019 are in the revision. For the seven that blocked or
carried the greatest risk (#96, #74, #142, #143, #144, #146 and #147) the reviewer produced the original failure again and the
result was right; for #74, only in part. R1-020 is closed. **R1-009, the demonstration, was open**: see
[below](#demonstration).

## New findings

| # | Priority | Finding | Disposition |
|---|---|---|---|
| N1 | P1 | The death of a companion got the day of an earlier flight when the Dossier was read before the pilot's log, as at every start | Corrected. The dated Dossiers correct the days already stored in the newspaper, not in the diary |
| N2 | P1 | A career stored before schema 3.5 stopped importing for ever, without a notice | Corrected. The old companions are set apart, kept, and never joined by name |
| N3 | P2 | A correction of the last flight replaced the player's own diary text | Corrected |
| N4 | P2 | A leave was shown against the recorded flights | Corrected. That a leave is a deduction remains a limit |
| N5 | P2 | A lower rank was written as a promotion | Corrected |
| N6 | P2 | An unknown end of a flight was stored as "Completed" | Corrected for new flights. One already stored keeps "Completed" |
| N7 | P3 | The migration guide listed real schema 2.2 databases as supported | Guide corrected. They are refused and left intact |
| N8 | P3 | `mission.log` names no career: two careers at the same minute in one squadron can exchange companions | Risk kept, documented under schema 3.9 |
| N9 | P3 | Observers that the simulator leaves in the Dossier of another career of the same nation enter the squadron | Risk kept, documented in [compatibility](../compatibility.md) |
| N10 | Gap | The threat model had not been reviewed since 2026-12-23 | [Reviewed](../security/threat-model.md) |
| N11 | P2 | Found with the maintainer's real files while preparing the demonstration: the return of a two-seater was not understood, which lost its damage and its effect on the squadron story, and the French commander's report was taken for the pilot's own | Corrected |

`woff/tests/test_repeated_r1_findings.py` covers N1, N3, N5 and N6. N2, N4 and N11 have tests beside the
older ones of the same behavior.

## Evidence at the audited revision

- Full suites: 4943 passed, 10 skipped. Pyright, Ruff and the graph validator passed.
- Databases written by the real code of 17 schemas, 3.1 to 3.18: the backup equals the original, IDs are
  kept, integrity and foreign keys are right, and a second opening changes nothing. A failure at each write restored
  the original, and the next try completed.
- The importing process killed at each of 178 writes, and 88 times at random moments: after a restart, no
  difference from an import without interruption.

## Audit areas

| Area | Result at the audited revision |
|---|---|
| Architecture, transactions, migration, SQLite and concurrency | No defect found |
| Identity, ingestion | Defect N2; risks N8 and N9 |
| Preservation and provenance; parsers; CLI, editor and presentation | Defects N1, N3 to N6 |
| Tests | The day of a companion's death was never exercised |
| Privacy and local use | The tests passed; gap N10 |
| Windows and other Python versions | Only through the CI |
| Graph, gates and documents | Defect N7 |

## Demonstration

`python scripts/demonstrate_recovery.py --config config.json` reads the campaign of the computer where it runs and
works only on copies. It checks a complete import against the number of flights and claims in the
game's files, a repeated import, imports killed while writing, a damaged database, the return of a backup, and
that no campaign file changed. In a copy of the player's own database it checks that the careers in the game have all
the flights and claims of the files, and that no record disappeared or lost a value. It does not judge
whether a changed value is right, and it counts the diary entries whose text changed. The report has counts and no name.

On 2026-12-31 it passed on Linux with copies of the maintainer's files: four pilots, 16 flights and
3 claims. The run on the maintainer's Windows computer, on integrated `main`, is still needed.

## What Gate A still needs

The [Gate A record](product-gate-a-decision.md) follows these points. At this audit they were:

1. A check of these corrections on integrated `main`.
2. The demonstration on Windows with the maintainer's own campaign and database.
3. The `SEC-GATE` record for that same revision.
4. The maintainer's explicit approval, which includes the risks N8 and N9 and the gaps below.

Not verified: native Windows beyond the CI, a power failure, a full disk, and a real database older than schema 3.5.
