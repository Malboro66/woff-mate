# Evaluation catalog

## Purpose

WoFF Mate uses evaluation-driven development. Observable evidence is defined
before implementation. The smallest implementation is then accepted only when
the focused evidence and all applicable quality gates pass.

The machine-readable eval registry lives in
[`../architecture/project-graph.yaml`](../architecture/project-graph.yaml). This
document defines the human-readable contract and cycle aggregation rules.

## Current revision and evidence use

The [integrated governance checkpoint of 2026-12-23](governance-checkpoint-2026-12-23.md)
distinguishes implemented evals from pending aggregate product decisions.
This catalog's recorded `implemented` status proves only the linked scoped
evidence, **not** that another aggregate cycle, a Draft PR, or a real
WOFF data capture has passed. In particular, completed #96/#142/#146/#184/#193/#195
and the completed cycle 3.3.0 did not waive the review and demonstration of the
[Gate A decision](product-gate-a-decision.md), approved on 2026-12-31.
Do not change executable eval statuses to satisfy this checkpoint; modify the
graph only when supported implementation/review evidence justifies it.

## Eval types

| Type | Use | Preferred evidence |
|---|---|---|
| Deterministic | Database, parser, date, CLI, scheduler, migration, privacy, security, and RPG rules | pytest, sanitized fixtures, deterministic simulation, structural source checks |
| Judgment | Narrative quality, diagnostics, and future social experience | explicit rubric and human review |

WoFF Mate does not need an AI evaluation platform for deterministic behavior.

## Status values

| Status | Meaning |
|---|---|
| `planned` | The evidence contract exists but the implementation has not passed it |
| `implemented` | A concrete test or recorded procedure enforces the evidence |

Closing an issue requires its applicable evals to be implemented and passing.

## Completed corrective cycle 3.2.1

| Eval | Work item | Evidence | Enforcement |
|---|---|---|---|
| `EVAL-DIARY-001` | #26 | Editing Bob's diary changes no row owned by Alice | `woff/tests/test_woff_editor.py` |
| `EVAL-DIARY-002` | #26 | Empty input removes entries only for the selected pilot | `woff/tests/test_woff_editor.py` |

Cycle 3.2.1 records completed corrective scope. The graph does not claim a
public 3.2.1 release unless release evidence is recorded separately.

## Completed cycle 3.3.0

Issue #50 is the official tracker. The seventeen work items remain separate
issues and pull requests.

| Work item | Eval IDs | Required evidence |
|---|---|---|
| #34 | `EVAL-DB-001`, `EVAL-DB-002` | Atomic rollback and caller-owned transactions |
| #57 | `EVAL-PILOT-STATS-001`, `EVAL-PILOT-STATS-002` | Partial-source preservation and authoritative zero writes |
| #45 | `EVAL-CFG-001`, `EVAL-CFG-002` | Early validation and preservation of invalid personal config |
| #36 | `EVAL-SCHED-001`, `EVAL-SCHED-002` | Bounded scheduling and correct move handling |
| #42 | `EVAL-SNAP-001`, `EVAL-SNAP-002`, `EVAL-SNAP-003` | Exact stable snapshots, bounded simulated Windows retry, persistence-aware acknowledgement, and observer-first startup coverage |
| #40 | `EVAL-DATE-001`, `EVAL-DATE-002` | Canonical validation and deterministic ordering |
| #39 | `EVAL-MISSION-001`, `EVAL-MISSION-002` | Stable identity and non-destructive enrichment |
| #70 | `EVAL-IDENTITY-001`, `EVAL-IDENTITY-002` | Career isolation across slot reuse, same-name independence, and rejection of identityless persistence |
| #87 | `EVAL-CAREER-REUSE-EVIDENCE-001` | Sanitized evidence distinguishes replay from same-slot, same-name career replacement or records that the source structure cannot do so safely |
| #71 | `EVAL-PILOT-STATUS-001`, `EVAL-PILOT-STATUS-002` | Preservation of authoritative status and idempotent explicit transitions |
| #72 | `EVAL-DOSSIER-TXN-001`, `EVAL-DOSSIER-TXN-002` | Atomic rollback and exactly-once consistent Dossier state |
| #93 | `EVAL-CAREER-SELECT-001`, `EVAL-CAREER-SELECT-002` | Stable career selection and pre-mutation rejection of ambiguous names |
| #94 | `EVAL-ROOT-BINDING-001`, `EVAL-ROOT-BINDING-002` | Root-namespaced slot and persistent-career identity, including retired-career isolation, plus migration recovery evidence |
| #95 | `EVAL-PERSIST-RETRY-001` through `EVAL-PERSIST-RETRY-004` | Exactly-once persistence, same-mission derived-state correction, a stable retry bound across late notifications, and complete startup recovery coverage |
| #73 | `EVAL-VICTORY-MERGE-001`, `EVAL-DECORATION-MERGE-001` | Lossless same-minute victories and non-destructive enrichment of stable rows |
| #27 | `EVAL-DEFER-001`, `EVAL-DEFER-002` | Deferred reprocessing without loss or unbounded retention |
| #122 | `EVAL-PILOT-VACANCY-001`, `EVAL-PILOT-SPARSE-001`, `EVAL-PILOT-VACANCY-STABILITY-001`, `EVAL-PILOT-VACANCY-RESTART-001`, `EVAL-PILOT-VACANCY-REUSE-001`, `EVAL-PILOT-VACANCY-ISOLATION-001` | Exact namespaced vacancy, sparse-slot preservation, bounded false-vacancy protection, safe startup repair, new career identity on reuse, and cross-root idempotence |

### EVAL-CYCLE-330-001

The aggregate eval passes only when:

- all seventeen member issues satisfy their acceptance criteria
- every applicable member eval is implemented and passing
- dependency relations in the graph are satisfied
- focused tests, related tests, the full suite, and Pyright pass
- applicable database, concurrency, and Windows evidence passes
- project graph and public documentation reflect the delivered behavior
- `Q6-CYCLE-3.3.0` passes

Green CI alone does not pass this aggregate eval.

Issue #27 and its two deferred-ingestion evals reached `main` through PR #115.
Issue #122 implements the six confirmed pilot-slot vacancy evals below for
Dossier deletion or move-away. For #87, three copies of a real pilot slot
(2026-12-30: first flight, second flight, replacement) showed that the enlistment
date and time in `PilotSquads` stay the same for a career and change with a new
pilot; `woff/tests/test_same_name_career.py` checks the rule with synthetic files.
The [cycle review](cycle-3.3.0-review.md) checks the aggregate gate condition by
condition. Implementing #122 does not complete the aggregate gate.

### Implemented pilot-slot vacancy evals (#122)

All six evals are enforced by `woff/tests/test_pilot_vacancy.py`; the same focused
suite also runs in the Windows Python 3.10 CI job.

| Eval | Deterministic evidence |
|---|---|
| `EVAL-PILOT-VACANCY-001` | Live Dossier deletion releases exactly one binding; all historical tables stay unchanged; dependent deletion and valid zero counts never define occupancy |
| `EVAL-PILOT-SPARSE-001` | Deleting slot 1 preserves slot 2/3 identities, including sparse startup and the source-presence read contract |
| `EVAL-PILOT-VACANCY-STABILITY-001` | Complete observations span the bounded stability window; temporary replacement, invalid-but-present Dossiers, inaccessible subtrees, and root replacement do not vacate |
| `EVAL-PILOT-VACANCY-RESTART-001` | Reopen preserves the vacancy boundary; startup repairs an absent slot only for a complete, available root inventory |
| `EVAL-PILOT-VACANCY-REUSE-001` | Same-name and different-name reuse allocate a new career without inherited history; pre-vacancy retained snapshots cannot cross the persisted boundary |
| `EVAL-PILOT-VACANCY-ISOLATION-001` | Conditional release is idempotent; injected write failure rolls back binding and epoch together; a concurrent second root continues unchanged; confirmed proofs survive bounded retries and reserve admission capacity |

Q0 checked `main` at `47bbfcb` and the earlier fixes from #70/PR #88 (`018e6ba`),
#94/PR #104 (`bba867b`) and PR #107 (`da133e8`), #42/PR #83 (`f975c52`), and
#27/PR #115 (`39e8ef2`). PR #126 (`71a5d45`) registered #122 without implementing
vacancy. Before the production changes, both the live-deletion and sparse
restart regressions failed because the slot-1 binding remained. The correction
is limited to that missing lifecycle boundary; #87, #99, and UI implementation
remain separate.

Focused commands:

```bash
python -m pytest woff/tests/test_pilot_vacancy.py -q
python -m pytest woff/tests/test_stable_snapshot.py woff/tests/test_handler_integration.py woff/tests/test_privacy_contracts.py -q
python scripts/validate_project_graph.py
pyright
```

## Newly registered data-integrity evals

| Eval | Work item | Required evidence |
|---|---|---|
| `EVAL-CAREER-REUSE-EVIDENCE-001` | #87 | `PilotSquads` keeps the enlistment date and time of a career, so a same-slot, same-name replacement is another career and a replay is not. Two pilots enlisted at the same date and time stay one career (`woff/tests/test_same_name_career.py`) |
| `EVAL-PILOT-VACANCY-001` | #122 | Confirmed Dossier absence vacates only the exact namespaced slot; dependent sources cannot keep it occupied and historical data is preserved |
| `EVAL-PILOT-SPARSE-001` | #122 | Surviving sparse slots retain their original Pilot numbers and career bindings |
| `EVAL-PILOT-VACANCY-STABILITY-001` | #122 | Transient replacement, sharing failures, unavailable roots, and incomplete scans do not create false vacancy |
| `EVAL-PILOT-VACANCY-RESTART-001` | #122 | Startup repairs stale bindings only after a complete successful namespaced Dossier inventory |
| `EVAL-PILOT-VACANCY-REUSE-001` | #122 | Reuse after confirmed vacancy creates a new career identity without inheriting prior history, including same-name reuse |
| `EVAL-PILOT-VACANCY-ISOLATION-001` | #122 | Reconciliation, rollback, replay, and reuse remain idempotent and isolated across campaign namespaces |
| `EVAL-CAREER-SELECT-001` | #93 | Same-name careers stay separate in every query and editor flow selected by stable pilot ID |
| `EVAL-CAREER-SELECT-002` | #93 | Ambiguous names fail before export or mutation with a deterministic candidate contract |
| `EVAL-ROOT-BINDING-001` | #94 | Equal slots in distinct watched roots keep independent bindings and persistent career IDs, even after another root retires a same-name career, with correct dependent-file routing |
| `EVAL-ROOT-BINDING-002` | #94 | Any binding migration proves backup, integrity, rollback, and reopen behavior |
| `EVAL-PERSIST-RETRY-001` | #95 | Real transient SQLite contention retains the admitted generation and persists it exactly once after retry |
| `EVAL-PERSIST-RETRY-002` | #95 | Duplicate notifications cannot reset the four-attempt budget, including notifications received after active work drains |
| `EVAL-PERSIST-RETRY-003` | #95 | A pending correction with the same mission identity atomically aligns mission, diary, and RPG state after the retained generation completes |
| `EVAL-PERSIST-RETRY-004` | #95 | Startup waits cover source and dependent Dossier snapshots, four SQLite busy windows, and every bounded backoff delay |
| `EVAL-WINGMAN-IDENTITY-001` | #96 | Distinct same-name wingmen retain separate histories and personality ownership |
| `EVAL-WINGMAN-MERGE-001` | #96 | Poorer roster data cannot erase richer fields or reassign personality |
| `EVAL-DIARY-EMPTY-001` | #97 | Empty narrative in a retained block does not delete the row, while removed blocks follow explicit deletion semantics |
| `EVAL-CATALOG-STABILITY-001` | #98 | Empty, truncated, or changing input cannot replace the last known-good squadron payload |
| `EVAL-CATALOG-STABILITY-002` | #98 | Stable validated input replaces atomically and remains idempotent on replay |
| `EVAL-PILOT-PROVENANCE-001` | #99 | Partial sources preserve authoritative Dossier provenance and non-empty update time |
| `EVAL-PILOT-PROVENANCE-002` | #99 | Richer and poorer source replay converges without provenance regression |

## Planned wingman transfer feature evals

| Eval | Work item | Required evidence |
|---|---|---|
| `EVAL-WINGMAN-TRANSFER-001` | #101 | A confirmed transfer with reliable destination evidence creates exactly one event for the correct persistent wingman with source and destination squadrons |
| `EVAL-WINGMAN-TRANSFER-002` | #101 | A confirmed transfer without destination evidence creates exactly one event with an explicit unknown destination and never fabricates an assignment |
| `EVAL-WINGMAN-TRANSFER-003` | #101 | Same-squadron disappearance, partial or failed roster input, replay, and same-name members cannot produce a false or misattributed transfer |

## Independent presentation foundation

Issue #56 is completed documentation and architecture-contract work. It is
intentionally independent of, and is not a member of, the active 3.3.0
reliability cycle. Its applicable gates are Q0 and Q1 only; this record does not
claim Q5 or approval of Product Gate A or Gate B.

| Eval | Work item | Evidence | Enforcement |
|---|---|---|---|
| `EVAL-UI-FOUNDATION-001` | #56 | Proposed toolkit and read-only presentation boundaries are documented, linked, dependency-free, and structurally enforced | `woff/tests/test_architecture_contracts.py` |

## Read-only UI work

| Eval | Work item | Status | Evidence or required evidence | Enforcement |
|---|---|---|---|---|
| `EVAL-UI-DESIGN-001` | #79 | Implemented | The V2 reference and Site version 18 pass the bounded rendered audit: measured logical reflow, semantic states, lossless status labels, complete Tab sequences, per-control targets, read-only inventory, contrast and stable sparse-slot identity; CI replays immutable observations, not the live Site or Windows DPI | `woff/tests/test_architecture_contracts.py`, `woff/tests/test_ui_v2_evidence.py` |
| `EVAL-UI-STATES-001` | #80 | Implemented | Thirty synthetic fixtures and the 15-screen matrix enforce six shared states, separate global/list/detail contexts, explicit subject selection, retained career context, owner identity field placement, consistent identity, partial/conflicting fields, safe freshness, redacted settings, closed text and sanitized failures without production dependencies | `scripts/validate_ui_fixtures.py`, `tests/test_ui_state_fixtures.py`, `woff/tests/test_architecture_contracts.py` |
| `EVAL-UI-POLICY-001` | #135 | Implemented | The canonical UI development standard preserves repository authority, V2 accessibility, privacy, provenance, reduced motion, and toolkit-independent runtime boundaries | `woff/tests/test_ui_development_standard.py` |
| `EVAL-UI-CONTRACTS-001` | #81 | Implemented | Six frozen toolkit-independent snapshots enforce context-specific cardinality, safe retained observations, payload-free transitions, exact integer types, warnings unique and sorted by code, canonical nation/service, stable identities, defensive immutable values, sanitized diagnostics and optional-selection request lifecycle protocols, exercised only by #80 fixtures | `tests/test_ui_contracts.py`, `woff/tests/test_architecture_contracts.py` |
| `EVAL-UI-SPIKE-001` | #82 | Implemented | One PySide6 line records bounded packaging/resource feasibility, actual Python/Windows coverage and explicit deferred adoption/release gaps | `tests/test_ui_spike_evidence.py` |
| `EVAL-UI-SPIKE-002` | #82 | Implemented | Archived scaling, keyboard use, accessibility exposure, plugin behavior and licensing evidence support the final Conditional Go recommendation within its recorded limits | `tests/test_ui_spike_evidence.py` |
| `EVAL-P0-FLOW-001` | #140 | Implemented | Automated Qt-offscreen checks cover routing/navigation calls, focus results, career switching/isolation, state transitions/rendering, rail/layout behavior and close/reopen; they do not synthesize Tab/Shift+Tab, rail arrows, Enter/Space or selector keys. The maintainer-observed Windows walkthrough supplies those physical keyboard/selector and scaling observations | `tests/test_p0_desktop.py`, `docs/ui/p0-functional-desktop.md`, `docs/ui/evidence/issue-140-p0/windows-physical-walkthrough.md` |
| `EVAL-P0-BOUNDARY-001` | #140 | Implemented | Fixture-only execution structurally excludes live SQLite/WoFF, repository/parser/watchdog access, writes, launcher control, network, personal data, runtime AI and production social/RPG behavior | `tests/test_p0_desktop.py`, `docs/ui/p0-functional-desktop.md` |
| `EVAL-P0-DEMO-001` | #140 | Implemented | PR #173/CI #303, reproducible source and prototype-bundle launch, committed Linux Qt-offscreen captures with SHA-256 inventory, and recorded Windows 10 source/bundle walkthroughs at 100/125/150/200% satisfy only `Q4-P0-PROTOTYPE`; they do not satisfy full Q4, establish an installer or production distribution, or accept a production toolkit | `tests/test_p0_desktop.py`, `docs/ui/p0-functional-desktop.md`, `docs/ui/evidence/issue-140-p0/windows-physical-walkthrough.md`, `docs/ui/evidence/issue-140-p0/SHA256SUMS` |
| `EVAL-UI-ADOPTION-MATRIX-001` | #177 | Implemented | Optional pinned UI extra, Qt-free base, mixed-binding rejection and executed Python 3.10–3.14 source key/accessibility probe; results are revision-bound in the readiness record | `tests/test_ui_adoption.py`, `scripts/ui_adoption_probe.py`, `.github/workflows/ui-adoption.yml` |
| `EVAL-UI-ADOPTION-PACKAGE-001` | #177 | Implemented | Separate fixture candidate, endpoint package/startup and native UIA harness; physical Windows 10 Pro build 19045 delta passed at real 100/125/150/200% with raw physical reports for the run #8 candidate and separate maintainer attestation; bounded evidence complete and integrated at `f394ece9`; repeated R2 recommends retention; explicit ADR decision remains separate | `ui_adoption.spec`, `scripts/validate_ui_adoption_windows.ps1`, `docs/ui/ui-adoption-readiness.md`, `docs/ui/evidence/issue-177-physical-windows10/README.md` |
| `EVAL-UI-ADOPTION-LICENSE-001` | #177 | Implemented | Actual bundle inventory, source/hash identities, restricted modules/plugins and explicit engineering LGPL disposition; Virtual Keyboard prohibited; public-release obligations deferred | `scripts/ui_adoption_inventory.py`, `docs/ui/ui-adoption-licensing.md`, `tests/test_ui_adoption.py` |
| `EVAL-R2-REVIEW-001` | `review-r2` | Implemented | Repeated R2 at integrated `main` `f394ece9d139b9af1a0ae14faea5d7982816a33a`: GO / Recommend Retain — PySide6 + Qt Widgets 6.11.2. Records the completed technical review, not ADR acceptance by itself; the separate maintainer decision accepted PySide6 + Qt Widgets 6.11.2 on 2026-10-05. Physical Windows 11 and clean-machine end-user execution are not toolkit-retention prerequisites under #175. P1/live integration remains separately blocked until every applicable Product Gate A/B decision is explicitly approved under Q5 | `docs/engineering/r2-ui-architecture-review-repeat.md`, `woff/tests/test_ui_adoption_governance.py`, `woff/tests/test_product_milestones.py` |

The [#82 exploratory report](../ui/pyside6-spike-82.md) archives Windows 10
measurements and deterministic replay checks in `tests/test_ui_spike_evidence.py`.
The report's 2026-09-27 maintainer disposition concludes evidence collection
with Conditional Go for the architecture/product process. Windows 11 and
clean-machine runs were not performed and remain historical evidence gaps;
under #175 neither is a toolkit-retention prerequisite. Windows 11 remains
unvalidated project runtime evidence, while clean-machine validation remains
full-Q4/release/Product-Gate-D work. Remaining Python execution, true cold
starts, native DPI and final distribution validation retain their applicable
future scopes; screen-reader speech is not a current product requirement and
was not manually verified. Keyboard, focus, semantics, UIA and scaling remain
relevant. PR #165 is now squash-merged and #82 is closed as Completed. Both
spike evals are Implemented through the existing deterministic evidence replay;
this records bounded feasibility, not completion of deferred release work. The
[post-spike ADR decision](../architecture/adr-ui-toolkit.md#post-spike-p0-authorization-2026-09-28)
records integrated `main` at `20f742868a71e2092b8a82397304fef668638bed` and the
maintainer's authorization of PySide6 + Qt Widgets 6.11.2 for experimental P0
only. The ADR was Proposed at this historical P0 checkpoint; it was subsequently
accepted by the maintainer on 2026-10-05. Historical evidence is unchanged, and
no new external evidence campaign or Product Gate is authorized.

The executable UI-architecture sequence is #81 -> #82 -> P0/#140 -> first R2
HOLD -> bounded UI adoption-readiness -> repeated revision-bound R2 -> explicit
toolkit ADR decision. P1/live integration is a separate subsequent transition:
it requires the retained toolkit **and explicit approval of every applicable
Product Gate A/B decision under Q5**. #82 belongs to cycle 3.4.0, and its #81
dependency records the near-term order; earlier disposable exploration is not
completion of that sequence. #140/P0 is integrated and completed, all of its
dependencies and its dependency into R2 are satisfied, and the three P0 evals
above bind automated evidence separately from maintainer-observed physical
Windows evidence.

The [first R2 review](r2-ui-architecture-review.md) is pinned to integrated
`main` `bfa7647ac94cafba658a077e52a55a3c2240a4dd` and records **HOLD /
Conditional No-Go for production retention**. Its earlier backlog/Planned state
belongs to that historical checkpoint; the original record remains unchanged.
Issue #175 re-scoped retention evidence and #177/PR #178 completed and integrated
that evidence. The [repeated R2](r2-ui-architecture-review-repeat.md) audits
`f394ece9d139b9af1a0ae14faea5d7982816a33a` and records **GO / Recommend Retain —
PySide6 + Qt Widgets 6.11.2**. `review-r2` is now done and `EVAL-R2-REVIEW-001` is
Implemented for the completed technical review. Neither review state independently constitutes formal ADR acceptance; that
separate maintainer decision was made on 2026-10-05.
A scope-impact determination may cover only unrelated, non-material intervening
changes between the audited revision and the final decision; it cannot replace
review of material changes. P1 remains unauthorized and Product Gates B and D remain
unapproved. `review-r2` remains a repository review work item outside engineering
cycle membership, not a newly numbered GitHub issue.

### Product policy enforcement

`EVAL-PRODUCT-POLICY-001` belongs to #139 and is enforced by
`scripts/validate_project_graph.py` and `woff/tests/test_product_milestones.py`.
It validates Q5's mandatory policy/evidence references, revision rules,
cross-document navigation, cycle membership and the P0/R2 sequence. Implemented
policy checks do not claim that a Full Application Review, P0 or any Product
Gate has passed. The [product-milestone policy](product-milestones.md) defines
the canonical review record and scope-impact rule; Q5 requires both a review
and a demonstrability record at every Gate A-D decision.

### R1 Integrity Baseline governance

The [revision-bound R1 record](r1-integrity-baseline.md) audited integrated
`main` `f8da6c3d4da3264c025303d851f8bd2fcf1d8f4b` and records
**FAIL — confirmed blocking defects exist**. `EVAL-R1-REVIEW-001` enforces the
review identity, SHA, verdict, finding classification and unapproved Gate A
status. `EVAL-R1-GOVERNANCE-001` belongs to #148 and enforces the resulting
issue, dependency, cycle and revision-validity reconciliation. Neither eval
claims that the defects are fixed or that Gate A has passed.

| Eval | Work item | Status | Required evidence or recorded result |
|---|---|---|---|
| `EVAL-STARTUP-RECURSIVE-001` | #142 | Implemented | Recursive positive startup inventory matches live observation and defers incomplete scans safely |
| `EVAL-TXN-INTERRUPT-001` | #143 | Implemented | Process-level interruption rolls back outer and nested composable transactions without masking the primary failure; transaction state remains reusable after interruption |
| `EVAL-LIVE-COMPLETENESS-001` | #144 | Implemented | Parser-proven incomplete Log, Claims, and Squads generations are rejected before persistence; complete and valid zero-record generations remain idempotent |
| `EVAL-WINDOWS-VALIDATION-001` | #145 | Implemented | Native Windows full-suite/Pyright use deterministic interpreter, file-mode and subprocess-encoding contracts |
| `EVAL-EVIDENCE-BYTES-001` | #145 | Implemented | Supported Windows checkouts preserve byte-sensitive immutable evidence hashes |
| `EVAL-DERIVED-RECOVERY-001` | #146 | Implemented | New missions, their diary entries and the latest RPG state commit atomically; failure or process exit leaves no partial import and the next import converges |
| `EVAL-SNAPSHOT-BOUNDS-001` | #147 | Implemented | Snapshot acquisition and retry retention obey an explicit composable byte bound |
| `EVAL-R1-REVIEW-001` | `review-r1` | Implemented | Exact audited SHA, FAIL verdict, classifications, owners and Gate A status are recorded |
| `EVAL-R1-GOVERNANCE-001` | #148 | Implemented | Graph, catalog, gates, milestone policy and dependency state agree with the R1 record |

#142–#147 are tracked outside cycles 3.3.0 and 3.4.0. Their R1/Gate A impact
does not silently rewrite historical engineering-cycle membership. Any later
cycle assignment requires its own explicit governance change and architecture
or milestone rationale.

### Implemented live-ingestion completeness eval

`EVAL-LIVE-COMPLETENESS-001` is enforced by
`woff/tests/test_live_ingestion_completeness.py`. The production
`FileProcessor` evaluates the existing parser completeness metadata before the
first persistence call. Declared-count mismatches and rejected records in Log,
Claims, and Squads sources return the typed permanent-rejection reason
`incomplete-source`, preserve all authoritative SQLite state, and remain
eligible for a later complete filesystem generation. Complete Log and Claims
sources, valid zero-record generations, and supported PilotLog records that do
not create a mission remain accepted. Same-generation replay is still
suppressed by the stable-snapshot generation contract.

Q0 reproduced the defect on `main` at
`9601ec29dc6640e1c932d156c9860406a0775205`: a synthetic Pilot Log declared two
records, physically contained one valid record, exposed `is_complete=False`,
then returned live `success` and persisted that mission. The equivalent
command path from #75/PR #108 returned runtime failure. The correction adds the
missing live application-boundary check; it does not change parser formats,
stable snapshot acquisition, retry/deferred scheduling, vacancy semantics, or
the database schema.

### Implemented native Windows validation evals

- `EVAL-WINDOWS-VALIDATION-001` is enforced by the repository-local Pyright
  environment configuration, the command/query subprocess regressions, and the
  native validation recipe in `CONTRIBUTING.md`. Python 3.10 file-mode
  instrumentation uses only portable `os` flags, and UTF-8 producer and
  consumer settings are explicit without requiring `PYTHONUTF8`.
- `EVAL-EVIDENCE-BYTES-001` is enforced by `.gitattributes`, the architecture
  contract that resolves every raw-hashed text payload through
  `git check-attr`, and the existing strict manifest/evidence validators.
  Approved evidence bytes and manifest hashes remain unchanged.

### Security Baseline governance

The [2026-09-10 Security Baseline record](security-baseline-2026-09-10.md)
audited integrated `main` at
`736c43df86d686c07aadd549c14105feaf59f89d`. It preserves the reproduced and
observed finding ownership without duplicating the R1 record or creating a
parallel security roadmap. Public distribution remains
unapproved.

| Eval | Work item | Status | Required evidence |
|---|---|---|---|
| `EVAL-OUTPUT-PATH-ISOLATION-001` | #151 | Implemented | `woff/tests/test_output_path_isolation.py`, related configuration/handler regressions and the Windows CI step prove equal/descendant rejection, canonical/case/identity alias handling, pre-open validation, sanitized diagnostics, valid external outputs and synthetic-source-byte preservation |
| `EVAL-MAIN-PROTECTION-001` | #152 | Implemented | [Read-only GitHub verification](main-protection-2026-09-27.md) records that `main` requires pull requests with zero approving reviews, requires exactly `Tests (Python 3.10)`, `Tests (Python 3.14)`, `Pyright`, and `Windows smoke test` from GitHub Actions, blocks force pushes and deletion, and has no configured bypass actors |
| `EVAL-SUPPLY-CHAIN-001` | #153 | Implemented | `woff/tests/test_dependency_policy.py` and the workflows prove hashed locks, full-SHA Actions and an audit of every locked version; the [dependency policy](dependency-policy.md) defines severity, exceptions and updates |
| `EVAL-SECURITY-GOVERNANCE-001` | #154 | Implemented | `woff/tests/test_security_governance.py` proves that the [threat model](../security/threat-model.md) covers the seven required threats with existing evidence, that `SEC-GATE` is part of Q5, and that the repository has no known credential format, local data file or privileged workflow |
| `EVAL-RELEASE-PROVENANCE-001` | #155 | Planned | Public binaries bind to reviewed source/build inputs and provide checksums, SBOM/provenance evidence, a signing decision, and trusted promotion |

`EVAL-MAIN-PROTECTION-001` is implemented. GitHub ruleset `24065034` is the
live enforcement mechanism; `woff/tests/test_product_milestones.py` validates
only the recorded evidence contract and repository-governance consistency and
does not query GitHub. On 2026-12-23 the maintainer added two required checks to
the ruleset, `Experimental P0 desktop (Linux offscreen)` and
`Adoption (windows-latest, Python 3.10)`; every other rule is as recorded on
2026-09-27. `EVAL-SUPPLY-CHAIN-001` and
`EVAL-SECURITY-GOVERNANCE-001` are also implemented. `EVAL-RELEASE-PROVENANCE-001`
remains planned without fabricated `enforced_by` paths. #151–#155 remain outside the existing Q6 cycles.
#151's guardrail is implemented in merge commit
`a585525caca2767fa373c2cbf185431c9fcea76c`, which is present in the R2-audited
`main`; PR #174 reconciled its graph/eval state and GitHub Issue #151 is closed
as Completed. The former still-open issue state is historical and no longer a
current implementation blocker. #153 and #154 are complete, while
#155 is required only before public binary distribution.

### SDD pilot governance

`EVAL-SDD-GOVERNANCE-001` belongs to Issue #157 and is enforced by
`woff/tests/test_sdd_governance.py`. It checks the ordinary project-graph work
item and reciprocal eval ownership, the #151 -> #157 dependency, the
exact-revision maintainer approval contract, the custom-agent tool allowlists,
and the fresh-context Independent Reviewer handoff. PR #158 integrated the SDD
foundation in `main` commit
`6d136097c80a3aad9b7a6c339746a7ee28a1168f`. Issue #157 is therefore `done`,
and the #151 dependency on #157 is `satisfied`. #151 subsequently completed its
approved SDD and implementation path in merge commit `a585525caca2767fa373c2cbf185431c9fcea76c`.
The historical sequencing requirement remains preserved; it is no longer a
current implementation blocker.

### #136 closure discrepancy

Historical record verified on 2026-09-07 against integrated `main`
`a411cc7d3d70e993958b9056483d35ed02248d42`:
[Issue #136](https://github.com/Malboro66/woff-mate/issues/136) is closed as
completed on GitHub. Its timeline records closure on 2026-09-03, two seconds
after [PR #137](https://github.com/Malboro66/woff-mate/pull/137) merged. That PR
changed only `project-graph.yaml`, expressly registering planned work without
implementing or closing #136. No merged nation/service implementation was found.
The earlier [PR #120](https://github.com/Malboro66/woff-mate/pull/120) implemented
#38's exact aliases and raw unknown preservation, not #136's closed domain.

| #136 eval | Historical audited-main evidence and remaining gap | Historical disposition |
|---|---|---|
| `EVAL-NATION-DOMAIN-001` | `woff/maps.py` still maps Britain to RFC; `woff/models.py` exposes one `nation` string. `test_normalize_nation_known` in `woff/tests/test_normalization.py` expects RFC/French/etc., not separate GB/FR identities and services | Planned |
| `EVAL-NATION-PARSER-PARITY-001` | `woff/parsers/xml_parser.py` uses `normalize_nation`, retaining unknown text; `woff/parsers/dossier_parser.py` uses `resolve_nation_alias`, accepting only recognized aliases. No shared known/missing/unsupported nation-service contract | Planned |
| `EVAL-NATION-PROVENANCE-001` | `test_normalize_nation_unknown` and `test_short_nation_aliases_do_not_match_inside_other_names` protect #38 raw unknown normalization, but do not prove separate supported identity/state and recoverable evidence across ingestion/persistence | Planned |
| `EVAL-NATION-MIGRATION-001` | `woff/database.py` retains `pilots.nation TEXT`; no nation/service migration or corresponding reopen/rollback evidence exists | Planned |
| `EVAL-NATION-PRESENTATION-001` | The immutable UI V2 evidence's `source/app/view-models.ts` still exposes `serviceOrNationLabel`; no production canonical nation/service consumer exists | Planned |

At that audit, the graph preserved #136 as `backlog`, all five evals as `planned`
without fabricated `enforced_by` paths, and #81's dependency as `unsatisfied`.
This was an explicitly documented GitHub/repository inconsistency, not proof of
completion or an instruction to reimplement completed behavior. R1 later
confirmed the missing implementation on audited `main` `f8da6c3d` and #136 was
reopened on 2026-09-08 for its actual acceptance criteria.

The #136 implementation now registers all five evals as `implemented`, enforced
by `woff/tests/test_nation_domain.py`: five closed nation codes, three separate
British services, all existing exact aliases, XML/Dossier/Mission.log parity,
missing/unsupported states, recoverable raw evidence, and independent safe
presentation labels in actual CLI/report consumers. Parser and normalization
regressions also use the canonical nation/service semantics.
`EVAL-NATION-MIGRATION-001` tests deterministic legacy interpretation with no
schema migration: original rows and schema remain unchanged, parsed evidence
survives reopen, and failed writes roll back. It does not claim migration DDL.
See [the domain and persistence decision](../architecture/nation-service.md).
PR #164 subsequently merged that implementation into `main` at
`143226d0f1752686efa25f9db45efaac88b34c10`. The historical discrepancy is
therefore resolved: #136 is `done`, and #81 consumes its canonical presentation
value instead of the deprecated combined label.
Product gates and aggregate cycle completion remain separate decisions.

Issue #79 is complete. Its repository design artifacts are
`docs/ui/ui-v2-reference.md`, `docs/ui/ui-v2-visual-system.md`, and
`docs/ui/ui-v2-walkthrough.md`. The architecture contract verifies the required
screen IDs, stable-career boundary, persistent sparse `PilotN` source-slot
labels, data-honesty vocabulary, material rules, focus/scaling coverage,
synthetic labeling, repository links, immutable evidence, and completed
governance state. It also preserves the absence of GUI runtime dependencies.
The published
[WoFF Mate UI V2 Site](https://woff-mate-ui-v2.pilotohans.chatgpt.site/)
replaces Figma as the active rendered source. Its
[recorded audit](../ui/ui-v2-rendered-audit.md) passes all 15 screen IDs at four
logical profiles, all 14 shared semantic states on representative DOS-01,
12 status inputs, 28 complete Tab sequences, per-control pointer targets and
read-only inventories. It also records conservative contrast bounds, same-name
career isolation and persistent slots. It is not native Windows DPI testing
or a full semantic-state/screen/profile cross-product.
`EVAL-UI-DESIGN-001` is implemented by the immutable
`UIV2-SITE-2026-09-01-AUDIT-4` evidence revision, architecture contract and
semantic replay/mutation tests. The pinned browser driver produces fresh
observations; Python CI verifies archived content, geometry and source hashes,
not the mutable public Site. Audit 1–3 remain immutable historical evidence.

Issue #80 is complete. Its [state matrix](../ui/screen-state-matrix.md) and
[fixture inventory](../../woff/tests/fixtures/ui_states/README.md) satisfy the
fixture prerequisite for #81 and #82. Issue #81 is now implemented by the
[immutable application contracts](../ui/application-contracts.md); #82 is complete
as bounded toolkit-feasibility work through PR #165.
The isolated fixture suite runs outside `woff/tests` to avoid its persistence
setup; the validator also runs under `python -I -S` with integration imports
and events blocked by a regression test. None of these items adopts Qt,
creates a production UI, or approves Product Gate A or Product Gate B.

Issue #135 is independent UI governance work and is not an aggregate cycle
member. `UI-GOV-001` and `EVAL-UI-POLICY-001` make its repository authority,
accessibility, privacy, provenance, reduced-motion, and runtime-dependency
boundaries discoverable and enforceable without making the policy a release
blocker.

### Implemented scheduler evals

- `EVAL-SCHED-001` is enforced by deterministic burst, Windows alias,
  coalescing, saturation, metrics, submission-failure, and shutdown tests in
  `woff/tests/test_ingestion_scheduler.py`.
- `EVAL-SCHED-002` is enforced by destination identity tests in
  `woff/tests/test_ingestion_scheduler.py` and tmp-to-watched/move-away coverage
  in `woff/tests/test_handler_integration.py`.

### Implemented snapshot evals

- `EVAL-SNAP-001` is enforced by deterministic snapshot/parser and processing
  contract tests in `woff/tests/test_stable_snapshot.py`. They prove that parsers
  consume verified bytes, changed generations retry, failed identity or
  persistence remains unacknowledged, and an acknowledged unchanged generation
  is suppressed.
- `EVAL-SNAP-002` is enforced by bounded denial, disappearance, replacement,
  mutation, backoff, saturation, and drained-shutdown simulations in
  `woff/tests/test_stable_snapshot.py` and
  `woff/tests/test_ingestion_scheduler.py`. These are deterministic simulations;
  this evidence does not claim a Windows-native run.
- `EVAL-SNAP-003` is enforced by
  `TestWatchdogStartup::test_live_file_created_after_observer_start_is_not_baseline_submitted`
  in `woff/tests/test_handler_integration.py`. Synchronization events create an
  approved file only after observer startup, exclude it from baseline globbing,
  coalesce a canonical duplicate, process its live generation once, and verify
  drained scheduler shutdown.

### Implemented persistence retry evals

- `EVAL-PERSIST-RETRY-001` is enforced by real SQLite `BEGIN IMMEDIATE`
  contention through the production `FileProcessor` and `EventScheduler` path
  in `woff/tests/test_persistence_retry.py`. The tests retain the exact verified
  source bytes and Dossier-backed identity, release the writer lock, and prove
  one automatic idempotent persistence replay. A pending newer event remains
  coalesced until the retained generation succeeds or reaches a terminal bound.
- `EVAL-PERSIST-RETRY-002` is enforced by the same module. Four total attempts
  use fixed scheduler backoff of 0.1, 0.2, and 0.4 seconds. Duplicate events for
  unchanged bytes do not reset that budget, even when they arrive after the
  active path drains. Exhaustion retains the terminal generation in a bounded
  cache, and shutdown emits filename-only diagnostics.
- `EVAL-PERSIST-RETRY-003` is enforced by the same module. A deterministic
  post-merge read failure rolls back the mission, propagates as a transient
  outcome, and replays the mission with its RPG and diary effects before processing a
  pending correction with the same natural identity. The correction replaces
  the mission-derived diary and RPG state in the correction transaction.
- `EVAL-PERSIST-RETRY-004` is enforced by
  `woff/tests/test_persistence_retry.py` and
  `woff/tests/test_handler_integration.py`. The startup phase budget includes
  source snapshot stability, the additional Dossier snapshot required by each
  dependent path, four five-second SQLite busy windows, all 0.7 seconds of
  scheduler backoff, and a bounded phase margin. The watchdog consumes that
  calculated budget instead of using only file-stability time.

### Implemented deferred ingestion evals

- `EVAL-DEFER-001` is enforced by
  `woff/tests/test_handler_integration.py` and
  `woff/tests/test_deferred_ingestion.py`. Deterministic concurrent tests admit
  Log, Claims, and Squads before their Dossier, retain the exact verified source
  bytes, and release them only after the matching campaign-root and slot
  identity persists. Duplicate notifications converge to one mission, victory,
  and diary entry while authoritative Dossier statistics remain unchanged.
- `EVAL-DEFER-002` is enforced by
  `woff/tests/test_deferred_ingestion.py`. Dependency work stays inside the
  existing canonical-path scheduler bound and retains at most 64 MiB globally.
  Queued and in-flight dependency replays remain charged to that byte bound.
  Four total attempts and a five-minute lifetime are fixed defaults. Exhaustion,
  expiry, memory saturation, and replay submission failure preserve an accepted
  newer coalesced generation with a fresh budget; shutdown follows the explicit
  cancellation policy. Startup can continue once a dependency is safely
  retained, while the monitor enforces its lifetime. Each admitted path keeps
  one matching resolution epoch across dependency processing and persistence
  backoff, so the race metadata is bounded by scheduler admission. Exhausted
  persistence generations retain only a marker, not snapshot bytes. All terminal
  diagnostics are filename-only, and a transient SQLite failure after dependency
  release continues through the existing persistence policy.

### Implemented canonical temporal evals

- `EVAL-DATE-001` is enforced by calendar, parser, write-boundary, legacy-row,
  campaign-engine, and RPG regressions in
  `woff/tests/test_normalization.py`, `woff/tests/test_xml_parser.py`,
  `woff/tests/test_mission_log_parser.py`,
  `woff/tests/test_temporal_contract.py`,
  `woff/tests/test_rpg_system.py`, and
  `woff/tests/test_campaign_engine.py`, plus initial/runtime filesystem-time
  regressions in `woff/tests/test_stable_snapshot.py`. New missions require a
  real date and, when supplied, a real clock time. Accepted values are stored
  as `YYYY-MM-DD` and `HH:MM`; missing time is `""`. Day-first numeric dates
  are the default, while the confirmed `Mission.log` format is parsed
  month-first explicitly. In flexible campaign XML, a decimal-only generic
  `Time` value is retained as flight duration rather than misclassified as a
  clock; explicit clock fields and clock-shaped generic values still use the
  strict time contract.
  Invalid parser records are rejected and invalid direct writes are quarantined
  with category-only diagnostics.
- `EVAL-DATE-002` is enforced by
  `woff/tests/test_bugfixes_review.py` and
  `woff/tests/test_temporal_contract.py`. Date-dependent reads canonicalize in
  memory without modifying an existing database, exclude rows with invalid
  dates, demote missing or malformed legacy times below known times on the same
  date, and break equal timestamps by mission type, aircraft, sector, source,
  and stable row ID. RPG history is therefore valid-only and newest-first.

`get_pilot_game_date()` returns `None` when neither mission history nor a real
career start date exists. Mission, life, and wingman derived effects reject a
missing game date instead of inventing `1917-01-01`. This issue performs no
schema migration and no cleanup or rewrite of an existing campaign database.
Valid legacy date/time spellings participate in the same in-memory mission
identity during writes and lookups, so a canonical reimport retains the
original row ID without rewriting its stored text. Malformed legacy values are
not assumed to identify a valid incoming mission. Child victories supplied
with that reimport are linked to the retained stored mission ID rather than the
discarded incoming ID. If an incoming mission is quarantined for an invalid
date, invalid time, or ID collision, victories explicitly linked to that
rejected ID are quarantined with it while independent victories remain valid.
Filesystem creation/modification times remain observation metadata and are
never passed to campaign effects as historical game dates. A Dossier wingman
comparison uses the latest stored game date when available; if the career has
none yet, it may use the canonical incoming Dossier start date before the core
merge so that the first dated roster event is not lost.

### Implemented mission merge evals

- `EVAL-MISSION-001` is enforced by
  `woff/tests/test_mission_upsert.py`. Reimport resolves the canonical natural
  identity supplied by Issue #40, updates the existing row in place, retains
  its `missionId`, keeps diary foreign keys valid, remains idempotent, and
  reports inserted, updated, and unchanged records separately.
- `EVAL-MISSION-002` is enforced by
  `woff/tests/test_mission_upsert.py`, with parser provenance checks in
  `woff/tests/test_mission_log_parser.py` and
  `woff/tests/test_xml_parser.py`. Row-level source authority is, from highest
  to lowest: live `mission.log` debrief, XML, historical `PilotNLog.txt`, and
  unknown sources. A lower source may fill an empty or parser-default field but
  cannot replace richer stored data.

The immutable identity fields are `pilotId`, `date`, `time`, `missionType`,
and `aircraft`; a merge also never replaces the stored row ID. Mutable text
fields are `duration`, `altitude`, `sector`, `squadron`, `weather`, `result`,
and `notes`. Blank text never erases stored text, while `Unknown` weather and
`Uneventful` results are treated as parser defaults rather than enrichment.
Positive contact and claim counts may enrich an empty/default count; a same- or
higher-authority source may correct another positive value. Default zero never
erases a positive value. Damage and wound flags are monotonic because current
parser models cannot distinguish an explicit false correction from an absent
field: `True` enriches `False`, while a parser-default `False` never clears
stored evidence. The row retains the highest-authority source observed.

This mission contract changes no schema and rewrites no mission identity field
in an existing campaign database.

### Implemented victory and decoration merge evals

- `EVAL-VICTORY-MERGE-001` is enforced by
  `woff/tests/test_victory_decoration_merge.py` and
  `woff/tests/test_victory_identity_migration.py`. Claims and XML parsers create
  privacy-safe identities from the sanitized source basename plus deterministic
  record position. Schema 3.4 maps each identity to a stable victory row. Two
  same-minute, same-type positions remain distinct, exact replay is idempotent,
  and the migration removes the lossy natural-key constraint without changing
  existing IDs, ownership, data, or mission relationships.
- `EVAL-DECORATION-MERGE-001` is enforced by the same tests. Unambiguous richer
  victory data and decoration date/citation data update the stable row in place.
  Source authority is XML, then `PilotNClaims.txt` or `PilotNDossier.txt`, then
  unknown input. Blank or lower-authority values never erase richer state;
  equal-authority conflicts and ambiguous cross-source occurrence matches are
  preserved as unresolved, category-only diagnostics.

Victory insertion links an otherwise unassociated row only when one positive-
claim mission for the same pilot and canonical date has a compatible start
time. It never rewrites `missions.claimsCount`: that value remains independent
source evidence. A difference between it and the associated victory-row count
is retained and reported as `count-mismatch`. Every batch emits inserted,
updated, unchanged, and unresolved counters. Backup, rollback, integrity,
foreign-key, and reopen evidence covers the 3.3-to-3.4 migration.

### Implemented career identity evals

- `EVAL-IDENTITY-001` is enforced by
  `woff/tests/test_pilot_identity.py`,
  `woff/tests/test_pilot_identity_migration.py`, and
  `woff/tests/test_handler_integration.py`. The tests preserve IDs and every
  covered relationship through schema 3.2, rotate a reused slot to a distinct
  career, reject a partial file observed against a changed Dossier, and prove
  that the old career receives no new fields, mission history, or diary effects.
- `EVAL-IDENTITY-002` is enforced by
  `woff/tests/test_pilot_identity.py`,
  `woff/tests/test_campaign_engine.py`,
  `woff/tests/test_handler_integration.py`, and
  `woff/tests/test_privacy_contracts.py`. The tests keep same-name careers in
  separate slots independent, target derived state by explicit career ID,
  reject identityless XML and `Mission.log` writes, and constrain rejection
  diagnostics to sanitized filename, reason category, and slot.

Same-name replacement in the same pilot slot remains an explicit evidence gap:
without sanitized longitudinal Dossier samples, an equal slot-and-name Dossier
is treated as a replay. The `needs-real-fixture` follow-up does not weaken or
block the verified Issue #70 cases.

### Implemented campaign-root namespace evals

- `EVAL-ROOT-BINDING-001` is enforced by
  `woff/tests/test_campaign_namespace.py`,
  `woff/tests/test_pilot_identity.py`, and
  `woff/tests/test_handler_integration.py`. Equivalent Windows
  spellings map to one privacy-preserving root namespace, distinct roots retain
  independent `(campaign_namespace, slot)` bindings, and Log, Claims, and Squads
  input is routed only to the career in its own root. The corrective regression
  also proves that Root B retains its incoming stable career ID when Root A has
  retired an unbound same-name career in the same slot; subsequent dependent
  input updates only Root B.
  `PilotIdentityEvidence.binding_key` exposes the composite identity for #27's
  future deferred-work key; this issue does not implement the deferred queue itself.
- `EVAL-ROOT-BINDING-002` is enforced by
  `woff/tests/test_pilot_identity_migration.py`. Schema 3.2 bindings migrate
  under verified backup and transaction protection, preserve every covered
  relationship, pass integrity and foreign-key checks, reopen successfully,
  restore after injected failure, and reject ambiguous multi-root ownership.
  Schema 3.1 recovery reuses a legacy career only through the unambiguous binding
  seeded during migration; runtime Dossier processing never claims an unbound
  retired career by global name and slot.

### Implemented pilot status provenance evals

- `EVAL-PILOT-STATUS-001` is enforced by
  `woff/tests/test_pilot_status_merge.py` and
  `woff/tests/test_normalization.py`. The model and parsers use `None` as the
  sole representation of absent status. Log, Claims, Squads, status-free
  Dossier, partial XML, and `Mission.log` therefore never fabricate `Active`;
  repeated partial-source merges preserve both stored status and the six
  numeric statistics governed by Issue #57.
- `EVAL-PILOT-STATUS-002` is enforced by
  `woff/tests/test_pilot_status_merge.py`. Only a Dossier carrying verified
  `PilotIdentityKind.DOSSIER` evidence may write pilot status. An explicit
  `Active`/`In Service` value remains writable, a real transition is persisted,
  and replay produces at most one matching life event. Slot-dependent sources
  cannot replace status even if a future parser accidentally supplies one.

XML and `Mission.log` remain identityless persistence sources under Issue #70.
The XML parser preserves explicit status presence, but neither source can update
a career until a separate verified identity contract exists. A new verified
Dossier with no status stores SQL `NULL`, and a later missing status preserves
the stored value without emitting a status life event. This contract changes no
schema and uses neither `Active` nor an empty string as an absence sentinel.

### Implemented Dossier transaction evals

- `EVAL-DOSSIER-TXN-001` is enforced by
  `woff/tests/test_dossier_transactions.py`. A Dossier application service loads
  the bound pilot and current roster inside the outer transaction, plans all
  narratives before the first write, and then composes pilot, decoration,
  roster, roster-snapshot, and diary writes under that caller-owned boundary.
  Deterministic failures after each core write and on a later diary write prove
  that no new state or earlier diary entry survives. Repository exceptions keep
  their original type, while an explicit Boolean diary rejection aborts the
  generation without acknowledgement.
- `EVAL-DOSSIER-TXN-002` is enforced by
  `woff/tests/test_dossier_transactions.py` and
  `woff/tests/test_stable_snapshot.py`. Retry after rollback reaches the same
  final state as first-attempt success, a completed Dossier digest performs no
  second merge, and both startup and live routing call the same application
  service. The trusted roster generation is recorded in existing `meta` storage
  inside the same transaction, while historical `squad_members`, personality,
  and memory rows remain untouched.

PR #83 introduced an outer transaction around the then-current handler path and
therefore partially reduced the original Issue #72 failure window. It still
loaded some prior state before that transaction, ignored Boolean derived-write
rejections, and split orchestration across handler and campaign methods. Issue
#72 is limited to those remaining gaps. It changes no SQLite schema and leaves
mission-end behavior from Issue #34 unchanged. Issue #37 supplies the completed
roster-generation, transfer-baseline, and incomplete-input policy.

### Implemented stable career-selection evals

- `EVAL-CAREER-SELECT-001` is enforced by
  `woff/tests/test_career_selection.py`. Query details, RPG state, missions,
  diary entries, wingmen, and journal exports resolve one persistent
  `pilot_id`; table, JSON, CSV, and Markdown evidence keeps two same-name
  careers in different slots isolated. Pilot listings and selected rows expose
  the stable ID, while a unique display name remains a compatibility selector.
- `EVAL-CAREER-SELECT-002` is enforced by
  `woff/tests/test_career_selection.py`. Ambiguous display names produce a
  deterministic slot-and-ID candidate list and return nonzero before query
  output, journal export, editor launch, backup, or database mutation. The
  editor resolves once and passes that explicit ID through export and import,
  preserving the ownership and verified-backup contract delivered by #26.
  Issue #28 completes the unknown-pilot and valid-empty-output matrix across
  formats, while #75 owns the broader exit-code and stream contract for every
  command failure.

### Implemented query pilot-validation eval

- `EVAL-CLI-001` is enforced by `woff/tests/test_woff_query.py`. An unknown
  persistent pilot ID returns status `2` before output in table, JSON, CSV, and
  Markdown, keeps stdout empty, and writes the diagnostic to stderr. A valid
  pilot with no missions, diary entries, or wingmen returns status `0`; JSON,
  CSV, and Markdown remain valid empty documents without a rendered profile,
  while table output retains its human-readable profile and empty-result
  message.
- The shared career resolver delivered by #93 performs the existence lookup
  before format selection. The command contract delivered by #75 supplies the
  stable exit code and stream separation. Issue #28 adds the dedicated
  cross-format regression matrix without changing production code or schema.

### Implemented command-entry-point evals

- `EVAL-CLI-CONTRACT-001` is enforced by
  `woff/tests/test_command_contracts.py`. Installed `woff-query`,
  `woff-watchdog`, and `woff-report` entry points use status `0` only for
  success, status `1` for runtime failures, and status `2` for invalid input,
  configuration, or missing resources. Query diagnostics stay on stderr;
  watchdog validates watch roots before database creation; parse-file and
  report failures retain their status across subprocess boundaries.
- `EVAL-CLI-CONTRACT-002` is enforced by the same module. Populated and empty
  JSON, CSV, and Markdown query results remain valid selected-format documents,
  report generation preserves zero instead of labelling it missing, and report
  publication plus the optional pre-processing SQLite snapshot are atomic.
  Backup failure preserves the previous verified snapshot. Issue #75 changes no
  schema. Issue #28's unknown-pilot matrix is enforced separately by
  `woff/tests/test_woff_query.py`.

### Implemented retained diary-block eval

- `EVAL-DIARY-EMPTY-001` is enforced by
  `woff/tests/test_woff_editor.py`. Empty and whitespace-only narratives in a
  retained block fail validation with the entry ID before `BEGIN IMMEDIATE`, so
  no row changes and no success message is emitted. The exported instructions
  define this policy and keep complete block removal as the only deletion
  signal. Existing coverage proves selected-pilot deletion, foreign-ID
  rejection, multiline and unchanged narratives, verified pre-import backup,
  and rollback behavior. The correction changes no SQLite schema. When an
  import does not complete, the edited text file is kept and its path is
  reported; it is removed after a successful import or when nothing was edited.

## Active cycle 3.4.0

| Work item | Eval IDs |
|---|---|
| #41 | `EVAL-NUM-001`, `EVAL-NUM-002` |
| #38 | `EVAL-NATION-001`, `EVAL-NATION-002`, `EVAL-NORM-MISSION-001`, `EVAL-NORM-VICTORY-001` |
| #136 | `EVAL-NATION-DOMAIN-001`, `EVAL-NATION-PARSER-PARITY-001`, `EVAL-NATION-PROVENANCE-001`, `EVAL-NATION-MIGRATION-001`, `EVAL-NATION-PRESENTATION-001` |
| #74 | `EVAL-PARSE-SEM-001`, `EVAL-PARSE-SEM-002` |
| #35 | `EVAL-DOSSIER-001`, `EVAL-DOSSIER-002` |
| #37 | `EVAL-ROSTER-001`, `EVAL-ROSTER-002` |
| #44 | `EVAL-XML-001` |
| #43 | `EVAL-NARR-001` |
| #28 | `EVAL-CLI-001` |
| #75 | `EVAL-CLI-CONTRACT-001`, `EVAL-CLI-CONTRACT-002` |
| #76 | `EVAL-RPG-DOMAIN-001`, `EVAL-RPG-DOMAIN-002` |
| #96 | `EVAL-WINGMAN-IDENTITY-001`, `EVAL-WINGMAN-MERGE-001` |
| #97 | `EVAL-DIARY-EMPTY-001` |
| #101 | `EVAL-WINGMAN-TRANSFER-001`, `EVAL-WINGMAN-TRANSFER-002`, `EVAL-WINGMAN-TRANSFER-003` |
| #79 | `EVAL-UI-DESIGN-001` |
| #80 | `EVAL-UI-STATES-001` |
| #81 | `EVAL-UI-CONTRACTS-001` |
| #82 | `EVAL-UI-SPIKE-001`, `EVAL-UI-SPIKE-002` |
| #139 | `EVAL-PRODUCT-POLICY-001` |
| #140 | `EVAL-P0-FLOW-001`, `EVAL-P0-BOUNDARY-001`, `EVAL-P0-DEMO-001` |

Cycle 3.4.0 is `active`. Issues #28, #35, #37, #38, #41, #43, #44, #74, #75, #76, #79, #80,
#81, #82, #96, #97, #136, #139, and #140 are complete. Issue #44 completed
through PR #204, with `EVAL-XML-001` enforced by
`woff/tests/test_issue44_xml_boundary.py` and, for the engine log lines before the
mission data (#237), `woff/tests/test_issue237_mission_log_prelude.py`. Issue #101 remains
incomplete; #96 completed through PR #182 and no longer blocks #101.
Transfer work remains backlog, and the aggregate cycle eval remains planned.
`EVAL-CYCLE-340-001` aggregates all twenty members and remains planned until
every member acceptance criterion, applicable eval, and `Q6-CYCLE-3.4.0`
condition passes.

### Implemented Dossier field-validation evals

- `EVAL-DOSSIER-001` is enforced by
  `woff/tests/test_dossier_parser.py` and
  `woff/tests/test_dossier_transactions.py`. Required identity fields replace
  the former line-count gate, invalid or absent identity cannot reach
  persistence, and partial input that is structurally valid under multiple
  filename-derived keys fails closed before a pilot or slot binding is
  created.
- `EVAL-DOSSIER-002` is enforced by
  `woff/tests/test_dossier_parser.py`,
  `woff/tests/test_dossier_transactions.py`, and
  `woff/tests/test_pilot_stat_merge.py`. Sanitized fixtures cover 50, 51, and
  105 records; supported partial, truncated, unsupported-layout, and
  decryption-failed outcomes remain distinct; missing optional statistics
  persist as SQL `NULL` and cannot erase authoritative values.

### Implemented roster lifecycle evals

- `EVAL-ROSTER-001` is enforced by
  `woff/tests/test_dossier_transactions.py`. A squadron change suppresses the
  complete old-roster disappearance and new-roster arrival diff. If the
  transferred Dossier has no trusted roster, the persisted generation enters a
  pending-baseline state; the first non-empty roster in the new squadron becomes
  the baseline without narrative spam. Transfer classification uses the
  squadron attached to the trusted roster snapshot, so an interleaved
  `Pilot1Squads.txt` update cannot conceal the transfer. Legacy snapshots with
  no squadron provenance are rebaselined silently.
- `EVAL-ROSTER-002` is enforced by the same module. Stable and repeated Dossier
  generations create no duplicate diary rows. Empty same-squadron input leaves
  the last trusted comparison state intact. Any non-empty roster with an absent
  trusted name is staged as a candidate and emits its disappearance only after
  a later, matching non-empty Dossier generation confirms it; arrival and status
  events remain immediate when no trusted name is absent. The versioned `meta`
  payload reads the legacy list format and keeps historical wingman personality,
  memory, and foreign-key relationships intact. Candidate persistence shares
  the Dossier transaction. The correction changes no SQLite schema.

### Implemented exact normalization evals

- `EVAL-NATION-001` and `EVAL-NATION-002` are enforced by
  `woff/tests/test_normalization.py`, `woff/tests/test_dossier_parser.py`,
  `woff/tests/test_xml_parser.py`, and
  `woff/tests/test_mission_log_parser.py`. Known nation aliases use exact
  case-insensitive lookup, unknown explicit values remain unchanged, empty
  values remain empty, and short aliases such as `US` never match inside
  unrelated names such as `Austria` or `Russia`.
- `EVAL-NORM-MISSION-001` is enforced by
  `woff/tests/test_normalization.py`, `woff/tests/test_pilot_data_parser.py`,
  `woff/tests/test_xml_parser.py`, and `woff/tests/test_mission_upsert.py`.
  Mission aliases require token boundaries, the complete `Strafing` alias
  remains supported, and unknown mission text survives PilotLog and XML
  parsing. Replays reproduce every historical substring transition only for
  one canonical same-source row, preserving the stable mission ID and diary
  relationship without a schema change.
- `EVAL-NORM-VICTORY-001` is enforced by
  `woff/tests/test_normalization.py`, `woff/tests/test_pilot_data_parser.py`,
  `woff/tests/test_xml_parser.py`, and
  `woff/tests/test_victory_decoration_merge.py`. Exact victory aliases remain
  canonical while unknown text survives parsing. Legacy OOC replay is limited
  to one compatible same-source row with a validated stable source key, so the
  stable victory identity is preserved without rewriting unrelated records.

### Implemented life-event and derived RPG evals

- `EVAL-NARR-001` is enforced by
  `woff/tests/test_issue43_mission_victories.py`. Zero, one, and several claims,
  both import orders, another mission's claim, a rejected claim, re-import, and
  entries edited or deleted by the user are covered.
- `EVAL-RPG-DOMAIN-001` is enforced by
  `woff/tests/test_issue76_life_events.py` through the production file
  processor. The first Dossier import of a career writes one arrival entry
  dated with the career start date. It names the rank only while the Dossier
  reports zero missions, because the current rank does not prove the rank held
  at arrival. Without a valid start date the career is stored and the entry is
  omitted. A rank learned for the first time is not a promotion. Careers
  already stored receive no retroactive arrival entry.
- `EVAL-RPG-DOMAIN-002` is enforced by the same module. Negative
  `enemyContacts` count as zero, and fatigue, morale, and stress stay within
  their documented bounds.

### Social RPG rules

The cases are those of the [RPG evaluation catalogue](../architecture/rpg-evaluation-catalog.md).
They have no issue, so they have no entry in the graph's eval registry, which needs one.

| Plan step | Cases | Enforced by |
|---|---|---|
| 4 | `EVT` 2, 3, 5 to 17, 21, 24 to 30, and the order of ranks | `woff/tests/test_rpg_events.py` |
| 5 | `PSY` 1 to 30, `EVT` 22 and 23, `CON` 9 and 15, and the properties of the four pilot states | `woff/tests/test_rpg_condition.py` |
| 6 | `SOC` 1 to 4, 7 to 12, 30, 31, 35, 37, 40, 42, 62 and 65 | `woff/tests/test_rpg_companions.py` |
| 7 | `SOC` 5, 6, 13 to 29, 32 to 34, 36, 38, 39, 41, 43 to 46 and 63, `CON` 7 and 8, and the properties of Values, Regard and Memory | `woff/tests/test_rpg_social.py` |
| 8 | `SOC` 47 to 61, with an invented encounter payload in 53, and the properties of the Traits | `woff/tests/test_rpg_traits.py` |
| 9 | `EVT` 18 and 20, `SOC` 64, `CON` 4, 11 and 13, and the migration to schema 3.11 | `woff/tests/test_rpg_world.py` |
| 10 | `EVT` 1, 4, 19 and 20, `CON` 1 to 3, 5 to 10, 12, 14 and 15, through the complete import | `woff/tests/test_rpg_import.py` |
| 11 | `S1` to `S17` of the [screen specification](../ui/rpg-story-screens.md#13-acceptance-criteria): causes, states, the two actions and their failures, and the sentences | `woff/tests/test_rpg_story.py` |
| 11 | The same criteria on the screens, in three window sizes | `tests/test_story_desktop.py` |
| 12 | The states in the terminal tools, and the older values for a career without the social RPG | `woff/tests/test_story_summary.py` |
| 15 | What the window receives of an encounter and of the men of the flights, and every line equal to its definition | `woff/tests/test_rpg_story.py` |
| 15 | An encounter from the card to the reply, a failure, closed answers and every encounter in two window sizes | `tests/test_story_desktop.py` |
| 14 | The [cases of the encounters](../architecture/rpg-encounters.md#evaluation-cases), in memory | `woff/tests/test_rpg_encounters.py` |
| 14 | Cases 33 and 34: when the observers of the squadron take part, and with whom | `woff/tests/test_rpg_observers.py` |
| 14 | Case 8 of the encounters, formations, answers and the move to ruleset 2, through the complete import | `woff/tests/test_rpg_import.py` |

The second version adds the [cases of grief](../architecture/rpg-grief.md#evaluation-cases) 1 to 32 and their properties, in
memory, in `woff/tests/test_rpg_grief.py`, and the move of a story to ruleset 3 through the complete import in
`woff/tests/test_rpg_import.py`. What the window shows of a grief, and the lines of the four encounters, are in
`woff/tests/test_rpg_story.py` and `tests/test_story_desktop.py`. The
[cases of squadron morale](../architecture/rpg-squadron-morale.md#evaluation-cases) 1 to 39 and their properties are in
`woff/tests/test_rpg_squadron.py`, and the transfers of PilotSquads through the complete import in
`woff/tests/test_rpg_gate_c.py`. Its card and sentences are in `woff/tests/test_rpg_story.py` and `tests/test_story_desktop.py`. The
[cases of the personal goals](../architecture/rpg-personal-goals.md#evaluation-cases) 1 to 56 and their properties are in
`woff/tests/test_rpg_goals.py`, and a goal through the complete import, with the medals of the Dossier and the migration to
schema 3.23, in `woff/tests/test_rpg_goals_import.py`. Their card and sentences are in `woff/tests/test_rpg_story.py` and
`tests/test_story_desktop.py`.

### Implemented confirmation and duration semantic evals

- `EVAL-PARSE-SEM-001` is enforced by
  `woff/tests/test_normalization.py`, `woff/tests/test_pilot_data_parser.py`,
  `woff/tests/test_xml_parser.py`, and
  `woff/tests/test_victory_decoration_merge.py`. One canonical classifier
  distinguishes explicit positive, explicit negative, missing, and unknown
  confirmation evidence. The verified PilotClaims trailing markers and exact
  structured XML values cannot match through a positive substring. Explicit
  negative evidence persists as `0`; missing and unknown evidence persist as
  SQL `NULL`, with category-only diagnostics for unknown text. Exact source
  replay corrects confirmation values fabricated by the previous parser while
  preserving the stable victory ID and source-record alias.
- `EVAL-PARSE-SEM-002` is enforced by
  `woff/tests/test_pilot_data_parser.py` and `woff/tests/test_xml_parser.py`.
  XML keeps clock-shaped `Time` as mission start time, retains the previously
  supported decimal `Time` duration form, and accepts the fixture-backed
  `Duration` element. A second clock is never reused as duration. `FlightTime`,
  `Hours`, and `Dauer` remain unverified and are ignored with bounded
  diagnostics. The sanitized PilotLog fixed-layout duration field remains
  independent from its date/time components.

Issue #74 changes no schema, XML document-boundary extraction, victory merge
identity, or narrative behavior. Legacy rows without a #73 source-record alias
cannot be rewritten automatically because their occurrence provenance is not
strong enough to identify an exact replay.

### Implemented numeric parsing evals

- `EVAL-NUM-001` is enforced by `woff/tests/test_numeric_parser.py` and
  `woff/tests/test_dossier_parser.py`. Permitted signed values, surrounding
  whitespace, explicit zero, missing input, malformed text, and SQLite integer
  boundaries remain distinct. Signed Dossier reputation values retain their
  value instead of becoming zero.
- `EVAL-NUM-002` is enforced by `woff/tests/test_numeric_parser.py`,
  `woff/tests/test_dossier_parser.py`, `woff/tests/test_xml_parser.py`, and
  `woff/tests/test_pilot_data_parser.py`. Unsigned fields reject negative,
  malformed, non-ASCII, and out-of-range input under explicit field policies.
  PilotLog date and time components remain unsigned, invalid XML counts reject
  only the affected mission, and invalid Dossier values never become an
  authoritative zero. Issue #41 changes no SQLite column type or schema.

## Planned cycle 3.5.0

| Work item | Eval IDs |
|---|---|
| #77 | `EVAL-SCHEMA-CONTRACT-001`, `EVAL-SCHEMA-CONTRACT-002` |
| #48 | `EVAL-DISC-001` |
| #47 | `EVAL-DECODE-001`, `EVAL-DECODE-002` |
| #29 | `EVAL-CATALOG-001` |
| #46 | `EVAL-BLOB-001` |
| #49 | `EVAL-REG-001` |
| #30 | `EVAL-LINT-001` |
| #98 | `EVAL-CATALOG-STABILITY-001`, `EVAL-CATALOG-STABILITY-002` |
| #99 | `EVAL-PILOT-PROVENANCE-001`, `EVAL-PILOT-PROVENANCE-002` |

At integrated `main` `364173db0753f85856bb1021cdbcfdb77516434a`,
Issues #77 (PR #205), #49 (PR #207), and #99 (PR #206) are
completed scoped work items. The cycle 3.5.0 aggregate is still
`planned` and has not been approved.

- `EVAL-SCHEMA-CONTRACT-001/002` are enforced by
  `woff/tests/test_issue77_schema_constraints.py`; this certifies the
  bounded SQLite nullability/default contract, not distribution readiness.
- `EVAL-REG-001` is enforced by
  `woff/tests/test_win_registry_discovery.py` and
  `woff/tests/test_privacy_contracts.py`; OFFManager5 is a synthetic
  forward-compatibility probe, not proof of a live installation.
- `EVAL-CATALOG-001` is enforced by
  `woff/tests/test_issue29_cataloger_connections.py`. Medal and squadron
  batches use a `DatabaseManager` transaction under its lock, roll back
  completely, and can be repeated. No schema changes.
- `EVAL-CATALOG-STABILITY-002` is also enforced by
  `woff/tests/test_squadrons_folder_lookup.py`: the simulator's `Squadrons`
  folder is found, unchanged files are not read again, and a rejected batch or
  a missing row is always tried again.
- `EVAL-BLOB-001` is enforced by
  `woff/tests/test_issue46_squadron_payload_blob.py`. It covers byte equality,
  backup, restore after a failure, reopening, text that is not hexadecimal,
  and repeated cataloging.
- `EVAL-LINT-001` is enforced by `woff/tests/test_lint_policy.py` and by the
  `ruff check .` step of CI. The test fails when a rule of
  `docs/engineering/lint-policy.md` is dropped or turned off, when an exception
  names a missing file, and when the Ruff version is not pinned.

### Pilot provenance regression evidence — Issue #99

`EVAL-PILOT-PROVENANCE-001` and `EVAL-PILOT-PROVENANCE-002` are
enforced by `woff/tests/test_pilot_provenance_merge.py`. This covers Dossier
authority, Log/Claims/Squads replay, advancing and non-regressing timestamps,
existing SQLite rows, and rejected identityless XML sources. The semantic
meaning of these two persisted pilot columns and their query/report
interpretation is defined in
[`pilot-source-provenance.md`](pilot-source-provenance.md).
Issue #99 was closed after integration of PR #206 at
`40a49435409169250db243f5ab962e8d5ded528f`.
The broader cycle 3.5.0 remains planned; issue completion does not certify it.

### Implemented decoder evals

- `EVAL-DECODE-001` is enforced by `woff/tests/test_decode_common.py`. The
  exhaustive valid stream covers every output byte from `0x00` through `0xFF`.
  Dedicated contracts preserve CR/LF handling, empty and repeated delimiters,
  non-hex delimiter behavior, out-of-range rejection, and the shared Dossier,
  squadron decoder, and cataloger call paths.
- `EVAL-DECODE-002` is enforced by the same file. Its synthetic input contains
  `41|` repeated 250,000 times and is allocated before `tracemalloc` starts.
  The assertion compares peak traced bytes with the 750,000-byte encoded input
  and uses no wall-clock threshold. The Q0 baseline on `da133e8` decoded
  250,000 bytes with an 11,327,623-byte peak, or 45.31 bytes per output byte.
  The one-pass decoder measured 522,111 bytes, or 2.09 bytes per output byte,
  a 95.39 percent reduction under the same CPython 3.12 procedure.

Cycle 3.5.0 remains planned. Completing Issue #47 independently does not
activate or approve the aggregate cycle.

## Cross-cutting privacy and security

Issue #65 is a cross-cutting preventive control and is intentionally not added
to the active 3.3.0 functional cycle. Its invariants apply to every future
release once merged.

Local watchdog observation of approved WoFF-generated files is permitted core behavior and is not external telemetry. `External telemetry` means automatic collection followed by transmission outside the user's computer.

| Eval | Work item | Evidence | Enforcement |
|---|---|---|---|
| `EVAL-PRIV-001` | #65 | Persisted configuration and database source define no activation/license credential fields | `woff/tests/test_privacy_contracts.py` |
| `EVAL-LIC-001` | #65 | Registry discovery explicitly permits only `CFS3Path` and queries no activation/license value | `woff/tests/test_privacy_contracts.py` |
| `EVAL-NET-001` | #65 | Core production Python source contains no network-client imports used for external telemetry, tracking, upload, or remote diagnostics; local watchdog monitoring remains permitted | `woff/tests/test_privacy_contracts.py` |
| `EVAL-DISC-PRIV-001` | #65 | Unknown or credential-like text files are metadata-only while known WoFF files retain bounded local preview | `woff/tests/test_privacy_contracts.py` |

These evals implement the human-readable contract in
[`../security/privacy-and-local-data.md`](../security/privacy-and-local-data.md).
A future network feature requires a new tracked decision and explicit governance
changes. It must not silently weaken the activation-credential prohibition.

## Governance eval

`EVAL-GOV-001` requires graph validation to reject missing paths, unmapped
sources, unknown modules, invalid evals, invalid gates, inconsistent satisfied
dependencies, and unknown cycle members. Enforcement lives in
`woff/tests/test_architecture_contracts.py`.

## Eval record requirements

The machine-readable graph is a minimal registry, not the complete execution
record for an eval. Each graph entry defines its ID, owning work items, status,
observable evidence, and, once implemented, its enforcement paths. Planned
evals must not be populated with speculative execution details merely to fill
out a template.

When implementation begins or completion is claimed, the associated issue or
pull request carries the detailed execution record. That record defines the
controlled risk, initial state and input, assertion or metric, test or review
procedure, required gate, and last execution. These extended fields may be
linked to the registry but are not required graph fields.

Fixtures must be synthetic or sanitized. Logs and failure output must not expose
campaign data or personal paths.

## Execution workflow

The additive #187 R0.3 evals are `EVAL-SOURCE-PREVIEW-VALUES-001`,
`EVAL-SOURCE-PREVIEW-INPUTS-001` and `EVAL-SOURCE-PREVIEW-DESKTOP-001`.
They use independently fabricated temporary copies and exercise parser fidelity,
deep immutability, source identity, guarded admission, explicit manifest/hash/path
boundaries, private parser output, selection clearing, stale reply rejection,
keyboard interaction and worker close/reopen. The optional Qt CI lane runs the
fictional desktop tests. A separate subprocess audit forbids original-file,
SQLite, ingestion-package, watchdog, network and write access. P0 retains its
existing fixture-only tests and imports. Public CI never discovers or opens R0
copies. These automated evals do not certify human visual acceptance, game
correspondence, production P1, toolkit ADR acceptance, Product Gates or R1.
See [the bounded preview instructions](../ui/real-source-preview.md).

1. Reproduce the current failure or document preventive evidence.
2. Add the eval or test and confirm the expected failure.
3. Implement the smallest scoped change.
4. Run the focused eval again.
5. Run related tests and applicable gates.
6. Record commands and results in the draft pull request.
7. Update the graph when the eval, dependency, invariant, module, or cycle changes.
