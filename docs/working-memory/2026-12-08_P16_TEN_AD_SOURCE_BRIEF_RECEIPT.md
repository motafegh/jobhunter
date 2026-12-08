# Original-source job brief and ten-ad replay

December 8, 2026. This is the deliverable for the [execution plan](2026-12-08_P16_TEN_AD_SOURCE_BRIEF_EXECUTION_PLAN.md). The base was `6b754c6aa7d547eb7e0445b0e87e5d3bf2d7eb61`. The brief is an opt-in, local, read-only view over a retained posting. Its categories and obligations are provisional.

```bash
jobhunter --config path/to/isolated.toml jobs source-brief JOB_ID
jobhunter --config path/to/isolated.toml jobs source-brief JOB_ID --all --json
jobhunter --config path/to/isolated.toml jobs source-brief JOB_ID --expect-source-version VERSION
```

The compact view gives priority to items with alternative wording. Full drilldown shows the extracted passages in source order within each section. JSON includes original character and UTF-8 byte offsets, the original field and item digests, the retained revision, and the same evidence for the preceding section heading when identified. The view separates board eligibility values from prose and flags a listed education value alongside an explicit prose waiver. It prints an absence message when no assigned-duty items are classified, and labels explicit examples separately from other connective wording. It preserves the wording of alternatives for inspection and leaves their logical scope provisional.

The existing CLI route reads the latest parsed retained row and verifies its original HTML before producing a brief. `--expect-source-version` refuses a different revision. B2v7 and its historical artifacts retain their identities. The brief applies its section overlay at display time. Original-language evidence remains available when a model artifact or English projection is absent. This increment has no translation display, write path, model call, source acquisition, or automatic authority for later analysis.

## Exposed results

All ten exact capture digests and revision IDs were verified against the private manifest. The same source-first reference was used for the incumbent and candidate reviews. The local run verified every displayed JSON citation against its own source revision and checked that the isolated database contents were unchanged. The ten briefs delivered **10/10** original-source evidence views. The retained baseline delivered **8/10** English projections, **0/10** English v30 analyses, and **6/10** original-language v9 drafts pending review. Those are delivery counts for different outputs. No model was rerun for this increment.

The 16 sealed checks cover cases A, B and H. All passed. The other seven were reviewed against selected material points in the existing source reference. The same assistant performed the implementation and reviewed the output, so the results qualify exposed regression behavior only. The table uses audit order and omits the original posting text, identifiers, and links.

| Case | Stored English projection | Stored v30 | Stored v9 | Candidate brief and source review |
| --- | --- | --- | --- | --- |
| A | Yes | Failed | Pending | 6/6 checks. Shows the prose waiver, separate board education and experience values, the explicit prose minimum, and the illustrative broker examples. Several technical skills retain provisional strength. |
| B | Yes | Failed | Pending | 4/4 checks. The option remains inside the required section, the subsequent preference has its own heading, cross-team work stays a duty, and the board education field is explicitly unrestricted. A benefits sentence remains unresolved. |
| C | Rejected | Prerequisite absent | Failed | Delivered the original technical and AI-tooling qualifications despite rejection upstream. An explicit advantage now reads as preferred. Some location and schedule passages remain unresolved. |
| D | Yes | Failed | Pending | No invented duty list. Both strengths for the same technical skill remain separate. The seniority option stays visible in the original context and the board experience is explicitly unrestricted. The closing invitation retains an overly broad conditions label. |
| E | Yes | Failed | Failed | Preserves explicit work on the backend, queue examples, and the difference between required tooling and a preferred familiarity item. Some company-introduction text still carries a broad benefits label. |
| F | Yes | Failed | Pending | Retains the database alternative and the framework examples, and keeps sector experience preferred. Behavioral and eligibility wording remain separately inspectable. |
| G | Rejected | Prerequisite absent | Failed | Shows the duties and two technical either/or passages in their original wording. The experience field remains separately attributed to the board. |
| H | Yes | Failed | Pending | 6/6 checks. No duty list added. The targeted project, database, queue and API passages are qualifications. The other-broker route keeps its preferred context. |
| I | Yes | Failed | Failed | Shows backend duties, preserves the preferred framework and broker passages, and treats the model-related board title as a board field. Some core skills retain provisional strength. |
| J | Yes | Failed | Pending | Preserves the framework and leadership alternatives as written. Integration oversight stays in the work evidence. Some applicant qualifications lack a determinate strength. |

Fabricated repository controls cover mixed Persian and English, the same capability in different sections, real duties versus qualifications, ambiguous headings, source waivers, unrestricted or missing board values, missing/mismatched retained HTML, invalid citation offsets, stale source selection, and a source-only database with no translation or model artifacts.

**Release boundary.** The published increment exposes the existing experimental local route. General employer-meaning coverage, independently reviewed unseen performance, and production promotion remain open. Next, carry the logged scope gaps into the existing Stage B decision before selecting a distinct independent set. [Stage B gates](../P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md#b5--fresh-independent-verification-do-not-tune-on-this-cohort)
