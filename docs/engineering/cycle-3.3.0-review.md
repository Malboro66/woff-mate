# Cycle 3.3.0 review (2026-12-31)

**Scope:** the technical conditions of [`Q6-CYCLE-3.3.0`](quality-gates.md#q6-cycle-330-integrity-and-ingestion),
on integrated `main` at `39e531e6df3ca4a89198d191c9b30a9003a22e85`.
**Not in scope:** any Product Gate. This is neither the repeated R1 nor a Full Application Review.

The seventeen member issues are closed as completed on GitHub, their evals are implemented,
and their dependencies are satisfied. An independent reviewer then checked each condition with
focused tests, ten deliberate faults that the tests caught, and synthetic scenarios on
the integrated application.

| Condition | Result | Scenario beyond the existing tests |
|---|---|---|
| Atomic writes and rollback | Pass | A failure injected in each written table undid each pilot file, with the story and the service record. `mission.log` keeps the flight when a story fails, and the story completes in a later import |
| Partial sources keep the Dossier's statistics; zero is writable | Pass | All partial files, and a Dossier of zeros |
| Invalid configuration stops the start | Pass | Five invalid files; no database was created |
| Bounded admission, retries and pending work | Pass | 24 files with room for 2 |
| Stable snapshots | Pass | Existing tests only |
| Dates, order, identity and enrichment of missions | Pass | 120 orders of arrival of five files. In the 6 of 16 distinct results examined, only a table with an intended random draw differed |
| Same-name careers selected by stable ID | Pass | Ambiguous name refused, both IDs listed |
| Independent roots | Pass | Same slot, name and enlistment in two roots |
| SQLite contention: bounded, exactly once | Pass, finding 2 | Another program writing during a replacement |
| Dependent files without duplicates or loss | **Failed in a narrow case**, finding 1 | WoFF Mate opened and closed before each of five flights |
| Vacancy releases only the exact slot | Pass | Live deletion with the squadron story on |
| No false vacancy | Pass | Missing root at the start |
| Start repairs old bindings; reuse makes a new career | Pass | Same name and enlistment after a vacancy |

## Findings, both corrected with this record

1. **P2.** `PilotSquads` read again returned the pilot to the rank of its last record, and
   the next Dossier wrote the same promotion again in the diary. Only a record newer than the
   campaign date of the Dossier now changes it; any other fills gaps.
2. **P2.** An import that found another program writing failed at once and gave up after
   0.7 seconds. It now takes the write lock first and waits up to the documented five
   seconds in each of four tries. A Dossier already applied does not wait.

Both are older than the cycle's last issues. `woff/tests/test_partial_source_overview.py` covers them. The
same reviewer checked the corrections apart, after the audited revision.

## Limits kept

- Two pilots with the same name, slot, enlistment date and time stay one career.
- Careers joined, and diary entries repeated, by earlier versions are not repaired. A career
  taken back by one can still get one more repeated promotion.
- A transfer dated on the day that the Dossier has reached appears in the pilot's row with the next
  Dossier. The service record has it at once.
- With the database held for the whole start, each pilot can take about a minute to give up.
- The write lock is held while the campaign folder is checked: about four seconds with 6,000 files.
- A file kept for a retry can enter the next career if the slot changes pilots meanwhile.
- The scenarios were synthetic and ran on Linux. Windows has the focused checks of the CI.
- The reviewer did not cover the acceptance criteria of each issue, migrations of old databases, or the
  full suites. The suites, Pyright and the CI ran apart.

## Decision

The maintainer approved the completion of the cycle on 2026-12-31, after reading the result
of this review. That approval covers this pull request and closing #50. Product Gate A stays
unapproved.
