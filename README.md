# JobHunter

[![CI](https://github.com/motafegh/jobhunter/actions/workflows/ci.yml/badge.svg)](https://github.com/motafegh/jobhunter/actions/workflows/ci.yml)

**JobHunter is a local-first career-intelligence system that turns real job postings into traceable, reviewable evidence for career decisions.**

It is designed as more than a scraper or generic LLM wrapper. JobHunter combines bounded public-source acquisition, immutable evidence, deterministic parsing, local model inference, strict factual extraction, explicit semantic review, capability/work intelligence, reviewed canonical mappings, and durable provenance.

The browser application is the primary repeated-use interface. The CLI exposes the same services and durable state for automation, debugging, review, and advanced workflows.

**Try JobHunter with fabricated jobs:** [Launch the offline first-use demo](docs/demo/FIRST_USE.md) in a fresh temporary profile.

**Inspect the evidence format:** [offline evidence walkthrough](docs/demo/README.md) (fabricated, no application install or database), then [local setup](docs/DEVELOPMENT_AND_LOCAL_SETUP.md) if you want to run the application.

**Project status:** [current runtime and versioned code](docs/CURRENT_RUNTIME_AND_VERSIONED_CODE.md), [execution tracker and gates](docs/P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md), and [latest handoff](docs/WORKING_MEMORY.md) are the durable pointers for current contracts, active work and dated evidence. Historical decisions are not instructions to restart completed work.

## Development and contribution model

JobHunter is also an AI-assisted engineering project. Ali directs the product, evidence/authority boundaries, semantic-review rules, and acceptance/rejection decisions, and evaluates the resulting behavior and research. Substantial architecture, source, tests, debugging, and continuation have been produced with AI assistance. The repository's product capability is therefore kept separate from claims about Ali's independent FastAPI, SQLite/SQL, LLM-orchestration, or full-source implementation ownership.

## What JobHunter does today

JobHunter currently supports an end-to-end Jobinja-centered workflow:

- discover and refresh public jobs through bounded, configurable search plans;
- preserve immutable source evidence and semantic job versions before interpretation;
- build a provenance-preserving English projection without replacing the employer's original text;
- produce conservative candidate responsibilities, requirements, strength, explicit depth, and exact evidence through the current P1.6 contracts;
- keep fresh semantic artifacts in a review gate before they can feed higher-authority layers;
- build Capability Intelligence above accepted factual claims while preserving complete source coverage;
- organize accepted work through Job Work Intelligence v2 without letting model prose replace source truth;
- maintain reviewed canonical concepts and exact claim mappings in the Canonical Registry;
- define target markets, retain immutable snapshots, and inspect deterministic profiles plus durable evidence-linked analytical reports;
- inspect the same durable state through a local browser UI and CLI;
- export a deterministic repository-safe public corpus for remote inspection and reproducibility;
- preserve selected semantic-review evidence as curated review snapshots.

The first **target-scoped Market / Role-Family Intelligence vertical slice** (I1-I7) has passed bounded real-local acceptance. Repeated target runs verified acquisition, membership, source-vs-semantic denominators, reuse, immutable snapshots, privacy, and shared browser/CLI read paths. Snapshot 6 contains six qualified core source postings, including one with explicitly accepted English P1.6 artifact 50 and frozen requirement/responsibility drill-down. These small samples do not establish broad-market prevalence. See the [I7 acceptance record](docs/working-memory/2026-09-26_MARKET_I7_FINAL_LOCAL_ACCEPTANCE.md).

The owner-requested same-target coverage follow-up is complete for this bounded target. Snapshot 15 has ten qualified members: six core, two adjacent, and two excluded. All six core postings have accepted-current English P1.6, with exact artifact evidence in the deterministic profile and browser/CLI drill-down. The unchanged rerun reused the same members and analyses. This remains a small target sample, not broad-market prevalence.

## Why the engineering is non-trivial

The central design problem is not "call an LLM on a job description." It is deciding **what may become authoritative, what remains interpretation, and how every important claim stays recoverable to evidence**.

JobHunter uses an explicit authority ladder:

```text
SOURCE FACT
    ↓
NORMALIZED CORRESPONDENCE
    ↓
ANALYTICAL INTERPRETATION
    ↓
RECOMMENDATION / DECISION SYNTHESIS
```

Important boundaries include:

- **source truth before reasoning** — acquired employer evidence is preserved before parsing, translation, or model interpretation;
- **deterministic vs model responsibilities** — identity, provenance, coverage, currentness, lifecycle, counts, and source bookkeeping stay deterministic;
- **reviewed promotion** — generated semantic candidates are not automatically treated as accepted truth;
- **exact lineage** — durable derived artifacts retain model, prompt, schema, source, and dependency identity;
- **local-first inference** — LM Studio is the primary local model boundary for translation and semantic reasoning;
- **partial-success semantics** — one failed fetch, translation, analysis, or downstream operation does not invalidate already successful durable work;
- **public/private separation** — runtime SQLite/history authority is local while only deliberately repository-safe projections are committed;
- **bounded acquisition** — source access, pages, retries, batches, and model calls are intentionally constrained.

## Architecture at a glance

JobHunter is intentionally a **Python modular monolith** with SQLite as the local runtime/history authority.

```text
Public Jobinja source
        ↓
immutable evidence + source observations
        ↓
jobinja-detail-v2 deterministic parsing
        ↓
semantic JobPosting version
        ↓
English projection v2
        ↓
reviewed P1.6 factual substrate
        ├──→ Capability Intelligence v9
        ├──→ Job Work Intelligence v2
        ├──→ reviewed Canonical Registry mappings
        └──→ bounded Market / report read models

Browser UI ─┐
            ├──→ shared application services ──→ SQLite
CLI ────────┘                                  runtime/history authority
                                                     ↓
                                      deterministic repository projections
                                         ├── corpus/
                                         └── review-snapshots/
```

The browser is server-rendered and intentionally shares the same service/data model as the CLI. There is no separate SPA data model, Node runtime, or distributed-service layer.

### Current semantic boundaries

Current public generation and accepted downstream contracts include (generation itself is not acceptance):

- English P1.6: `job-analysis-english-v30 / job-analysis-v5` (accepted-only v20/v21/v23/v28 compatibility);
- original-language P1.6: `job-analysis-original-v9 / job-analysis-v4`;
- Capability Intelligence: `job-capability-intelligence-v9 / job-capability-intelligence-v5`;
- Job Work Intelligence: `job-work-intelligence-v2 / v2.0`;
- Canonical Registry: `jobhunter-canonical-concept-registry-v1`;
- Public Corpus: `jobhunter-public-corpus-v1`.

Accepted v20/v21/v23/v28 English v5 artifacts retain their exact historical model and prompt identities and remain current-compatible only when explicitly accepted with current source and translation dependencies. New English generation uses v30/v5; pending or rejected prior-contract candidates do not satisfy v30 currentness. No accepted anchor is mass-regenerated merely because the public runtime advanced.

Role Capability Blueprint v6 remains implemented as **experimental/historical research**, not an accepted current decision layer.

## Choose the evidence or runtime you want

| Route | What you get | Requirements and boundary |
| --- | --- | --- |
| [Fabricated offline walkthrough](docs/demo/README.md) | Inspect source wording, exact retained comparison and evidence holds; verify the existing public archive | Repository files; Node.js 18+ for the mechanical verifier. No JobHunter installation, SQLite, real records or model. Development-only, not independent review. |
| [Committed public corpus](corpus/README.md) | Repository-safe projection of publicly accessible source and approved current artifacts | Read-only files or installed `jobhunter-corpus status` for current manifest counts. Not an import or a substitute SQLite database. |
| Fresh local runtime | Your own empty local database after initialization | Python 3.12+, isolated environment and explicit ignored local config. No seed data or model required to open the browser. |
| Existing installed runtime | Your existing jobs, history and accepted/current artifacts | Use its known config and data path; do not overwrite or replace it with a demo config. Output depends on local state and source/dependency currentness. |

The corpus deliberately excludes private SQLite, raw HTML/evidence paths, raw model protocol, credentials, local configuration, logs and personal career state. Known/discovered job identities are not a count of complete or accepted analyses. Read the manifest at the revision you are inspecting rather than relying on a duplicated dated count in this README.

## Private personal evidence recovery

The offline ledger-only backup/restore workflow supports [passphrase-encrypted backups](docs/working-memory/2026-12-05_PRIVATE_LEDGER_BACKUP_RESTORE.md#encrypted-backups) and [plain SQLite backups](docs/working-memory/2026-12-05_PRIVATE_LEDGER_BACKUP_RESTORE.md#user-workflow). It preserves revision history, including withdrawn descriptions, without exporting jobs or other local state. Use explicitly selected closed files and a separate empty restore directory; never restore into an existing profile.

## Quick start

### 1. Evidence walkthrough (no application installation)

From a clean checkout, with Node.js 18+ available:

```bash
node docs/review/2026-12-04-semantic-composition/dry-run/verify.mjs
```

Expected status: `PASS_EXPOSED_MECHANICS_ONLY`, nine retained fabricated scenarios and four rejected corruption controls. Follow the [demo guide](docs/demo/README.md) to understand the output and trace. This reads committed evidence; it does not execute the A2 candidate or qualify semantic accuracy. Node is optional for this evidence verifier, not an application runtime dependency.

### 2. Install a fresh local developer environment

Cloning and dependency installation normally need network access (or an already available checkout and local package cache). Subsequent offline planning, local read paths and the evidence walkthrough do not need Jobinja or LM Studio.

```bash
git clone https://github.com/motafegh/jobhunter.git
cd jobhunter
python -m venv .venv
source .venv/bin/activate       # Linux/macOS/WSL
python -m pip install -e ".[dev]"
jobhunter init --path config/local.toml
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Run commands from the repository root; the portable config uses relative data paths. Do not reuse this bootstrap in a populated checkout or use `--force` to replace an existing config. `JOBHUNTER_*` environment overrides may affect even explicitly loaded configurations; check that they do not point to another runtime or enable unintended services.

`init` writes ignored config and creates the configured data/evidence directories; it does not populate jobs or import the public corpus. For an installed **new, empty** runtime, use:

```bash
jobhunter --version
python -m pip check
jobhunter --config config/local.toml jobinja plan
jobhunter --config config/local.toml jobs list
jobhunter-app --config config/local.toml --no-browser
```

The plan prints a bounded search plan without fetching pages. `jobs list` initializes the local schema if needed; with no discovered jobs it shows `Local jobs shown: 0` and `No matching jobs.` Open http://127.0.0.1:8765/ in your browser; an empty job catalog is valid. These are separate application setup commands, not the fabricated walkthrough; see [setup and verification limits](docs/DEVELOPMENT_AND_LOCAL_SETUP.md).

### 3. Existing runtime and public-corpus inspection

For an existing installation, use its actual config and data paths. Read-only inspection is not the same as regeneration or acceptance. From the repository root, `jobhunter-corpus status` reads the committed manifest without consulting SQLite. `export` and `verify` consult runtime SQLite; neither is needed for the offline demo, and export can replace the selected public projection.

For additional local and optional live/model commands, see the [setup guide](docs/DEVELOPMENT_AND_LOCAL_SETUP.md). Do not run `doctor`, `discover`, `sync`, `fetch`, `analyze` or model-backed operations just to verify installation. They have separate service/acquisition or inference boundaries. Development quality gates are described below; they are not prerequisites for reading the fabricated example.

## Technology stack

| Concern | Current choice |
| --- | --- |
| Language/runtime | Python 3.12+ |
| Web application | FastAPI, Uvicorn, Jinja2 |
| Persistence | SQLite |
| Typed validation/contracts | Pydantic, JSON Schema |
| HTTP/source access | HTTPX |
| Local structured inference | LM Studio through OpenAI-compatible APIs + Instructor |
| Testing | pytest |
| Lint/static quality | Ruff |
| CI | GitHub Actions |
| UI model | server-rendered browser UI + shared CLI services |

The architecture deliberately avoids microservices, Kubernetes, a separate SPA, vector infrastructure, queues, or cloud dependencies until a measured product need justifies them.

## Research and acceptance boundary

The current English v30/v5, original v9/v4 and Capability v9/v5 routes remain unchanged. Generation is not acceptance; newly generated original-language v9 artifacts are pending review. Historical accepted artifacts retain their exact provenance and compatibility/currentness conditions.

The original-source brief (an opt-in read path using existing local source data, available through **Review job requirements** on the local job detail and through `jobs source-brief`) and B2/B4 research views expose source-grounded **candidates**, not proven exhaustive semantic coverage. The offline segmentation, evidence-scope and A2 semantic-composition research is development-only; the composition candidate is fixed for the proposed independent review, with no adoption or production promotion. Live E3 is on hold; the 47-cell comparison remains frozen, B5 independent generalization and B6 promotion remain gated. See the [execution tracker](docs/P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md), [runtime index](docs/CURRENT_RUNTIME_AND_VERSIONED_CODE.md) and [review-readiness record](docs/working-memory/2026-12-04_P16_SEMANTIC_COMPOSITION_REVIEW_READINESS.md) for precise status. Broader research directions (model comparisons, RAG, agents, training and other future intelligence) are governed by the [research companion](docs/AI_ARCHITECTURE_RESEARCH_AND_EVOLUTION_PLAN.md), not authorized simply by appearing in that plan.

Past Stage B source, presentation and calibration decisions are retained in the [working memory](docs/WORKING_MEMORY.md); their dated next-action wording is historical where superseded. Current model reliability, translation fidelity, independent usefulness and broader market representativeness remain unestablished. Unknown is not absence.

## Current maturity

Accepted/current foundation and active frontier:

```text
Phase 1                                  CLOSED
P2.1 Canonical Registry                 CLOSED
P2.2A Job Work Intelligence             ACCEPTED / CLOSED
P2.2B first responsibility pilot        CLOSED / NO-PROMOTION / DEFER
Market foundation investigation         PASS / COMPLETE
Market first vertical slice             I1-I7 ACCEPTED / CLOSED FOR BOUNDED SCOPE
RoleFamilyIntelligenceReport R1-R4       ACCEPTED / CLOSED
P2.2B-B2 semantic review R1-R6          COMPLETE
P2.2B-B2 R1/R2                          ACCEPTED / APPLIED / VERIFIED
P2.2B-B2 R3-R6                          ACCEPTED / APPLIED / VERIFIED
P2.2B-B2                               CLOSED / ACCEPTED, SIX-CANDIDATE SCOPE
P2.3A factual comparison                DELIVERED / ENGINEERING CLOSED
```

B2 is now closed and the October 26 owner-authorized bounded P2.3A slice is implemented. **Compare jobs** (`/compare`) places up to three jobs' accepted qualifications, explicit depth, and direct responsibilities together, with literal wording search and evidence drill-down. Existing current Capability-v9 grouping is optional job-local interpretation; each factual claim is counted once. Viewing the page does not call models or persist a profile. Owner time savings remain unmeasured; the summary prototype was not promoted. The frozen-Market-context bug is repaired. The subsequent capability-expectation direction and persistent P2.3 profiles remain separately gated; the active execution tracker controls sequencing.

Five heterogeneous accepted P1.6 → Capability chains currently serve as semantic anchors across AI/ML, sparse listings, Python/software, network/security, and operations/platform role shapes.

JobHunter does **not** currently claim:

- semantic acceptance across every discovered job, automatic semantic truth from candidate evidence, or general translation/model reliability;
- broad-market representativeness from the bounded first-slice sample;
- repost/new-ID-adjusted `unique demand` statistics;
- a complete canonical labor-market taxonomy;
- arbitrary-web ingestion;
- reviewed personal capability/gap scoring;
- autonomous job applications;
- production-scale multi-user deployment;
- an evaluated RAG/agent platform.

Those boundaries are intentional: current claims stay narrower than the evidence.

## Project structure

```text
src/jobhunter/        application, domain, persistence, inference, CLI and web modules
tests/                deterministic unit/integration/regression coverage
corpus/               complete current repository-safe public projection
review-snapshots/     selected semantic-review and acceptance evidence
docs/                 product, architecture, policies, plans and engineering history
scripts/              bounded audits and historical/verification utilities
.github/workflows/    CI quality gates
```

Historical/versioned semantic implementations are retained for reproducibility and compatibility. They are not all current runtime paths; disposition is handled conservatively rather than by mass deletion.

## Documentation

Useful entry points:

- [`docs/PRODUCT_SPECIFICATION.md`](docs/PRODUCT_SPECIFICATION.md) — product purpose, current capabilities, outputs, and boundaries;
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — core architecture, authority, persistence, and runtime design;
- [`docs/DOMAIN_AND_ANALYSIS_MODEL.md`](docs/DOMAIN_AND_ANALYSIS_MODEL.md) — domain/analysis semantics;
- [`docs/SOURCE_POLICY.md`](docs/SOURCE_POLICY.md) — acquisition and source-authority rules;
- [`docs/UTILITY_EPISTEMIC_AUTHORITY_AND_REASONING_POLICY.md`](docs/UTILITY_EPISTEMIC_AUTHORITY_AND_REASONING_POLICY.md) — epistemic/decision authority;
- [`docs/CURRENT_RUNTIME_AND_VERSIONED_CODE.md`](docs/CURRENT_RUNTIME_AND_VERSIONED_CODE.md) — current runtime and versioned-code dispositions;
- [`docs/P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md`](docs/P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md) — single current execution tracker for the semantic evolution;
- [`docs/CURRENT_STATE_RECONCILIATION_2026-10-10.md`](docs/CURRENT_STATE_RECONCILIATION_2026-10-10.md) — dated reconciliation baseline, read with later overlays;
- [`docs/P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md`](docs/P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md) — controlling Stage B gates; follow the current evolution tracker and handoff for superseding evidence and next decisions;
- [`docs/MARKET_ROLE_FAMILY_INTELLIGENCE_PLAN.md`](docs/MARKET_ROLE_FAMILY_INTELLIGENCE_PLAN.md) — controlling Market plan and authorized first slice;
- [`docs/working-memory/2026-09-14_MARKET_ROLE_FAMILY_FOUNDATION_INVESTIGATION_DECISION.md`](docs/working-memory/2026-09-14_MARKET_ROLE_FAMILY_FOUNDATION_INVESTIGATION_DECISION.md) — formal foundation PASS/authorization;
- [`docs/DEVELOPMENT_AND_LOCAL_SETUP.md`](docs/DEVELOPMENT_AND_LOCAL_SETUP.md) — fresh-clone development setup and optional local services;
- [`docs/demo/README.md`](docs/demo/README.md) — first-reader fabricated evidence walkthrough and separate corpus/runtime inspection routes;
- [`corpus/README.md`](corpus/README.md) — public corpus contract and usage;
- [`review-snapshots/README.md`](review-snapshots/README.md) — curated semantic-review evidence;
- [`SECURITY.md`](SECURITY.md) — security scope, secret/private-state rules, and vulnerability reporting.

The repository also retains detailed plans, experiments, working memory, and historical acceptance records for engineering traceability. They are deeper implementation history, not the intended first-pass product narrative.

## Quality and trustworthiness

The existing CI workflow normally runs these deterministic gates on pushes to `main` and pull requests (documentation-only commits may explicitly skip CI; the badge is not proof every revision has run):

```bash
python -m pip check
ruff check .
pytest
pytest -W error
```

CI also smoke-checks installed public entrypoints and offline public/demo paths so packaging/onboarding breakage is visible.

Beyond ordinary tests, the project has regression coverage around source parsing, translation integrity, P1.6 factual contracts, semantic review, Capability reconciliation, lifecycle/source truth, public-corpus projection, Canonical Registry behavior, Work Intelligence, CLI behavior, and browser workflows.

The design prefers **unknown / unresolved / review-required** over fabricated certainty and treats provenance or authority violations as correctness failures rather than presentation details.

## Product direction

The long-term loop remains:

```text
MARKET
→ ROLE / CAPABILITY INTELLIGENCE
→ REVIEWED PERSONAL EVIDENCE
→ GAPS / CONSTRAINTS
→ LEARN / PRACTISE / BUILD / VERIFY
→ APPLICATION DECISION
→ OUTCOME
→ UPDATED EVIDENCE AND DECISIONS
↺
```

The target-scoped Market substrate, durable bounded analytical reports, B2 normalization, and bounded factual comparison are accepted in their respective scopes. The comparison stage is engineering-closed; concrete job-specific capability expectations and promoted families/archetypes, persistent capability profiles, Market v2, trends, and personal comparison retain their separate gates.

The October 26 evaluation and bounded browser slice follow the post-B2 capability-profile direction before promoted P2.2C. Strategy A preserves all 175 target claims without compaction. Optional Capability grouping is available only on the five older anchors and has overlapping claim support. The implemented browser retains factual fallback and distinct counts; no new inference or persistent profile state was introduced. See `docs/working-memory/2026-10-26_B2_CLOSURE_AND_P2_3A_BOUNDED_BROWSER_DECISION.md` for evidence and limits.

## License

JobHunter is licensed under the [MIT License](LICENSE).
