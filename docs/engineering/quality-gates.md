# Quality gates

## Authority

The `main` branch and `.github/workflows/ci.yml` define the final command names
and supported CI environments. This document defines the evidence required to
advance work. A green workflow is necessary but does not replace functional exit
criteria.

## Proportionality and current-state checkpoint

The [2026-12-23 integrated governance checkpoint](governance-checkpoint-2026-12-23.md)
records the observed repository baseline and the distinction between integrated
evidence, Draft PRs, and gate decisions. Revalidate it against current `main`
and GitHub before relying on issue statuses. This checkpoint grants no gate,
autonomy promotion, code implementation or merge authorization.

A check or environment exercise must be decision-relevant and proportionate:
state the approved requirement, exact decision to be changed, minimum
reproducible evidence, stop criterion, and cost/risk. Do not expand a feasibility
spike or ordinary acceptance criterion into unrequested VM, specialized
accessibility certification, physical platform campaign, clean-machine
distribution test or extra review cycles unless the maintainer explicitly
approves that expanded requirement and the evidence materially matters to an
immediate decision. Preserve historical evidence and record the gap as
unverified/deferred instead of fabricating a PASS or silently weakening a
required gate. Full Q4/release and basic applicable keyboard/focus/accessibility
quality remain obligations in their authorized scopes.

CI success, vendor-stated compatibility, synthetic demonstrations and
successful parsing are each limited to what they actually measured. Gate A
requires a revision-bound, demonstrable reliable real-source/recovery path and
explicit maintainer decision under Q5; no individual closed integrity issue or
current Draft PR grants that approval.

## Q0: ready for implementation

Work enters implementation only when:

- the defect is reproduced or preventive risk is evidenced
- the issue has passed the mandatory historical non-duplication check below
- dependencies are verified in the project graph
- affected files and owning module are identified
- acceptance criteria are observable
- at least one eval exists or preventive work has a reproducible justification
- fixtures are synthetic or sanitized
- database, Windows, and privacy risk are classified
- large or structural work has a focused technical plan

### Mandatory historical non-duplication check

Before implementation starts, every issue must provide all three forms of evidence:

1. Historical evidence: search closed issues, pull requests, and relevant commits for earlier work that addressed the same behavior, root cause, or code path.
2. Current-main evidence: inspect the exact affected code on the current `main` branch and identify why the defect or preventive risk still exists after previous changes.
3. Reproduction evidence: run a focused regression test or deterministic reproduction against current `main` that fails for the expected reason. Preventive work without a failing runtime defect must instead provide executable or structural evidence of the risk.

The outcome controls implementation:

- if current `main` already satisfies the intended behavior, stop implementation and classify the issue as a duplicate, obsolete, or already resolved candidate
- if earlier work solved only part of the problem, update the issue scope to the remaining defect and reference the prior issue, pull request, or commit
- if the reproduction does not fail for the expected reason, do not implement until the issue is revalidated
- only a confirmed remaining defect or evidenced preventive risk may pass Q0

The issue or draft pull request must record the historical references, current-main code path, and reproduction result so the Q0 decision is auditable.

For an issue for which the maintainer asks for SDD, Q0 additionally requires
the exact specification revision to satisfy the approval contract in
[`spec-driven-development.md`](spec-driven-development.md#approval-contract).
An `Approved` status without the complete, current, revision-bound maintainer
approval record does not authorize implementation. The project graph may add a
foundation dependency that must be satisfied before the SDD issue is ready.
Historically, Issue #151 was blocked on Issue #157; #157 was completed first,
and #151 was then implemented in merge commit
`a585525caca2767fa373c2cbf185431c9fcea76c`.

## Q1: local behavior

Every change requires:

- a new test or eval failed for the expected reason before implementation
- focused tests pass after implementation
- related tests pass
- the full test suite passes
- `ruff check .` passes
- Pyright passes
- `git diff --check` passes
- the complete diff is reviewed
- no personal data or generated artifact enters the commit
- applicable privacy/security structural tests pass

Baseline commands:

```bash
python scripts/validate_project_graph.py
python -m pytest path/to/focused_test.py -q
python -m pytest -q
ruff check .
pyright
git diff --check
```

Privacy/security changes also run:

```bash
python -m pytest woff/tests/test_privacy_contracts.py -q
```

The Issue #80 fixture gate additionally runs:

```bash
python -I -S scripts/validate_ui_fixtures.py
python -m pytest tests/test_ui_state_fixtures.py -q
```

The fixture suite uses no `woff/tests` persistence setup. It enforces the
six-state envelope, all 15 screen mappings, deterministic inventory/order,
synthetic labeling, fixed safe text, field reasons, stale/unknown freshness,
stable ownership and isolation from application, database, GUI and network
access. Passing this gate satisfies #80 only; #81, #82, the toolkit ADR,
Product Gates and the aggregate cycle remain separate decisions.

## Q2: database and data

For #136, `woff/tests/test_nation_domain.py` enforces the schema-3.4
compatibility decision, legacy/raw preservation, composing-transaction rollback,
integrity, foreign keys and reopen. No schema migration or bulk data mutation
is required. PR #164 integrated the implementation and its five executable
nation evals. The #81 dependency reconciliation is complete, and PR #166
integrated the immutable UI contracts that consume the canonical nation/service
presentation value. See
[the domain contract](../architecture/nation-service.md).

Apply Q2 to writes, transactions, schemas, and migrations:

- backup behavior is tested
- failures are injected at relevant write boundaries
- rollback is proven
- `PRAGMA integrity_check` returns `ok`
- `PRAGMA foreign_key_check` reports no violation
- an old database is converted
- the converted database closes and reopens
- IDs and references remain stable
- recovery is documented

## Q3: files and concurrency

Apply Q3 to watchdog, scheduling, snapshots, and parsers:

- event bursts remain bounded
- duplicate events are coalesced under the documented policy
- canonical Windows paths and aliases share identity
- move events process the correct destination
- partial and replaced files follow explicit behavior
- transient access denial uses bounded retry
- shutdown handles pending work deterministically
- queue, retry, and retention limits are tested
- local watchdog observation of approved WoFF-generated files remains permitted core behavior
- discovery raw previews use an explicit approved WoFF filename/pattern allowlist
- unknown or credential-like text files remain metadata-only in discovery logs

## Q4: Windows and packaging

Q4 has two parts. "Full Q4" in any document means both.

**Q4, for each change** to registry, launcher, schema, build or installation work:

- supported Python checks pass
- Windows smoke passes
- PyInstaller build passes
- the executable starts and exposes help when applicable
- paths with spaces and non-ASCII characters are covered
- WoFF registry access remains read-only and limited to explicitly approved keys and the `CFS3Path` value
- no activation, serial, product-key, or license credential is queried, enumerated, stored, logged, exported, or transmitted

**Q4-RELEASE, before a public release**, in addition to Q4 on the released build:

- a machine without the development environment is tested
- installation, upgrade, and rollback are exercised
- release checksums and notes are prepared

A change to the installer or to the update path meets the Q4-RELEASE items it
affects. Any other change does not wait for Q4-RELEASE, and passing Q4 does not
show that a release is ready.

### Q4-P0-PROTOTYPE: experimental P0 demonstrability

Apply this bounded gate only to #140's approved fixture-backed prototype. It
requires:

- reproducible source launch and smoke on the approved Windows development/test environment;
- a prototype PyInstaller folder build plus bundled smoke and launch;
- physical checks at the required 100%, 125%, 150% and 200% scaling profiles;
- source and bundle close/reopen;
- preservation of the synthetic fixture-only boundary; and
- truthful **prototype, not installer** labeling.

`Q4-P0-PROTOTYPE` does not satisfy, replace or weaken Q4 or Q4-RELEASE. In particular it
does not establish clean-machine production validation, a supported installer,
installation/update/rollback behavior, release checksums/signing/provenance or
production distribution. Passing it approves no Product Gate and accepts no
production packaging architecture.

## Q5: product decision gates

| Gate | Approval question | Required condition |
|---|---|---|
| A. Reliable data | Does the companion avoid losing, mixing, or inventing data? | Critical integrity backlog, stable real cycles, and tested recovery |
| B. Viable launcher | Does WoFF start and remain observable without fragile automation? | Ten repeatable Windows cycles |
| C. Social RPG | Is the small social core coherent and testable? | Deterministic model, persistent relationships, and safe simulation |
| D. Public release | Does a non-technical user install, use, update, recover, and retain control of local data? | Installer, diagnostics, documentation, upgrade, rollback, `PRIV-001`, `LIC-001`, `NET-001`, and their evals validated |

For **every Gate A-D approval**, the conditions above remain necessary and the
maintainer must also require the applicable **Full Application Review** and
**product-demonstrability record** defined in
[Product demonstrability and full-application reviews](product-milestones.md).
The review records the **exact audited `main` commit SHA**; the gate decision
must evaluate that revision or document the intervening changes' scope-impact
determination as required by that policy. Otherwise rerun the affected review
scope before approval. Missing, stale, or unassessed evidence blocks approval;
green CI and engineering cycle completion cannot substitute for these records.
`priority:P0` / `priority:P1` findings remain blocking under existing governance.
This adds no exception to privacy, data safety, Codex Review or human approval.

### Current Gate A status after R1

The [first R1 Integrity Baseline](r1-integrity-baseline.md) audited integrated
`main` `f8da6c3d4da3264c025303d851f8bd2fcf1d8f4b` and returned
**FAIL — confirmed blocking defects exist**. Its findings were corrected and the review repeated.
**The maintainer approved Product Gate A on 2026-12-31**, for the revision and with the accepted risks of the
[decision record](product-gate-a-decision.md).
Gate A consideration required correction or existing-governance disposition of
the blocking R1 findings, the applicable cycle evidence, revision-valid Full Application Review
evidence for the corrected integrated revision, a reproducible
reliable-companion/recovery demonstration, and explicit maintainer approval.
CI success alone cannot satisfy or approve this gate.

The revision-bound [2026-09-10 Security Baseline](security-baseline-2026-09-10.md)
correctly identified #151 as a blocker at its historical audited revision.
#151 is now implemented in merge commit
`a585525caca2767fa373c2cbf185431c9fcea76c`; focused local regressions and the
native Windows CI step verify the output/input-isolation contract. PR #174
reconciled the versioned governance state, and GitHub Issue #151 is closed as
Completed. It is not a current implementation or Gate A blocker. The R1 findings
#142 to #147 are also corrected and closed. Cycle 3.3.0, with #87, is
[complete](cycle-3.3.0-review.md). The [repeated R1](r1-integrity-baseline-repeat.md) failed at `0ca056b`, and its corrections passed on integrated
`main`, as did the recovery demonstration on the maintainer's computer. Issue #96 was completed through PR #182 and is no longer an open
blocker. The #152
repository-protection guardrail is complete: active GitHub ruleset `24065034` and its
[revision-bound evidence](main-protection-2026-09-27.md) enforce and record the
required control. This completion is repository governance, not an application
or data-integrity change, and does not approve a Product Gate. #153 and #154
are implemented: the [dependency policy](dependency-policy.md) and `SEC-GATE`
apply to later decisions. #155 is pre-release
work rather than a current development priority.

### Q5-UI-ARCHITECTURE: R2 toolkit-retention decision

The graph tracks `review-r2` after #81, #82 and P0/#140. The first R2 review
returned HOLD and remains historical evidence. Bounded adoption-readiness evidence
is now integrated through PR #178, and the [repeated R2](r2-ui-architecture-review-repeat.md)
records GO / Recommend Retain at `f394ece9d139b9af1a0ae14faea5d7982816a33a`.
The separate maintainer decision explicitly accepted PySide6 + Qt Widgets 6.11.2
on 2026-10-05, following integration of the repeated R2 governance record. The
historical technical-review recommendation is not itself ADR acceptance.

For this narrower architecture decision, physical Windows 10 is the
maintainer-validated reference platform. Windows 11 remains target/upstream
compatibility context but is not physically validated by WoFF Mate; absence of a
Windows 11 environment does not block toolkit retention. Representative
packaging/startup in the available environment is required, while clean-machine
end-user execution remains full-Q4/release/Product-Gate-D evidence rather than a
toolkit-selection prerequisite. Applicable keyboard/focus/accessibility/UIA,
Python 3.10–3.14 compatibility, optional-dependency/entry-point, bundle inventory
and Qt licensing/plugin evidence remain required.

Product Gate A and Product Gate B remain fully authoritative. Gate A was approved on 2026-12-31, and Gate B is
unapproved. They are not evidence of whether PySide6 itself is a suitable retained toolkit.
Accepting the toolkit on 2026-10-05 did **not** authorize P1, live WoFF/SQLite data,
watchdog/query-service integration or launcher behavior. P1/live integration
requires the retained architecture decision **and explicit approval of every
applicable Product Gate A/B decision under Q5**. Satisfying technical gate
conditions without the required revision-valid Full Application Review,
product-demonstrability record and explicit maintainer approval is insufficient.
The former blockers #96 and #142 are completed, through PR #182 and PRs #215 and #223. Their
completion alone approves no gate.

The [first R2 review](r2-ui-architecture-review.md) audited integrated `main`
`bfa7647ac94cafba658a077e52a55a3c2240a4dd` after #140/P0 completion and
returned **HOLD / Conditional No-Go for production retention**. It confirmed
the fixture-only boundary and found no new priority:P0 or priority:P1 UI defect.
That historical record truthfully lists Windows 11 and clean-machine evidence as
gaps under the governance in force at the time; this later re-scope does not
rewrite the audit. The requirement that a new revision-bound R2 Full Application
Review **MUST** be performed after bounded adoption-readiness integration is now
satisfied by the repeated review of integrated `f394ece9`.
`review-r2` is done and `EVAL-R2-REVIEW-001` is Implemented for that technical review,
not for formal ADR acceptance. A scope-impact determination may cover only
unrelated, non-material changes between that repeated R2 revision and the final
decision revision; it cannot replace the mandatory repeat review or review of
material subsequent changes. No Product Gate is approved by either R2 result or
this reconciliation. The subsequent separate maintainer ADR acceptance was recorded on 2026-10-05.

### SEC-GATE: security and data-safety evidence

Apply SEC-GATE to every Gate A-D decision. It adds security evidence to Q5, and
waives nothing in Q0-Q6. The decision record must state, for the exact `main`
commit SHA under decision:

1. That the [threat model](../security/threat-model.md) was reviewed for that
   revision, with any change that its review rules require.
2. That these checks passed: the privacy tests, `test_security_governance.py` and
   `test_dependency_policy.py` in `woff/tests/`, and the latest `Dependency audit`
   run, whose findings follow the [dependency policy](dependency-policy.md).
3. Every open `priority:P0` or `priority:P1` finding, whether adversarial security
   or data safety, with its owner and disposition. An open one blocks approval.
   The maintainer may reclassify a finding only with evidence recorded in its issue.
4. Every known evidence gap that matters to the decision. A gap is not a defect,
   but the maintainer must accept it explicitly or have it closed.
5. For Gate D only: the release evidence below, including the checksums, SBOM,
   provenance and signing decision owned by #155.

A security fix adds a regression test in the module that owns the behavior. If no
test can cover it, the issue records why. Passing SEC-GATE approves no Product Gate.

### Privacy and security release evidence

A public release is blocked unless all of the following are true:

- `PRIV-001`, `LIC-001`, and `NET-001` remain present in the project graph
- `EVAL-PRIV-001`, `EVAL-LIC-001`, `EVAL-NET-001`, and `EVAL-DISC-PRIV-001` pass
- core WoFF Mate functionality operates without Internet access
- local watchdog monitoring of approved WoFF-generated files remains available without being classified as external telemetry
- production source contains no unapproved network-client imports
- persisted configuration and database surfaces contain no activation/license credential fields
- registry discovery queries only explicitly approved installation-location data
- discovery logging does not copy unknown or credential-like file content
- no external telemetry, analytics, tracking, automatic upload, or automatic crash-report transmission has been introduced without a separately approved governance change
- `docs/security/privacy-and-local-data.md` matches delivered behavior
- #155 has bound official artifacts to an exact approved source revision and
  build inputs, published checksums and SBOM/provenance evidence, recorded the
  distribution-specific code-signing decision, and prevented arbitrary
  pull-request artifacts from becoming official releases

Green CI without this evidence does not approve a public release.

## Q6-CYCLE-3.3.0: integrity and ingestion

Issue #50 closes only when all conditions below pass:

- #34, #57, #45, #36, #42, #40, #39, #70, #87, #71, #72, #93, #94, #95, #73, #27, and #122 are complete
- every dependency in `cycle-3.3.0` is satisfied
- all member acceptance criteria are demonstrated
- every applicable eval in `EVAL-CYCLE-330-001` passes
- atomic writes and rollback are proven
- partial pilot sources preserve authoritative Dossier statistics, while authoritative integer zero remains writable
- invalid configuration fails before partial startup
- event admission, retries, and pending work remain bounded
- parsers consume stable snapshots
- mission dates, ordering, identity, and enrichment converge deterministically
- same-name careers are selected by stable ID and ambiguous names cannot reach mutation
- equal pilot slots in distinct watched roots retain independent campaign bindings
- transient SQLite contention retains admitted generations for bounded exactly-once retry
- dependent pilot files are reprocessed without duplication or silent loss
- confirmed Dossier absence vacates only the exact namespaced slot without deleting history or renumbering surviving slots
- transient replacement, unavailable roots, and incomplete scans cannot create false vacancy
- complete startup reconciliation repairs stale bindings, and later slot reuse creates a new career identity idempotently across roots
- focused tests, related tests, full suite, and Pyright pass
- applicable Windows checks pass
- project graph, eval catalog, quality gates, and public documentation are current
- the maintainer approves completion

CI success alone does not close #50 or release 3.3.0.

Issue #122's six vacancy evals are implemented in
`woff/tests/test_pilot_vacancy.py`, including rollback and reopen without a
schema change, retained-generation isolation, bounded proof retention, sparse
startup, and independent roots. The focused suite runs on Windows as well as
within the Linux full-suite matrix. Q0 records the earlier identity, namespace,
snapshot, and dependency fixes plus the pre-fix live-deletion/startup failures
in the [eval catalog](evals.md#implemented-pilot-slot-vacancy-evals-122).
The [cycle review](cycle-3.3.0-review.md) records the evidence of each condition. The
maintainer's approval completes the gate. It approves no Product Gate.

## Q6-CYCLE-3.4.0: parser, roster, presentation, and RPG integrity

Cycle 3.4.0 is active. Issues #28, #35, #37, #38, #41, #75, #79, #80, #97, and
#139 are complete. Issues #74, #81, #82, #136 and #140 are also complete.
#79's repository design contract and published UI V2 Site pass the recorded
rendered WCAG AA contrast thresholds within bounded Audit 4 coverage,
stable-career isolation, persistent sparse-slot presentation, destination
focus, complete Tab sequences, per-control targets/read-only inventories,
semantic states, status labels and actual logical-canvas reflow. The executable
driver and immutable source/capture are pinned; CI replay is not a live-Site
or native Windows DPI certification. Issue #101 is no longer blocked by #96 (completed through PR #182); it remains
unimplemented backlog work after #37 satisfied the other dependency. The aggregate gate remains
pending until every member and `EVAL-CYCLE-340-001` pass.

Cycle 3.4.0 is approved only when all conditions below pass:

- all twenty members (#41, #38, #136, #74, #35, #37, #44, #43, #28, #75, #76, #96, #97, #101, #79, #80, #81, #82, #139, and #140) are complete
- every dependency in `cycle-3.4.0` is satisfied
- all member acceptance criteria are demonstrated
- every applicable member eval and `EVAL-CYCLE-340-001` pass
- numeric, nation, mission, victory, and Dossier parsing never fabricate known values from unknown or invalid input
- roster lifecycle distinguishes transfers, arrivals, genuine disappearances, incomplete input, and replay without duplicate events
- same-name wingmen retain distinct persistent identity, personality, memory, and history
- wingman transfer notifications identify the correct member and source squadron, expose a destination only when reliable evidence exists, and keep an unknown destination explicit otherwise
- diary, CLI, narrative, and RPG presentation contracts preserve machine-readable and domain invariants
- #82 supplies measured feasibility evidence and #140 demonstrates P0 using synthetic fixtures and #81 contracts, with no live SQLite/WoFF binding or production toolkit acceptance
- any database or schema change satisfies Q2, including backup, rollback, integrity, foreign-key, and reopen evidence
- focused tests, related tests, full suite, Pyright, project-graph validation, and applicable Windows checks pass
- project graph, eval catalog, quality gates, and public documentation are current
- the maintainer approves completion

CI success alone does not approve cycle 3.4.0.

#82 belongs to 3.4.0 on the P0 path. #139 completed the policy through PR #141,
and #81, #82 and #140/P0 are integrated and complete. The first R2 review of
that integrated state returned HOLD and remains unchanged. Bounded readiness is
now integrated through PR #178; the repeated R2 at `f394ece9` recommends retention.
`review-r2` is done and its eval Implemented as a technical review, while the
explicit ADR decision was accepted on 2026-10-05 while Product Gates B and D remain
unapproved. The review is a
product-review checkpoint, not another release-cycle issue. Issue #101
remains incomplete; #43, #44, #76 and #96 are completed.
Therefore cycle 3.4.0 and `EVAL-CYCLE-340-001` remain active/planned. The historical
[#136 closure discrepancy](evals.md#136-closure-discrepancy) is resolved by the
implementation merged through PR #164. No aggregate tracker is declared for 3.4.0;
`EVAL-CYCLE-340-001` and its graph members define the aggregate scope.

## Minimum gate matrix

| Change | Minimum gates |
|---|---|
| Documentation without technical effect | Q0 and diff review |
| CLI correction | Q0, Q1 |
| Parser | Q0, Q1, Q3 |
| Database or repository | Q0, Q1, Q2 |
| Watchdog or concurrency | Q0, Q1, Q3, Windows smoke |
| Registry or launcher | Q0, Q1, Q4 |
| Privacy/security boundary | Q0, Q1, applicable Q3/Q4, and Q5 public-release evidence |
| Schema | Q0, Q1, Q2, Q4 |
| Release | Q1, applicable Q2, Q3, Q4, Q4-RELEASE, privacy/security release evidence, and the product gate |

## Review before merge

1. Wait for the Codex Review of the final commit to finish. Its findings are
   answered or corrected before the merge, not after it.
2. If Codex reports a usage limit or does not run, the review by
   [`woff-reviewer`](agent-team.md) replaces it for that pull request. It runs in a
   new context, on the final commit, and its conclusion goes in the pull request
   description, together with the sentence "Codex Review unavailable".
3. An open P1 blocks the merge. A P2 or P3 that is not corrected is listed in the
   description with the reason, and the maintainer accepts it by merging or in
   writing. Claude does not accept it when it merges a
   [reviewed issue fix](autonomy.md#reviewed-issue-fixes).
4. A correction made after the last review is itself reviewed, or the description
   says that it was not.

This replaces Codex Review only while it is unavailable. It does not replace the
Independent Reviewer of an SDD issue, a Full Application Review, or the
maintainer's merge decision, except for
[reviewed issue fixes](autonomy.md#reviewed-issue-fixes).

## Pull request evidence

Every draft pull request lists:

- issue and module
- Q0 non-duplication evidence: related historical issues, pull requests, or commits, current-main code path, and reproduction result
- eval IDs
- applicable gates
- exact commands and results
- data and privacy impact
- rollback or recovery path when relevant
- graph changes or a statement explaining why none were required
- known evidence unavailable in the local environment