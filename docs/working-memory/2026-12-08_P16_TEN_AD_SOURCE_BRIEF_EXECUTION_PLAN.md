# JobHunter source-first job brief execution plan

## Starting point

The December 7 audit used commit `6b754c6aa7d547eb7e0445b0e87e5d3bf2d7eb61` and ten frozen Jobinja postings from one Python search. JobHunter captured all ten descriptions accurately. It stored eight English projections, zero English v30 analyses, and six original-language v9 drafts. All six drafts remained pending and each had an observed discrepancy. The same assistant wrote the source reference and checked the outputs. These ten postings are exposed regression cases.

The existing `jobhunter jobs source-brief` command, B2v7 original-source extraction, source-bound translation, and B4v6 compact rendering give us a starting point. The December 4 composition work also demonstrates how an unresolved relationship can be held while independent evidence remains visible. Check which behaviors the current command already gets right on the new cases before changing code. [Existing Stage B plan](../P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md) · [Composition proof](2026-12-04_P16_OFFLINE_SEMANTIC_COMPOSITION_INTEGRATION.md)

**December 8 execution checkpoint.** The opt-in brief is implemented. All 16 focused checks passed and all ten retained captures produced a brief. The same-author review found remaining interpretation gaps. The original source- and model-side gates remain open. [Execution receipt](2026-12-08_P16_TEN_AD_SOURCE_BRIEF_RECEIPT.md)

**First deliverable.** An opt-in local brief for one posting that answers what work is described, what is required or preferred, which routes the employer accepts, and what remains uncertain. Each consequential item leads back to the original passage or the specific job-board field and its source revision.

## 1. Reproduce the three failures and seal the checks

- [x] Preserve ten verified captures, the sealed source reference and baseline outputs in a private local evaluation workspace. Record the governing checkout and capture identities.
- [x] Run the existing `jobs source-brief` against the same isolated database and inspect the captured source, scope, board values and rendered result with the archived v2/v30/v9 audit.
- [x] Record 16 focused checks in a private manifest bound to source revisions and digests. Use fabricated equivalents for repository tests.

Use a config that points to the isolated capture database and take each job ID from the retained manifest.

```bash
jobhunter --config path/to/isolated.toml jobs source-brief JOB_ID --all --json
```

| First case | Required result | Error that blocks completion |
| --- | --- | --- |
| **A. Board value and prose waiver** | Preserve the education waiver, the board education field, and a distinct prose experience minimum. | A mandatory credential, a rewritten experience threshold, or a conflict hidden by an inferred resolution. |
| **B. Required section and alternatives** | Keep the technical requirement and its two options in the required section. Keep the following advantages separate and preserve cross-team duties. | Either option becomes preferred, both are required, or the following heading changes the preceding item. |
| **H. Qualifications without duties** | Keep skills in the qualifications groups and show when assigned duties are unspecified. Preserve the preferred broker example and its alternative. | Invented duties, or an exclusive or mandatory broker choice. |

Add targeted controls for a genuine duty, an ambiguous heading, a board field that explicitly says a qualification is unnecessary, and the same skill appearing with different strength in two sections. Keep an unresolved item visible as uncertain when the capture supports its wording but leaves its role or importance unclear.

## 2. Build the first working brief

- [x] Keep B2v7 as the base and bind provisional section evidence to the exact DOM heading. Refuse missing or mismatched retained HTML. Keep ambiguous section boundaries visible.
- [x] Present board eligibility values and their selectors separately from the employer prose. Surface explicit education waivers, unrestricted fields and absent values. Preserve the original wording of each experience threshold.
- [x] Extend the existing read-only CLI with B4v6-style compact evidence and full drilldown. Keep the first increment original-source only. Item-aligned translation and field-level projection display remain separate work.
- [x] Exercise original-source delivery where translation or analysis was unavailable. Check stale source revisions, missing and tampered HTML, invalid citation offsets and uncertain section context.

**Ready for the ten-ad replay when** all three case checks and the fabricated controls pass, every displayed material claim can be traced to its exact source, and the partial-output demonstration retains useful evidence. The deliverable is the working local brief, its focused tests, and a short before-and-after receipt.

## 3. Replay the full audit and decide what to ship

- [x] Replay the candidate offline on the same ten captures and compare it with retained results. Separately report the source brief and the model stages.
- [x] Record all ten delivery outcomes and the scoped semantic review. Keep per-case observations separate from the 16 sealed checks on three cases.
- [ ] Keep the candidate in local review if any false mandatory condition, invented duty, flipped obligation, lost explicit alternative, or unsupported material citation appears. Record the smallest failing case and repair it before replaying affected checks. Consider an independent, previously unseen source-first check through the existing Stage B gate when the exposed replay supports it.

**After the candidate earns the relevant approval**, decide whether to expose the brief more broadly through the existing production integration process. The downstream product milestone is one private requirement-to-evidence review for a shortlisted posting, followed by a preparation task for an unresolved item.

## Checkpoint to record after each increment

Record the Git commit, verified source and reference identities, completed checks, per-case results, open failure stage, and next bounded task. This plan is a focused execution aid under the existing Stage B and E3 trackers. Live E3, independent B5 verification, and B6 production promotion keep their existing decision gates. [Semantic evolution tracker](../P16_SEMANTIC_ARCHITECTURE_EVOLUTION_PLAN.md)
