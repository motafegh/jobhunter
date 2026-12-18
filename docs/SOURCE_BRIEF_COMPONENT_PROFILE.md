# Living source-brief component profile

Currentness: 2026-12-18; source route at fc97e20. This companion preserves the newer worked profile rather than modifying the [hash-pinned November 26 DOC.3 historical document](working-memory/2026-11-26_ARCHITECTURE_UNDERSTANDABILITY_DOC3_COMPONENT_PROFILES.md).

## P16 source brief

**ID:** P16-BRIEF. **Status:** R opt-in user-accessible source-only candidate path, not model semantic authority. **Owner role:** source evidence/presentation engineer.

| Field | Worked profile |
| --- | --- |
| Purpose / non-goals | Make original evidence quickly inspectable even without translation/analysis; not exhaustive semantic understanding or confirmed employer labels. |
| Entry boundary (S) | app_entrypoint.main -> source_brief_cli.main -> source_brief(database_path, source_job_id, all_evidence, preview_per_group). CLI jobs source-brief, early exit before export. Local web job detail -> GET /jobs/{source_job_id}/requirements?source_version=... -> same source_brief with all_evidence=True and pinned revision. |
| Inputs / outputs | Latest version for Jobinja job must have parse_status parsed; stored raw evidence path/content SHA, fields and semantic SHA. Output jobhunter-source-brief-opt-in-candidate-v2 with B2v7 role contract, evidence groups, exact anchor IDs/text, visible/drilldown counts, separate bounded source metadata, unreviewed alternative count and explicit candidate-only flags. |
| Responsibilities / dependencies | Deterministic SQLite query (mode=ro from first operation), raw HTML SHA verification, TranslationSourceVersion data object, interpret_original_source_candidate_v7 -> exact DOM source grouping and anchors; groups selected for display. No model, no translation prerequisite. B2 classifications are heuristic candidate labels. |
| Persistence / side effects | Read-only DB URI, read raw file; no initialization through writable TranslationStore; no model/source requests, export or accepted artifact writes. Output may contain private employer text locally; do not publish as safe evidence receipt. |
| Lifecycle / failures | Invalid job ID/preview limit, missing currently parsed version or missing/tampered raw HTML fails closed; no stale prior source substitution. CLI compact preview omits additional display items explicitly; --all and the web preview expose the extracted inventory, not exhaustive meaning. Web gives actionable unavailable/stale states and no silent source substitution. |
| Authority / consumers | Exact source text evidence only, role/strength labels unreviewed. Not accepted P1.6, Capability/Work/Registry/Market semantic input. No explicit work items != no real duties. |
| Tests / evidence | tests/test_source_brief_cli.py, test_web_job_requirements.py, test_first_use_demo.py, test_source_span_identity.py, test_p16_stage_b1_contract_design.py; DOC.2/E1.9 O: 82 extracted/35 visible/47 additional across three Nov23 cases, not recall or user utility. |
| Limits / decisions | B2 heading, modality and alternative topology limits RC06–09; preserve uncertain context and original text. Separate from B4 model fallback. Recheck raw identity, readonly/early-exit and source classification on change. |

Learning checkpoint: compare source_brief_cli.source_brief with TranslationService.current_artifact and English facade. This route can provide source visibility without a successful model call; exact anchor verification is not a guarantee of correct semantic role. A source-only result is useful to inspect, not a successful model interpretation.

See the [requirements-preview implementation and verification record](working-memory/2026-12-09_WEB_SOURCE_REQUIREMENTS_PREVIEW.md).
