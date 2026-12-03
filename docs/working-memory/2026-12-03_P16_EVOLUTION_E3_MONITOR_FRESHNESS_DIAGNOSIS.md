# 2026-12-03 — bounded monitor freshness diagnosis

**Status:** predicate isolated in one new monitor-only capture; historical first predicate and physical clock/delivery root cause not established. Base `2b45ee6ecddf61699bde34ce87386777eaa28507`; exact-commit CI 47133581757 passed (owner confirmed). Continues [control-only preflight](2026-12-03_P16_EVOLUTION_E3_BROKER_CONTROLS_PREFLIGHT.md). No SDK worker, LM Studio request, model mutation, generation, comparative cell, production or admission change.

## Retained attempt

All four private evidence hashes match the published receipt. The 22-row original host trace has final mtime minus final native timestamp +3.018781s. Both parent events record the combined freshness/association error. Final file state is not the contemporaneous stable snapshot: the original parent did not retain the evaluated now, mtime and last sequence. The first historical failing predicate cannot be uniquely reconstructed.

## One short capture

Run existing native monitor for six seconds on a new private trace; WSL observer waits for file and samples for eight seconds after first observation. Invoke the unchanged host_samples function using a read-through path spy capturing the actual stat/read values and a time proxy returning the actual WSL wall clock at the function's time call. No substituted timestamps, thresholds, or production code edits. Private trace and observation hashes in [safe receipt](2026-12-03_p16_readiness/SAFE_E3_MONITOR_FRESHNESS_DIAGNOSIS.json). Both processes exited 0. No second capture.

The monitor wrote 24 samples; all 24 sequences observed by the parent-side observer, native interval 0.225–0.273s. All 81 evaluations rejected. On the first observation WSL now minus mtime was +0.002926s (passes [-0.05,1]); mtime minus native observed_at was +4.580422s (fails [-1,1]). Across 64 observations the first failing predicate was timestamp association; their arrival age passed. Association difference was +4.096579 to +4.580422s over the capture. The remaining 17 evaluations, all on the final sequence after publication ceased, failed arrival age first (>1s); association also remained outside bounds. These are repeated reads, not 81 independent samples.

## Interpretation and stop

The new capture establishes the immediate first failing predicate for fresh reads: `not -1.0 <= after.st_mtime - last <= 1.0`. It distinguishes this from the later stale-file condition. Healthy sequence delivery and small local file age do not establish true cross-domain latency: mtime is a filesystem timestamp, not an independently measured arrival instant. The changing positive difference is consistent with clock offset/rate adjustment, timestamp-domain semantics, delivery delay or combinations; this capture has no independent simultaneous clock reference with bounded latency or independent publication/arrival timing. Do not infer a clock synchronization root cause or transplant the new predicate finding onto the original attempt as proof. Exact historical snapshot is missing. No fix, tolerance adjustment, resynchronization, runtime retry, or admission amendment authorized or performed.

All E3 live gates remain unchanged, including exact structured HTTP sizing, continuous resource freshness, server termination and owned cleanup. E3.1 open, master 28/45. Stop after publication.
