# JobHunter — reproducible offline walkthrough

Start here if you want to understand the project's evidence and authority boundaries before installing the application. This first-reader example uses **only existing fabricated, already exposed** examples from the completed offline semantic-composition investigation. It needs no maintainer database, job acquisition or model. It is not a new experiment, independent review or deployed feature.

[Back to project overview](../../README.md) · [Local developer setup](../DEVELOPMENT_AND_LOCAL_SETUP.md) · [Current runtime](../CURRENT_RUNTIME_AND_VERSIONED_CODE.md)

## 1. Run the existing verifier

From the repository root, with Node.js 18+ already installed:

```bash
node docs/review/2026-12-04-semantic-composition/dry-run/verify.mjs
```

Alternatively, download the **unchanged** [exposed dry-run ZIP](../review/2026-12-04-semantic-composition/composition-exposed-dry-run.zip), extract into an empty directory and run `node verify.mjs` there. No npm dependencies or Python application install are needed. Do not give the answer-bearing package to a future independent reviewer before their source-first seal.

Expected excerpt (the actual output is JSON with additional corruption-control details):

```json
{
  "status": "PASS_EXPOSED_MECHANICS_ONLY",
  "cases": 9,
  "source_families": 4,
  "claim_occurrences": 44,
  "relation_occurrences": 12,
  "candidate_only_claims": 32,
  "held_or_quarantined_claims": 12,
  "candidate_only_relations": 4,
  "held_relations": 8,
  "old_review_rejections": 1,
  "all_sealed_dispositions_match": true,
  "actual_a2_rerun": false,
  "independent_review_performed": false,
  "adoption_authorized": false
}
```

All four in-memory corruption controls must report rejected. The verifier checks the existing manifest, fixture/replay hashes, evidence-role references and disposition partitions, then regenerates the source-to-output trace and compares it exactly. It does not execute JobHunter's parser, A2, a model or the frozen evaluator. Node is an optional tool for this package, not an application runtime dependency.

## 2. Follow the evidence: nested qualifications

Open the [source-to-output trace](../review/2026-12-04-semantic-composition/dry-run/TRACE.md) (source family `nested`) alongside the [sealed fabricated fixture](../review/2026-12-04-semantic-composition/dry-run/expectations.json) and [retained actual CI replay](../review/2026-12-04-semantic-composition/dry-run/OBSERVED_REPLAY.json).

The fictional source says:

> Both the following qualification route and Linux knowledge are required.
>
> Either of the following credentials is sufficient for the qualification route:
>
> A security certificate.
>
> Equivalent practical knowledge.
>
> Knowledge of Linux.
>
> Maintain API services.

The existing authored claim IDs are `a` (certificate option), `b` (practical-knowledge option), `c` (Linux knowledge), `d` (maintenance duty), and `p` (complete route summary). Relation `i` represents OR(a,b), and `o` represents AND(i,c). The connective can directly support the relationship without repeating each individual leaf citation. Neither option observation alone establishes complete eligibility.

Compare the exact retained results:

| Existing case | Incumbent visible proposals | Composition candidate-only | Composition held | Relations candidate-only / held |
| --- | --- | --- | --- | --- |
| `nested-connectives-only` | d, p | a, b, c, d, p | none | i, o / none |
| `nested-missing-option` | d, p | a, c, d | b, p | none / i, o |

In the second case the mock wrongly cites the certificate evidence for practical knowledge. The authored review requires b's own evidence. The complete route and its dependent summary are held, but the independent maintenance duty and supported option observations remain available. No accepted eligibility conclusion follows from either row. The original structural holds cannot be released by a review layer.

## 3. Check negation, context and uncertainty

In the existing `translation` family, the original Persian credential wording says a degree is **not required**, while the fabricated English projection says it is mandatory. The original Go wording states a preference. The translated description is a whole-field association, not verified per-clause alignment; board metadata also does not confirm a requirement.

| Existing case | Composition candidate-only | Held or quarantined |
| --- | --- | --- |
| `shifted-projection` | d, k, n | h, t |
| `shifted-projection-context-missing` | d, n | h, k, t |

Here n is the original nonrequirement, t the contradictory mandatory-degree proposal, k the Go preference, h the unsupported mandatory-Go proposal and d the duty. In the missing-context case, k's original context is outside request scope, and h is structurally quarantined. The incumbent report rejects that review entry. The trace preserves the original, projection, board and scope distinctions; missing evidence is not evidence that the underlying statement is absent or false.

These are retained results from the actual earlier fabricated A2 integration with authored review judgments, not outputs generated by the portable command. Source keys in the trace are fixture-local labels, not actual A2 handles. Complete packet/raw objects are not stored in the public package; prior CI verified original character/UTF-8 offsets and bound the packet, response, record and review fingerprints.

## 4. What is and is not reproducible

- **Verified now:** unchanged archive SHA-256 `82f05354c0e23dcaa91da3de99ead975918ab3432bf036a1600fac49ec4f97e5`; extraction and the standalone filesystem command, twice in the extracted directory and twice at the checkout-shaped path, in an isolated workspace with Node 22.16.0. All runs produced identical output. See the [onboarding receipt](../working-memory/2026-12-04_PUBLIC_ONBOARDING_OFFLINE_REPRODUCIBILITY.md).
- **Previously executed actual A2:** exact code commit [16f2b82](https://github.com/motafegh/jobhunter/commit/16f2b82d57c05aec1e231bc3c34650752e0c43ec), [CI 47232282137](https://github.com/motafegh/jobhunter/actions/runs/47232282137): 26 focused/169 selected broader tests, three identical replay hashes. A separately installed checkout at that exact revision can run the targeted command in the [package README](../review/2026-12-04-semantic-composition/dry-run/README.md). That command was not rerun for this onboarding change.
- **Not established:** independent semantic accuracy, translation alignment/fidelity in general, measured career-decision usefulness, real employer confirmation, candidate adoption, deployed quality or live E3 authorization. Four source families and nine related variants are not nine independent employers or a representative accuracy sample.

## 5. Separate routes: real public corpus and local application

| Route | Source of state | What to expect |
| --- | --- | --- |
| This fabricated example | Committed fixture, retained CI replay and verifier | Exposed candidate-only evidence; no database needed |
| [Public corpus](../../corpus/README.md) | Committed public projection of real source and current approved artifacts | Read-only inspection at the checkout revision. Installed `jobhunter-corpus status` prints manifest counts; discovered identities are not all processed or accepted. Do not import it into SQLite or assume every stage file exists. |
| Fresh local application | Own ignored config and newly initialized local SQLite | Empty job catalog until you intentionally populate it through an authorized workflow; no maintainer database or seeded demo. |
| Existing installation | Existing configured SQLite and evidence directories | Local records and dependency-current review state; use the known config, not an initialization command or the corpus. |

The earlier public-corpus two-chain walkthrough is preserved in [repository history](https://github.com/motafegh/jobhunter/blob/8a19da56f4b95bc8203ab094a08183449718be39/docs/demo/README.md). It concerns real public artifacts and is not part of this fabricated walk-through; its dated counts and artifact-specific claims were not revalidated here. Use the current corpus manifest, not those historical counts. The corpus and selected review snapshots are projections/evidence, not runtime authority.

For the actual browser and CLI, follow [local setup](../DEVELOPMENT_AND_LOCAL_SETUP.md). No screenshots are fabricated from templates, mocks or empty state. A genuine browser screenshot requires separate safe local runtime access. Independent review remains open; share only the protocol and blank form before sealing independent cases.
