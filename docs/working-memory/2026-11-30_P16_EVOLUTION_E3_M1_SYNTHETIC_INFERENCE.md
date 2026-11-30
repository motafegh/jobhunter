# 2026-11-30 — actual M1 synthetic structured inference qualification

**Status:** bounded primary challenger technical probe completed; full qualification remains partial. Base `ead0d98fefe3c61d7e77a1757fdc502b97753f4f`; CI 46470350175 passed. Continues [M0 synthetic inference](2026-11-30_P16_EVOLUTION_E3_M0_SYNTHETIC_INFERENCE.md). [Prospective M1 protocol](2026-11-30_P16_M1_SYNTHETIC_PROBE_PROTOCOL.md) unchanged. No real job/source/reference inputs or actual frozen comparative cells, no production data or routing changes.

## Execution

Reuse `scripts/p16_owned_model_probe.py`: admit one explicit M1 run ID, bind its exact frozen artifact and freshly rehashed file identity plus existing scoped local-use review. Reject further structured IDs; no automatic retry/fallback. Same fictional bilingual prompt, JSON schema, HTTP temperature zero/seed 17/output cap 512, SDK omitBosToken=false, cancellation prompt/cap, 16384 context, 65% GPU ratio, strict VRAM cap, CPU KV cache as M0 corrective probe. Actual runtime reports flashAttention=true. Catalog and returned owned instance path/key/size/context matched; both initial LLM/embedding inventories empty. Parent reserved 17 controls and two generations, actual four TCP connections. All 12 operations completed; exact owned prediction selector and returned model descriptor matched. Fresh M1 SHA-256 db6b5e7b5d25525da87f4a3899555215693e8cf4ab1be9fff90ea5dee4ba957d, 6,202,021,408 bytes; file identity stable at start/end. No claim of independent loaded-byte attestation or expanded rights.

| Measurement | M0 corrective, prior receipt | M1, current receipt |
| --- | ---: | ---: |
| SDK input tokens | 41 | 38 |
| HTTP input tokens | 42 | 38 |
| HTTP completion tokens | 160 | 8 |
| Reported reasoning tokens | 139 | 0 |
| Schema / correct answer | valid / green | valid / green |
| Finish reason | stop | stop |
| Total probe duration | 16.99s | 12.04s |
| Minimum free VRAM | 4032 MiB | 2840 MiB |
| SDK cancellation terminal | userStopped | userStopped |
| Cancelled usage | unknown | unknown |
| Owned unload / empty final inventory | verified | verified |

M1 HTTP operation took 1.527s from parent reservation to completion. The native template uses Qwen-style im_start/im_end markers and no explicit think marker on this synthetic prompt. Exactly matching 38 SDK/HTTP tokens for M1, contrasted with two 41/42 observations for M0, demonstrates that the discrepancy is not uniform across the tested models; it does not prove a specific BOS cause or exact context admission on arbitrary shapes. M1 consumed 95% fewer generated tokens than M0 corrective on this one task, under matched requested configuration; this is descriptive, not a replicated efficiency finding, a semantic-quality comparison, or a model selection decision. MiMo uses more GPU memory on this probe; no full-context peak test. Retain all observations.

Actual SDK cancel sent after first streamed fragment; terminal userStopped returned ~0.00150s after cancel call returned, exact selector and matching model. Missing cancelled prediction counts again. Current receipt correctly separates terminal true, usage gate false, full gate false; status stopped due to unknown usage, unknown_outcome false. Final unload completed and LLM inventory empty. No HTTP timeout proof, independently exclusive server access or server-wide idle proof.

## Monitoring and runtime identity

Previous post-probe cadence/cleanup monitoring changes actually exercised. 43 parent samples; max monotonic gap 0.4433s, no cleanup degradation. 91 native Windows samples, max native gap 0.2986s, max host arrival age 0.2468s. Minimum Windows available 39,604,039,680 bytes, WSL MemAvailable 50,918,796 KiB, GPU free 2840 MiB; maximum measured GPU temperature 51.2 C. Zero thermal throttling, WSL OOM-kill delta, swap growth or Windows resource-exhaustion event change. Native monitor exited normally. One-second cadence satisfied for this run, not universally guaranteed.

Native Windows read-only process listing after cleanup identified six LM Studio processes with the same executable D:\\LM Studio\\LM Studio.exe. File version 0.4.28+2, product version 0.4.28.0, 210,352,824 bytes, SHA-256 5718c192282b3af8f22147e22451d71cc6d3a510e49e14215d25e8ad1ddea8aa. This establishes observed app process path and on-disk executable identity after probe, not the exact inference backend binary loaded during generation. No backend claim from idle process listing.

## Serving-count follow-through

Official [Python tokenizer](https://lmstudio.ai/docs/python/tokenization) and [REST API overview](https://lmstudio.ai/docs/developer/rest) do not establish an exact predispatch count for our specific HTTP JSON-schema request. [CLI log stream](https://lmstudio.ai/docs/cli/serve/log-stream) documents inspection of actual serving strings and stats; investigate bounded, owned synthetic-only capture rather than inventing a fixed token correction. Predeclare varied short/long, bilingual and structured shapes for both primary models, account actual observation operations, capture actual serving strings and any tokenization metadata, compare SDK strings/IDs and usage. Avoid collecting unrelated user logs; stop if scope cannot be isolated. Capture active backend process/file identity while owned model is loaded. Treat effective string equality as insufficient for exact BOS/special-token policy unless count evidence supports it. If exact serving predispatch count remains unavailable, propose a minimal prospective conservative admission amendment with measured envelope, explicit uncertainty and overflow stop, not an exact-fit claim. SDK cancellation is documented to return userStopped; HTTP disconnect/timeout needs separate terminal evidence. Do not silently substitute SDK generation for the frozen HTTP path.

## Verification

One new role-admission control; 437 focused regression tests with warnings as errors (56.19s), Ruff/diff passed. Protected frozen requirements, corpus/database reconciliation and prior CI passed. [Safe receipt](2026-11-30_p16_readiness/SAFE_E3_M1_SYNTHETIC_INFERENCE.json). Full local suite not rerun. No new generic offline architecture milestone. Both primary models now demonstrate actual load, structured answer and server-reported SDK cancellation; neither fully qualifies for the frozen experiment. Next concrete work: serving prompt/count observation, HTTP timeout termination and active backend identity, while reference adjudication/evaluator seal progresses independently. Master 26/45; E3.1 still open.
