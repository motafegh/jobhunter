# JobHunter — exposed composition dry run

**Not independent review material.** Four fictional public-repository source families and nine already exposed mutations, plus actual retained CI evidence. Do not give this answer-bearing archive to an independent reviewer before their source-first seal. No new holdout or semantic judgments. Read `PROTOCOL.md` and `REVIEW_REPORT.md` separately for independent review instructions.

## Offline mechanics (no repository, packages, network or credentials needed)

Unzip to an empty directory. With Node.js 18+ installed, run:

```sh
node verify.mjs
```

The verifier uses Node standard libraries only, reads the manifest allowlist, checks file SHA-256 fingerprints, compares the sealed original fixture to the exact replay emitted in CI 47232282137 and to the retained receipt, checks complete claim/relation partitions and source-key/evidence-role references, and regenerates TRACE.md in memory (must match byte-for-byte). Run twice; output is deterministic. It also checks four corruption controls in memory. It never writes files, runs a model, invokes the evaluator, constructs A2 records, runs a parser, or reaches the network. A portable result is **mechanics only**.

Open `TRACE.md` to follow source family → proposed claim/relation → direct citation / review context / counterevidence → original expected disposition → actual before/after outputs. Use `expectations.json` for the exposed authored stance and expected sets and `OBSERVED_REPLAY.json` for the exact actual run. The trace shows fixture-local keys, not A2 g-handles. Actual source coordinates were verified by the earlier CI integration test; complete packet/raw objects were not retained in the public receipt. This package cannot recompute their hashes independently; it preserves and checks their recorded linkage. `CI_RECEIPT.json` is the exact public receipt. File fingerprints establish integrity, not truth.

## Actual A2 replay (separate optional route)

Already verified in GitHub CI at 16f2b82d57c05aec1e231bc3c34650752e0c43ec, [run 47232282137](https://github.com/motafegh/jobhunter/actions/runs/47232282137). In an authorized clean, already-installed checkout of that revision, use only:

```sh
python -m pytest -q -W error -s tests/test_p16_composition_review.py
```

Expected 26 focused tests and replay SHA-256 `110dd18eae6b9b7286350b8d3f2a313e2e971bfc63fd4473dc5404b97441a669`. No full-suite or frozen evaluator run. This command uses actual A2 objects; the portable verifier only replays the **retained evidence**, not the A2 code. No new A2 execution claimed by this package.

## Mechanics exercise

Use TRACE.md, compare the two valid nesting cases to their missing-option variants, confirm the shifted-projection and missing-context rows separate source surfaces, and follow the board-scope case. Record only package integrity/trace agreement; do not fill an independent report or estimate model accuracy. The report form remains blank. For future independent review, share only the protocol and blank form before sealing fresh cases. No adoption or review result is implied.
