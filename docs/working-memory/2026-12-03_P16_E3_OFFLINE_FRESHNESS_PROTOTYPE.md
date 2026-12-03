# E3 — offline causal freshness prototype closure

**Status:** owner-approved Option A offline engineering milestone completed; **live E3 HOLD**. Base `d9585d8f9e7d6b4c108b769a5d40500398522e2a`; exact-head [CI 47155617379](https://github.com/motafegh/jobhunter/actions/runs/47155617379) success independently checked. Implements the [approved decision](2026-12-03_P16_E3_FRESHNESS_DESIGN_DECISION.md), not a runtime admission amendment. Master 28/45; E3.1 overall still open.

## Implemented scope

| Owner | Demonstrated responsibility |
| --- | --- |
| `src/jobhunter/p16_lab_freshness.py` | Pure parent and producer state machines over injected integer monotonic ticks; no system clock, network, storage, SDK, production imports or runtime path. Strict bounded JSON bytes (duplicate, noninteger, incomplete and oversized envelopes rejected); version, exact run/lease/session/epoch identity, ordered sequence, one-use challenge, canonical response digest and exact wire hash. |
| Producer | Trusted measurement callback after challenge receipt, oldest/completed/prepared order and producer-local age, sensor safety, independent cadence/deadline/continuity checks. Cached earlier measurements cannot be restamped into validity under the trusted callback contract. |
| Parent | S recorded before challenge emission; R after complete response verification; T at evaluation. Separately enforce T-S sample-age upper and T-R receipt age, injected absolute deadline/cadence and pending timeout. Previous valid receipt cannot be refreshed after an expired gap, even if a newer reply is structurally valid. Only synthetic-fresh or explicit awaiting/stop; never grants live authority. Prior receipts retained in memory; first failure sticky. |
| Synthetic session lease | Explicit in-memory qualification, shared policy identity, one role claim per participant, restart/revocation invalidates both on next check. This fixture models failure signaling, not a durable or cross-process lease, authenticated identity or actual watchdog scheduling. |
| `p16_lab_freshness_replay.py` | Deterministic two-domain parent/producer harness exchanging serialized bytes, independent injected clocks/offsets and simulated delays; one ordered two-exchange wall-drift scenario plus ten stopped scenarios. No model, source or host data. |
| B comparison only | Interval arithmetic using earliest mapped sample time and explicit qualified uncertainty/validity; missing drift qualification, expired mapping or inconsistent causality rejects. No second transport or calibration implementation. |

Strictly synthetic limits in tests are not proposed timing settings. Digests bind canonical content and exact received wire hash, not adversarial attestation. Clock qualification, fresh measurement provenance (including oldest constituent), trusted one-use challenge and session continuity are explicit supplied assumptions; a digest or equal-resolution timestamp does not prove a new physical measurement. T-S bounds age in the parent elapsed-time domain under those assumptions, not exact physical age or continuous host safety. Real rate, resolution, sleep/suspend/rollback handling and watchdog scheduling remain unqualified.

## Executed verification

Initial 95 focused tests passed (0.10s); initial all E3 lab tests 520 passed (68.47s). Additional boundary review hardened receipt expiry during validation, delayed nonce creation, missing producer role, invalid configuration and lease loss; six additional cases, final 101 focused passed (0.09s). Final complete strict-warning suite **1,812 passed** (122.85s, exit 0). No failed test left unresolved; no model/network use by this prototype. Repository-wide Ruff, new-file format check, pip check and git diff check passed. Counts transcribed from executed terminal output.

Two independent module CLI replays are byte-identical; safe receipt retains full synthetic result and source fingerprints. The ordered scenario yields sample-age/receipt-age pairs (6,0), (6,0), (8,2) in fictional ticks; ten stopped cases preserve prior receipt count and reject further issue. Focused cases additionally cover stale sample vs stale receipt independently and inclusive/one-tick-over limits, replay/foreign identity/payload tamper, missing/partial/duplicate/unsafe proof, sequence gaps, cached measurements, clock rollback/epoch loss/unknown continuity, producer and parent restart, missing bounds and B interval invalidation.

Existing exposed evaluator seal independently reverified exactly (13 returned fields, 24 retained A2 views, 47 not-attempted cells); frozen requirements SHA unchanged. No existing executable, tracked corpus/config, frozen design, deployed admission or safety threshold changed. No production DB access/rehash claimed; the prototype itself has no storage path. No comparative execution, live monitor, SDK or LM Studio, generation or host setting change.

[Safe verification and replay receipt](2026-12-03_p16_readiness/SAFE_E3_OFFLINE_FRESHNESS_PROTOTYPE.json).

## Next integration prerequisites — not authorization

Before any separately authorized transport integration, define durable run/lease/session and boot/clock epoch identity, no-reuse challenge generation across restart, bounded exact framing and publication/receipt association, and qualified monotonic elapsed-time/rate/resolution/continuity including suspend and restart for both actual domains. Bind the real sensor collection to each challenge (oldest constituent, missing/unsafe status), enforce actual producer/parent deadlines and fail-closed watchdog cadence during transport, and establish failure/lease-loss propagation without assuming the synthetic shared object exists across processes. Test IPC failure, delayed or partial publication, stalled producer, missing watchdog, restart/replay and resource rejection using offline or separately authorized read-only transport qualification. Derive and prospectively approve any real policy interpretation against existing limits; this prototype neither replaces deployed checks nor changes thresholds.

Only after those prerequisites are independently established and owner-approved could the real monitor/parent control seam be considered. Exact structured HTTP sizing, continuous resource freshness, server termination and owned cleanup remain separate open gates; no comparative schedule, production route, B5/B6 or further live E3 authority. No repeat of the clock diagnosis.

**Successor evidence (2026-12-03):** [offline process-boundary qualification](2026-12-03_P16_E3_OFFLINE_PROCESS_BOUNDARY_QUALIFICATION.md) completes the local subprocess test contract only. Actual integration prerequisites and live hold remain.
