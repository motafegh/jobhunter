# JobHunter Integrated Career Intelligence — execution plan

Adopted by owner 2026-12-18. Starting published main: `fc97e20d65b99abda43a0e3dc116e053d7294d79`.
This is the single product-side execution tracker for M0–M6, complementary to the
[roadmap](ROADMAP.md), [implementation plan](IMPLEMENTATION_PLAN.md),
[product specification](PRODUCT_SPECIFICATION.md), [semantic evolution tracker](P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md)
and [Stage B gates](P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md).
It carries forward the explicit next product step in the [ten-ad execution plan](working-memory/2026-12-08_P16_TEN_AD_SOURCE_BRIEF_EXECUTION_PLAN.md).
It does not supersede permanent source, architecture, privacy, reasoning or promotion contracts.
M0/M1 are approved for execution; M2–M6 are concrete planned slices subject to their entry gates and
separate approval where existing governance requires it.

## Product outcome and architecture

One repeatable local workflow: select a posting → understand exact requirements and duties →
review personal evidence → decide the next preparation action → track progress →
prepare an application/interview → record feedback and revise decisions.
Use the existing local modular monolith, SQLite, browser/CLI, exact source versions and
private revisioned ledger. Original passages are evidence; candidate semantic labels
are not accepted employer facts. Personal evidence links express the user's deliberate
association, not proof of proficiency or eligibility. A missing link is unresolved, not a gap.
Never automatically transfer authority between candidate, user-reviewed, and promoted layers.
Prefer reasoning with explicit provenance and soft uncertainty rather than rigid keyword scoring.

## Execution and record discipline

For each slice record base/commit, changed owners, input provenance, test command and counts,
observable demonstration, failures/limits, next gate in dated working memory; update this tracker,
EXECUTION_TODO, WORKING_MEMORY and affected living docs. Historical sealed files stay byte-identical.
Use fresh isolated checkouts/profiles; synthetic EN/FA controls first, private data excluded from Git.
Exact-head green CI and reproducible local validation are distinct from semantic acceptance.
No release, promotion, automatic applications, communications, new acquisition or live model use
as part of M0/M1. Live E3 HOLD; 47-cell comparison frozen; B5/B6 gates remain unestablished.
No gate is closed by a plan, test count, mock output, or mere feature presence.
Track user utility through completed tasks, steps/time to discover evidence, and material errors;
do not invent measurements or report match percentages.

## M0 — Recover engineering integrity

**Entry:** published main has failed CI; local primary main previously at 1bf5225.
- [x] M0.1 Verify remote HEAD, local status and frozen design inputs; reproduce collection blocker.
- [x] M0.2 Restore exact historical DOC.3 blob; preserve newer source-brief profile separately and link it; keep all freeze bytes and checks unchanged.
- [x] M0.3 Run dependency check, Ruff, full pytest and strict-warning suite in isolated checkout; report any unrelated failure without hiding it.
- [x] M0.4 Publish normal fast-forward, verify exact push CI; verify clean and safely fast-forward primary WSL checkout without touching runtime data or config. If either is unavailable record precisely.
**Exit:** current code and preview preserved, full green CI and local source alignment verified, or explicit blocked status. Never weaken the freeze.

## M1 — Requirement-to-Evidence Workspace

**Entry:** M0 green baseline. Existing source brief v2, user ledger and preparation checklist are the implementation owners.
**Non-goals:** AI/CV matching, readiness/gap scoring, semantic candidate promotion, automatic mapping,
new source collection, development of a parallel personal ledger or task store.
- [x] M1.1 Trace exact source-brief/item/section/revision identity, verified HTML, personal evidence revision/currentness, shortlist/task owners, private routes/CSRF/no-store, storage initialization, consumers and tests. Select smallest coherent contract; version private schema if necessary and preserve upgrades.
- [x] M1.2 From a shortlisted job's opt-in requirements preview, select a specific exact source passage with visible candidate category/strength and original wording. Show its context and alternatives without flattening logical groups or treating board values as employer prose.
- [x] M1.3 Add explicit private manual evidence association: inspect eligible ledger record and select its exact active revision, save association keyed to posting/source revision/anchor and ledger reference, list/open/unlink. Display self-reported vs user-reviewed, no inferred satisfaction. Allow unresolved requirements with no saved link; do not generate or rank evidence.
- [ ] M1.4 Create a preparation task for a selected unresolved item through the existing checklist machinery; carry exact source reference and avoid duplicate/stale submission. User edits the proposed task, retains control. Preserve tasks when association changes. Reuse existing link/currentness semantics; no duplicate workflow.
- [ ] M1.5 On changed or unavailable source, correction or withdrawal, make affected relations viewable as historical/recheck-required; no silent reassociation/carry-forward, explicit fresh review and unlink/relink. Reject fabricated anchors, stale form, wrong job/revision, wrong ledger reference, withdrawn evidence as new association, malformed inputs and cross-profile access.
- [ ] M1.6 Prove end-to-end fabricated bilingual workflow, alternatives/ambiguous headings, no evidence, multiple distinct item links, correction/withdrawal, restart, source change/missing/tampered HTML, duplicate action, upgrade from previous schema, CSRF/loopback/no-store, escaped text, unchanged public exports and existing flows. Demonstrate installed loopback and document click path; run focused + full gates and publish exact CI.
**Exit:** one real user-controlled requirement→evidence→preparation workflow, no automated qualification judgment; explicit stale/history state.

## M2 — Job-specific capability expectation intelligence

**Entry:** M1 usable; reconcile [P2.3 candidate gate](working-memory/2026-11-11_NEXT_SUBSTANTIVE_CAPABILITY_EXPECTATION_SLICE.md), current P1.6 and semantic research status. No promotion without separate approval.
- [ ] M2.1 Reuse exact employer claims, source brief and accepted/current Capability/Work/Registry inputs; define evidence-backed job+capability candidate contract and identify genuinely missing reasoning.
- [ ] M2.2 Show exact requirement/depth/duties, bounded work implications with rationale, potentially relevant practical sub-capabilities (explicit vs inferred), unknowns and questions to investigate. No generic technology syllabus as employer facts.
- [ ] M2.3 Compare deliberately contrasting jobs (requirement-only vs work-rich vs ambiguous, nested alternatives); predefine source-first evaluation and fabricated controls; independently review on distinct eligible examples before any semantic adoption. Use existing local-only model gates/budget if inference later authorized; no model on ordinary read.
- [ ] M2.4 Deliver first selected job+capability candidate view with full source drilldown, correct stale/rejected states and repeatable evaluation receipt; record usefulness relative to existing preview.
**Exit:** source-faithful actionable interpretation beyond keyword echo, no invented roles or employer facts, uncertainty visible; decide retain/revise/reject. Durable P2.3 profiles and wider Market promotion separately gated.

## M3 — Explainable personal gap intelligence

**Entry:** M2 qualified interpretation; reviewed personal evidence model and its lifecycle/privacy/recovery requirements met.
- [ ] M3.1 Extend the ledger only where measured need warrants depth, independence, confidence, recency, practice/experience context, limitations, AI-assistance, exact evidence provenance and user review; reversible upgrade and qualified recovery path.
- [ ] M3.2 Design item-level comparative candidate using explicit facts, bounded implications and reviewed evidence; distinguish knowledge/practice/depth/integration/experience/evidence/recency/presentation/constraint gaps and unknowns. Alternatives stay alternatives. No opaque score.
- [ ] M3.3 Demonstrate partial evidence, competing explanations, unsupported claims, correction and withdrawal, context change, missing evidence vs actual gap. Compare to manual review; validate source and personal authority before persistent conclusions.
- [ ] M3.4 Deliver local candidate gap review, clear evidence/rationale, user corrections and action selection. Any durable readiness or score requires a separate explicit decision; no public export or automatic CV claims.
**Exit:** transparent, useful comparison with confidence/unknowns and reproducible controls; adoption decision recorded.

## M4 — Learning and project intelligence

**Entry:** qualified M3, reviewed user goals and constraints.
- [ ] M4.1 Derive candidate learning/practice/project/documentation/review/investigation actions from explicit gaps and opportunity context, link exact evidence and explain why. Differentiate diagnosed gap from hypothesis.
- [ ] M4.2 Prioritize by user goals, deadline, impact, dependencies, effort and uncertainty; keep estimated effort and inferred market benefits labeled. No market-frequency claim without qualified denominators.
- [ ] M4.3 Reuse checklist/weekly planning, add selectable plan and milestones with user approval, prerequisite handling, reevaluation after new evidence and progress without fabricated completion.
- [ ] M4.4 Compare usefulness to manual plan on contrasting fabricated career goals; verify lifecycle, editable goals, estimates, source changes and privacy. No automated external course purchase or browsing by default.
**Exit:** actionable prioritized plan, traceable to real reviewed inputs and user choice, with measured or explicitly unmeasured utility.

## M5 — Application and interview intelligence

**Entry:** evidence-backed M1–M4 path; reviewed personal claims and current source.
- [ ] M5.1 Construct a private draft job-specific application evidence pack with source revisions, selected reviewed personal evidence, strongest candidate project examples, known unknowns and preparation topics.
- [ ] M5.2 Offer explainable synthetic practice questions, project-story outline, or candidate CV/cover-letter wording. Every material factual user claim must map to reviewed evidence; no invented metrics/experience or guessed employer interview process. User approves all wording.
- [ ] M5.3 Add manual private application/interview states and dates only if needed beyond existing activity/deadline records. Distinguish application state from posting lifecycle and personal interest; exact source and evidence currentness.
- [ ] M5.4 Validate packs across correction/withdrawal, changed posting, unsupported claims and fabricated bilingual flows; no external sharing, submission, contact or autonomous messaging.
**Exit:** useful private preparation pack with exact provenance and editable draft, human final approval; no automated application.

## M6 — Career feedback intelligence

**Entry:** M5 usable, consented manual user outcomes and feedback.
- [ ] M6.1 Record explicit outcome and feedback separately from assumptions; preserve date, source and uncertainty, allow correction/withdrawal and privacy controls. Reuse existing history where possible.
- [ ] M6.2 Analyze repeated evidence-backed patterns cautiously, separate observation/correlation from causal explanation, show denominators and unknown reason. No rejection prediction or invented employer motives.
- [ ] M6.3 Propose revised preparation priorities tied to the feedback and current goals; user confirms updates. Never automatically train on unverified data or mutate authoritative capability records.
- [ ] M6.4 Demonstrate correction, ambiguous feedback, missing reason, conflicting outcomes, small samples, history protection and no private data export. Evaluate repeated-use utility and decide next strategic scope.
**Exit:** evidence-grounded career feedback loop; any autonomous learning, model retraining, broader market trend or analytics adoption separately qualified.

## Supporting AI research track

Continue existing P1.6 research by its own named gate when explicitly authorized:
source-first independent generalization, frozen E3 model/architecture comparison and
semantic/promotion evaluations. The product plan can proceed on manual candidate-only interfaces
where safe. Do not silently enable E3, use unapproved online APIs, or grant candidate output downstream authority.

## Milestone ledger

| Date | Milestone | Status / evidence |
| --- | --- | --- |
| 2026-12-18 | M0.1–2 | [Freeze repair and focused receipt](working-memory/2026-12-18_M0_FROZEN_INPUT_RECOVERY.md): 11/11 inputs match, 47 cells unchanged, 40 focused tests passed; full gate and local synchronization pending. |
| 2026-12-18 | M0.3–4 | Complete: 1,973 strict-warning tests passed, 57 skipped, Ruff and dependency check clean; exact main `9750da134093c5d45c3c3c9d0013e4ca9ceaa81d` [CI 50350240904](https://github.com/motafegh/jobhunter/actions/runs/50350240904) passed. Primary WSL source clean and fast-forwarded to that commit. |
| 2026-12-18 | M1.1–3 | Implemented and 77 focused strict-warning tests passed; [implementation receipt](working-memory/2026-12-18_M1_REQUIREMENT_EVIDENCE_LINKS.md). M1 remains open: preparation task integration, additional lifecycle/backup qualification and installed end-to-end gate remain. |
