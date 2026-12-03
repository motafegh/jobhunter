# 2026-12-03 — control-only parent broker and runtime preflight

**Status:** bounded control seam implemented, offline verified; actual control dispatch blocked before reservation. Base `0746fd0001ed22535fc06a803fc193763c7439b4`. Continues the [parent broker record](2026-12-03_P16_EVOLUTION_E3_PARENT_BROKER.md). No generation, model mutation, source inference, comparative cell or production routing change.

## Prior read-only preflight (same base)

Direct WSL GET /v1/models succeeded with curl --noproxy '*', exit 0; initial ordinary curl exited 52 (empty reply), cause unknown. Gemma E4B and MiMo 9B present in catalog, not proof of loaded instances. WSL PowerShell command rejected by remote validator; separate authorized native Windows controller used. Windows read-only import of existing monitor functions succeeded from WSL share: physical total 68,430,585,856 bytes; available 50,925,723,648; available commit 74,648,563,712; latest resource-exhaustion event record 0. Point-in-time observations only.

Five actual adapter broker mock tests passed (13 deselected, 6.67s, warnings as errors): A0, A1, A2, nested corrections and malformed A2; eight generation and eight control mock reservations, exact exchange verification and tamper rejection. No physical generation. Prior preflight observations are transcribed from executed tool output, not newly rerun or independently signed receipts.

## BOS evidence and limits

Retained [M0 receipts](2026-11-30_p16_readiness/SAFE_E3_M0_SYNTHETIC_INFERENCE.json) show identical SDK 41-token ID hashes and HTTP 42 twice; [serving receipt](2026-11-30_p16_readiness/SAFE_E3_SERVING_OBSERVATION.json) shows late 178/179 after supervisor stop. M1 38/38. UpgradePilot [native R6 record](https://github.com/motafegh/UpgradePilot/blob/a82bb0eb9d09169e05b1e482983ab4515fb3c1f7/working-memory/2026-10-16_2247_investigator-deployment-and-model-interface-qualification_lbd-cycle.md#r6-live-diagnosis-and-native-mode-follow-up-decision) verifies explicit <bos>/id2 representation and native count correspondence despite small-Gemma add_bos=false. Candidate explanation only: structured HTTP serving token sequence not established; no +1 fudge, admission change or stopped receipt reinterpretation.

## Implementation and offline verification

`OwnedControlBroker` in p16_lab_broker admits only exact ordered frames for catalog, inventory and embeddings, no selector, no generation/mutation/instance operations, sticky stop on invalid frame or supervisor failure. The owned probe's new broker-controls-* mode runs this parent dispatch seam over its existing monitored invoke closure, SDK worker, RPC allowlist, exclusive lease and reservation journal. Separate fixed cap nine controls (three per namespace), three TCP connections, 25s operation wall bound; generation cap zero. Existing legacy probe and adapter mock behavior retained. No HTTP-to-SDK response synthesis, adapter child live network path, real generation or ownership grant. Instance-bound info/config/template/tokenize remain withheld even for the nominal identifier because no model is acquired. This is a fixed diagnostic parent SDK control seam, not a fully connected adapter HTTP transport.

13 new tests: ordered mock dispatch and nine-control accounting; ten forbidden frames including generation, load/unload, foreign selector, wrong order and bool ordinal; sticky timeout; actual supervisor run with synthetic worker/resources verifies durable reservation before each worker command and zero generation/mutations. 74 focused tests passed with warnings as errors (17.00s), repository-wide Ruff and git diff check passed. Full suite not rerun.

## Bounded actual attempt

`broker-controls-20261203-01`: SDK executable available, frozen plan and weight stat identity match; native monitor collected 22 samples, exit 0. Parent refused initial and final samples with “host sample stale or clock association uncertain”; zero accepted samples, zero control reservations, no SDK worker launched, zero generation/mutations, unknown_outcome=false. Stop sentinel written, parent lease released. No retry, threshold adjustment or assumption of specific clock root cause. Cleanup not exercised; no model loaded/unloaded by this run. No server-idle assertion. Private raw records remain under ignored local acceptance; safe scalar receipt binds their SHA-256 values.

[Safe evidence receipt](2026-12-03_p16_readiness/SAFE_E3_BROKER_CONTROLS_PREFLIGHT.json). Existing exact sizing, continuous resource freshness, server termination and owned cleanup gates remain separate and open. Resolve host freshness/clock association with bounded read-only observation before actual SDK controls; then qualify request-bound rendering/measurement and terminal/cleanup behavior under an explicit prospective protocol. No comparative execution authorization. E3.1 and E3.4–6 open; E3.2/3 isolated closure unchanged; master 28/45.
