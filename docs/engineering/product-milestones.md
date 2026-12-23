# Product demonstrability and full-application reviews

## Purpose

WoFF Mate tracks two independent forms of progress:

1. **engineering progress** — issues, evals, quality gates, cycle completion, CI, architecture and data-safety evidence;
2. **product demonstrability** — what a user or maintainer can actually open, navigate, observe and evaluate as an integrated product artifact.

A technically healthier codebase is valuable even when it adds no visible capability, but long engineering sequences must not silently replace product validation. At every product checkpoint, the project records what became demonstrable, which artifact proves it, what data source it uses, its known limitations, and the next blocker to a stronger vertical slice.

This document supplements rather than replaces `quality-gates.md`, the project graph, issue acceptance criteria, Codex Review policy, or maintainer approval.

## Current integrated checkpoint — 2026-10-18

The [revision-bound governance reconciliation](governance-checkpoint-2026-10-18.md)
records integrated `main` at
`d230d1e139a49e1746e9e24fb70b0adc9905d8ab`, the accepted toolkit
ADR and the independently observed open and closed issue/PR states. **R1's
original FAIL, the first R2 HOLD and the repeated R2 GO remain immutable
historical results for their specific audited SHAs.** Issue #96 and the
Windows/SQLite work #184/#193 were completed; #142 (Draft PR #203), #146,
#195 and #87 still need their own resolution or disposition, and #98 remains
a distinct unmerged P3 Draft PR #208. This is a status snapshot, not a new R1
Full Application Review.

**Product Gates A, B, C and D remain unapproved.** PySide6 + Qt Widgets 6.11.2
was separately accepted on 2026-10-05, but P1/live WoFF binding, launcher,
social RPG and release are not thereby authorized. A maintainer's test flight,
sanitized real-source decoding and any experimental read-only preview are
valuable *scoped observations*, not an automatic reliable-data/recovery PASS.
A Gate A decision still needs current integrated-revision evidence, the
applicable repeated R1 review, a bounded real-WoFF data/recovery demonstration,
and explicit maintainer approval. Perform only proportional validation
material to the next decision; record other gaps without altering older audit
verdicts or Q4 release obligations.

## Milestone model

The identifiers below are product/review checkpoints. They do not replace semantic versions, GitHub milestones, or Product Gates A-D.

| Checkpoint | Meaning | Minimum evidence |
|---|---|---|
| **R0 — Foundation Baseline** | Historical foundation checkpoint | Existing integrated engineering baseline; no new audit is required merely to adopt this policy |
| **R1 — Integrity Baseline** | Integrated review before Product Gate A approval | Full Application Review of the reliable-companion boundary and explicit residual-risk decision |
| **P0 — Functional Desktop Prototype** | First launchable/navigable desktop WoFF Mate prototype | Fixture-backed shell, synthetic careers, primary navigation, shared states, keyboard/scaling evidence, no live SQLite/WoFF binding, bounded `Q4-P0-PROTOTYPE` evidence |
| **R2 — UI Architecture Decision** | Cross-system review after P0 and presentation contracts/toolkit evidence | #81/#82/#140 evidence, bounded UI adoption-readiness results, boundary review and explicit ADR decision before retained production UI architecture; P1/live integration remains separately governed by applicable Product Gate A/B decisions |
| **P1 — Read-only Vertical Slice** | First narrow end-to-end real local read flow | Retained UI architecture plus explicit approval of every applicable Product Gate A/B decision, stable career selection and approved core screens driven through application query services, with no widget-side SQL/parsing/inference |
| **P2 — Installable Alpha** | First installable Windows alpha usable by a non-developer for approved scope | Clean-machine install/start, diagnostics, bounded alpha flow, packaging evidence and known limitations |
| **P3 — Companion Beta** | Normal companion flow suitable for broader controlled testing | Stable ordinary usage path, recovery evidence, regression coverage and user-facing limitations |
| **P4 — Social/RPG Alpha** | First coherent persistent social/RPG loop | Deterministic domain model, persistence, identity, safe simulation and demonstrable loop |
| **RC1 — Public Release Candidate** | Candidate for Product Gate D/public distribution | Full release-readiness evidence, installation/update/recovery, privacy/local-only contract and final Full Application Review |

## Full Application Review

A Full Application Review is an integrated audit of current `main`. It is not a larger Codex Review of one pull request and it is not satisfied by green CI alone.

A Full Application Review is mandatory before approving each major Product Gate transition and may also be triggered exceptionally.

The first formal [R1 Integrity Baseline record](r1-integrity-baseline.md) audited
integrated `main` at `f8da6c3d4da3264c025303d851f8bd2fcf1d8f4b` and
returned **FAIL — confirmed blocking defects exist**. Product Gate A is not
approved. That record owns the revision-bound finding classification and links
each finding to its focused issue or governance disposition.

The first formal [R2 UI Architecture review record](r2-ui-architecture-review.md)
audited integrated `main` at `bfa7647ac94cafba658a077e52a55a3c2240a4dd`
after #140/P0 integration and returned **HOLD / Conditional No-Go for production
retention**. It found no new priority:P0 or priority:P1 UI defect and confirmed
the fixture-only boundary, but adoption-readiness evidence was incomplete under
the governance in force at that revision. The ADR therefore remains Proposed,
P1 remains unauthorized, and no Product Gate is approved.

Issue #175 later re-scopes the future toolkit-retention evidence to the
maintainer's available validation environment. That governance change does not
rewrite the historical R2 HOLD or claim that Windows 11 or clean-machine runs
occurred. The requirement that a new revision-bound R2 Full Application Review
**MUST** be performed after relevant readiness changes are integrated is now
satisfied by the [repeated R2](r2-ui-architecture-review-repeat.md) at integrated
`main` `f394ece9d139b9af1a0ae14faea5d7982816a33a`. It records **GO / Recommend
Retain — PySide6 + Qt Widgets 6.11.2**. `review-r2` is done and its eval is
Implemented for the completed technical review; this does not accept the ADR.
After this governance record is reviewed and integrated, the separate explicit
maintainer toolkit-retention ADR decision may occur. A scope-impact
determination may cover only unrelated, non-material intervening changes between
the repeated R2 review revision and the final decision revision; it cannot
replace the mandatory repeat R2.

### Revision-bound review record

Every review records the **exact audited `main` commit SHA**, applicable scope,
commands/results and evidence links, findings by defect class, residual risks,
and the explicit maintainer disposition. A branch-only audit cannot substitute
for review of the integrated revision.

The Product Gate decision records its **gate-decision commit SHA**. It may rely
on the review only when it evaluates the same integrated revision, or when all
intervening changes have a documented **scope-impact determination** showing
that they do not affect the audited scope or evidence. Record both SHAs, the
compared changes, rationale, and maintainer approval of that determination.
Unrelated documentation-only changes may use this determination; it is not an
automatic exemption for all documentation or governance edits. Otherwise,
rerun the affected review scope against the new integrated revision and update
the evidence before approval. Unassessed or materially changed scope cannot
inherit a stale audit's approval.

### Standard audit scope

Review the applicable integrated state across:

- architecture and module dependencies;
- career, slot, campaign and wingman identity;
- transactions, rollback and atomicity;
- ingestion, retry, coalescing, startup and shutdown;
- data preservation, authority and provenance;
- schema migration and backward compatibility;
- parser known/missing/unsupported/invalid semantics;
- SQLite and concurrency behavior;
- privacy, local-only operation and credential exclusions;
- CLI, editor and presentation contracts;
- Windows packaging and supported Python compatibility;
- tests/evals for blind spots, implementation-coupling and missing cross-system cases;
- project graph, gates, issues, documentation and code consistency;
- known residual risks and explicit maintainer decisions.

The review must distinguish verified defects, structural risks, evidence gaps and intentionally deferred work. Missing evidence is not replaced by model inference.

### Extraordinary triggers

Run a Full Application Review or a scoped equivalent before continuing related structural work when any of these occur:

- confirmed post-merge `priority:P0` or `priority:P1` defect;
- the same defect class appears across multiple pull requests or subsystems;
- major identity/schema/concurrency redesign;
- material drift between graph, gates, issues, documentation and code;
- repeated review cycles indicate that issue-local review is discovering a systemic problem;
- a release or product transition exposes integration assumptions not covered by existing evals.

## Product-demonstrability record

At P0, P1, P2, P3, P4 and RC1 record at minimum:

- **user-capability statement:** what can now be done that could not be demonstrated at the previous checkpoint;
- **artifact:** exact executable/build/site/evidence revision used for evaluation;
- **data class:** synthetic, fixture-backed, sanitized representative, or live local read-only data;
- **supported flow:** what was actually exercised;
- **unavailable flow:** behavior intentionally not implemented or not authorized;
- **accessibility/interaction evidence:** keyboard, focus, scaling and other applicable evidence;
- **safety boundary:** writes/network/privacy/schema implications;
- **next blocker:** the narrowest missing capability preventing the next product checkpoint.

A long engineering sequence can legitimately have no new user-visible capability. When that happens, the next checkpoint must say so explicitly and record why the engineering work was required before a demonstrable increment.

## Near-term WoFF Mate sequence

The current priority is to convert the strong foundation into demonstrable product increments without weakening reliability.

1. Correct or explicitly disposition the blocking findings from the failed first **R1** review.
2. Restore deterministic native Windows/local validation through #145.
3. Resolve the remaining cycle 3.3.0 evidence/gate decision, including #87 and maintainer approval.
4. Treat #151's real-root output/input isolation as implemented by merge commit `a585525caca2767fa373c2cbf185431c9fcea76c`, already present in the R2-audited `main`; PR #174 reconciled its graph/eval state and GitHub Issue #151 is now closed as Completed. The earlier **open GitHub issue awaits maintainer reconciliation** condition is resolved and retained here only as historical wording. #152's repository controls are also enforced and recorded. Before Gate A consideration, repeat the affected R1 scope against the corrected integrated revision, resolve remaining current blockers including #142 (with #96 completed through PR #182), and produce the reliable-companion/recovery demonstration.
5. Use the completed and integrated **#81** immutable read-only presentation/query contracts, built on the #136 domain contract integrated through PR #164, as authoritative input to the remaining UI evidence sequence.
6. Use the completed and integrated **#82** Conditional Go feasibility evidence and the [explicit post-spike P0 authorization](../architecture/adr-ui-toolkit.md#post-spike-p0-authorization-2026-09-28): PySide6 + Qt Widgets 6.11.2 for the experimental fixture-backed prototype; the ADR was still Proposed at this historical P0 checkpoint.
7. Preserve the integrated and completed **#140 — P0 Functional Desktop Prototype** at `bfa7647ac94cafba658a077e52a55a3c2240a4dd` as experimental, fixture-backed product-demonstrability evidence.
8. Preserve the first **R2 — UI Architecture Decision** review against that exact integrated revision with its historical **HOLD / Conditional No-Go for production retention** disposition.
9. Preserve the completed bounded UI adoption-readiness phase (#177), integrated through PR #178 at `f394ece9`, under the current toolkit ADR: physical Windows 10 reference validation, supported Python 3.10–3.14 compatibility evidence, applicable keyboard/focus/UIA quality, optional-dependency and entry-point policy, representative packaging/startup, bundle inventory/SBOM-equivalent evidence, Qt licensing/plugin disposition, and single-binding enforcement. Physical Windows 11 and clean-machine end-user execution are not prerequisites to toolkit retention; clean-machine remains later full-Q4/release/Gate-D evidence.
10. Preserve the integrated [repeated R2 GO / Recommend Retain record](r2-ui-architecture-review-repeat.md), bound to integrated `main` `f394ece9d139b9af1a0ae14faea5d7982816a33a`, and the separate explicit maintainer toolkit-retention ADR decision accepting
PySide6 + Qt Widgets 6.11.2 on 2026-10-05. Scope-impact may cover only unrelated, non-material changes after that repeat review and before the final decision; it cannot replace the repeat R2 or review of material subsequent changes.
11. Only after the toolkit is retained **and every applicable Product Gate A/B decision is explicitly approved under Q5** may movement toward **P1 — Read-only Vertical Slice** be authorized. Satisfying technical gate conditions without the revision-valid review, product-demonstrability record and explicit maintainer approval required for the gate decision is insufficient. Fixture-only data may then be replaced only through approved application query services.

The [2026-09-10 Security Baseline](security-baseline-2026-09-10.md) adds those
focused Gate A guardrails without creating a separate milestone or changing the
existing P1 correction order. #153 supply-chain hardening and #154 permanent
security-governance work are implemented. They approve no Product Gate, and
[`SEC-GATE`](quality-gates.md#sec-gate-security-and-data-safety-evidence) applies
to every later Gate A-D decision. #155 remains pre-release work required
before the first public binary distribution, not a current development priority.

#82 produces feasibility evidence; P0 proves the fixture-backed product
experience; R2 decides toolkit retention. In particular, neither #82 nor P0
accepts a production toolkit. An explicitly approved experimental P0 path is
not production ADR acceptance. Product Gate A/B remain authoritative for their
own reliable-data/launcher contracts and for P1/live integration, but they are
not prerequisites to selecting the retained UI toolkit. Accepting the toolkit
does not approve either gate or authorize live WoFF/SQLite behavior. #140's
packaging acceptance is the bounded `Q4-P0-PROTOTYPE` gate only: it proves
prototype demonstrability on the approved Windows development/test environment
and does not satisfy the full Q4 clean-machine, installer, upgrade/rollback,
release-provenance or production-distribution contract.

The [eval catalog's historical #136 closure discrepancy](evals.md#136-closure-discrepancy)
records why PR #137 did not implement the domain contract. R1 confirmed the gap,
and PR #164 later supplied and merged the actual implementation. #136 is now
done with executable evals, and #81 consumes its canonical separate nation and
service presentation value. The historical PR #137 closure remains evidence of
what did not constitute implementation; it no longer blocks #81.

The sequence does not require every 3.4.0/3.5.0 item to finish before P0 or before the toolkit-retention decision. Work unrelated to the UI architecture safety and evidence boundary must not indefinitely postpone that decision. Such work may still remain mandatory before P1/live integration or its own Product Gate transition.

## P0 boundary

P0 exists to prove product flow, not live integration.

It may:

- render approved UI V2 screens;
- use deterministic synthetic fixtures;
- switch synthetic careers by stable identity;
- demonstrate ready/loading/empty/missing/stale-unavailable/error states;
- exercise keyboard, focus, resizing and scaling;
- be packaged for maintainer evaluation when #82 supports that path.

It must not:

- open/query SQLite;
- read WoFF campaign files;
- call parsers, catalogers or watchdog;
- mutate configuration/campaign data;
- launch or control WoFF;
- fabricate domain facts in widgets;
- introduce AI into runtime;
- use personal campaign data.

## Model routing for reviews

Model selection is a development-tooling decision only.

- Routine governance synchronization remains a narrow/moderate task suitable for the project's standard engineering model.
- A Full Application Review is cross-cutting XL work and should use the strongest approved cross-system auditor under the current model-routing policy.
- Repository contracts, tests, observed behavior and maintainer decisions always outrank model inference.
- No AI model is part of WoFF Mate runtime, campaign processing or player-facing simulation.

## Relationship to Product Gates

The existing Product Gates remain authoritative:

- **Gate A — Reliable data**
- **Gate B — Viable launcher**
- **Gate C — Social RPG**
- **Gate D — Public release**

Their current technical conditions remain necessary for the capabilities each
gate governs. This policy adds three requirements to a gate decision:

1. the applicable **Full Application Review** must be completed, valid for the gate-decision revision under the revision rule above, and its `priority:P0` / `priority:P1` findings corrected or handled under existing governance;
2. the strongest applicable **product-demonstrability record** must exist so the decision is based on an integrated artifact, not only issue completion and green automation.
3. the **SEC-GATE** record must exist for the same revision, as defined in [Quality gates](quality-gates.md#sec-gate-security-and-data-safety-evidence).

R2 is a separate toolkit-architecture decision. Product Gate A/B approval is
not required merely to select the retained UI toolkit, and toolkit acceptance
never auto-approves those gates. Before P1/live integration, however, the
retained toolkit decision and every applicable Product Gate A/B decision must
both be complete and explicitly approved under Q5. Merely satisfying a gate's
technical conditions is insufficient without its revision-valid review,
product-demonstrability record and explicit maintainer approval. This separation
changes no Gate A-D technical condition.

A product checkpoint never auto-approves a Product Gate, and completion of an engineering cycle never auto-approves a product checkpoint.

| Gate decision | Applicable review and demonstration |
|---|---|
| A — Reliable data | R1 and a reproducible reliable-companion/recovery demonstration; a desktop P0 artifact is not required for A |
| B — Viable launcher | Full Application Review of the integrated launcher/companion boundary and the ten repeatable Windows cycles; record the strongest demonstrated product checkpoint |
| C — Social RPG | Full Application Review of the integrated social/persistence boundary and P4's coherent persistent loop |
| D — Public release | RC1 Full Application Review and the release candidate's install/use/update/recovery demonstration |

All four decisions require a product-demonstrability record using the fields
above, even when the artifact precedes the first desktop checkpoint. Record
unavailable capabilities and justify any inapplicable review area; omitting a
review or demonstration is not an implicit waiver. R2 is an additional UI
architecture decision, not a replacement name or approval for Gates A-D.

## Governance rules

- Engineering and product progress are reported separately.
- Full Application Review findings are tracked by defect class, not only individual examples.
- `priority:P0` / `priority:P1` findings block the applicable transition until corrected or explicitly handled under existing governance; this policy grants no new risk-acceptance exception.
- Evidence gaps remain evidence gaps; they cannot be closed by assumption.
- Toolkit retention does not authorize P1/live integration or approve Product Gate A/B.
- P1/live integration requires explicit approval of every applicable Product Gate A/B decision, not only satisfaction of its technical conditions.
- No checkpoint bypasses Q0-Q6, data protection, privacy, migration policy, Codex Review gates or human approval.
- Changes to these milestone definitions require an explicit governance change.