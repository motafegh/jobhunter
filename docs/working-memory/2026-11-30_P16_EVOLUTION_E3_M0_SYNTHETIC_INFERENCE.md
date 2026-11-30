# 2026-11-30 — actual M0 structured inference and SDK cancellation

**Status:** bounded technical probes executed, partial qualification, not comparative inference. Base `09710f59f3d8d3ecdfe8b7f8f2ee3f05a7f295f0`; CI 46427833614 passed. Continues [owned M0 load](2026-11-30_P16_EVOLUTION_E3_M0_OWNED_LOAD_AND_HOST_MONITOR.md). Prospective [initial protocol](2026-11-30_P16_M0_SYNTHETIC_PROBE_PROTOCOL.md) and [corrective revision](2026-11-30_P16_M0_SYNTHETIC_PROBE_REV2.md) preserved. Frozen 47-cell E2.6 protocol unchanged; no real source/reference inputs, production data changes or candidate promotion.

## Actual execution

Extended the existing parent-owned technical supervisor, with fixed synthetic HTTP and SDK prediction routes, exact model/endpoint/request checks, parent operation reservations, bounded response size, no proxy/redirect/retry, and native host/WSL/GPU monitoring. The actual HTTP route uses the SDK-measured synthetic chat, a one-field JSON schema, temperature zero, seed 17 and the returned owned identifier. The SDK cancellation channel asks for a long number list, cap 512, and sends one cancel on first streamed fragment. Rev2 validates and retains the actual channel creation selector, rather than confusing the returned LlmInfo descriptor with LlmInstanceInfo. Private evidence retains exact HTTP request/response, SDK request/cancel result where available, journals, plan and receipts. Technical budget separate from frozen experiment: 17 controls, two prediction reservations and four TCP connections per probe.

| Observation | Initial | Corrective |
| --- | ---: | ---: |
| Run ID | structured-m0-20261130-01 | structured-m0-20261130-02 |
| Requested HTTP output cap | 128 | 512 |
| SDK prompt tokens | 41 | 41 |
| HTTP prompt tokens | 42 | 42 |
| HTTP completion tokens | 128 | 160 |
| Reported reasoning tokens | 125 | 139 |
| Schema / correct answer | invalid / no answer | valid / green |
| Finish reason | length | stop |
| SDK cancel message | sent | sent |
| SDK terminal cancellation | unretained, receipt error | userStopped, exact selector / matching returned model |
| Cancelled prediction token usage | unknown | unknown |
| Owned instance cleanup | not established by original receipt | explicit unload / empty final LLM inventory |
| Actual prediction reservations | 2 | 2 |
| Controls reserved | 15 | 17 |
| Elapsed | 15.91s | 16.99s |
| Minimum free VRAM | 4155 MiB | 4032 MiB |

Initial cancellation receipt accessed nonexistent `LlmInfo.identifier` after stream.result(); the message was sent but terminal stats were not persisted. The parent stopped without blind unload. Separate bounded read-only discoveries observed the prior owned instance then an empty LLM inventory; no mutation or generation in discovery, and the next run independently verified empty LLM/embedding inventories. Do not equate absence with proof of previous cancellation or prove TTL causation. Corrective probe returned actual server success with stopReason userStopped ~0.00154s after the explicit cancellation call returned, then successfully unloaded its instance and verified absence. The SDK returned no predictedTokensCount or other usage on this cancelled result. This establishes server-reported terminal cancellation for this SDK channel, not independent HTTP timeout cancellation, server-wide idle or measured cancellation cost. Original corrective receipt marks full cancellation gate false (unknown usage) and overall stopped. Preserve it; derive separate terminal and usage states without rewriting the receipt.

Both SDK formatted prompts and token IDs match, despite explicit omitBosToken=false in corrective run. HTTP count remains 42 vs SDK 41. Read-only embedded GGUF header: BOS id 2, EOS id 106, add_bos_token false, embedded template SHA matches frozen 55572b8d3c8342044e25874c73fe5234b661fa0a57a57f6ef75b58e03d7d959a and mentions bos_token. These are clues, not proof that HTTP adds one BOS or that a fixed +1 applies elsewhere. Do not promote SDK measurement to exact fit or silently change the original protocol. First output cap exhausted in reasoning, second correctly answered with unchanged reasoning behavior; not a comparative accuracy or efficiency result. Do not compare stochastic runs as causal proof of the effect of output cap beyond observed termination.

## Resource observations and post-probe changes

40 parent resource samples each; native host samples 99 and 107; both monitor processes exited normally. All recorded samples: zero thermal flags, WSL OOM delta or swap growth, no Windows resource-exhaustion event change. Maximum supervisor wall-clock sample gaps 1.205s and 1.224s exceeded the 1s target, with corrective gap spanning cleanup. No claim of continuous one-second compliance. After the runs, separate server-reported cancellation and known usage accounting in code, add monotonic cadence check and continue resource sampling during cleanup (degraded monitoring must not block an already-owned cleanup), refuse further structured IDs absent a new protocol. These are tested changes, not re-executed live; exact corrective executed script is retained privately with plan hash. Initial executed script digest retained in its plan; no full source snapshot for that revision. Existing generic adapter and production provider are not converted into this synthetic route. Cooperative lease and trusted Python, not OS-level exclusivity. Unknown generation and timeout remain fail-closed.

13 new automated controls; 436 focused tests with warnings as errors (58.21s), Ruff/diff passed. Prior CI passed; full local suite not run. Protected corpus/database/freeze unchanged. [Safe verification record](2026-11-30_p16_readiness/SAFE_E3_M0_SYNTHETIC_INFERENCE.json).

## Next concrete work

1. Qualify M1's actual owned load, tokenizer and fixed structured generation on comparable context/resource settings, using a distinct prospectively bounded protocol. Check active backend identity. Do not assume model quality or M2 fallback.
2. Resolve serving tokenization with exact request-bound evidence, not a hardcoded +1. Compare SDK token IDs and server usage across predeclared synthetic request shapes and serving/template configurations; if exact predispatch measurement is unavailable, explicitly assess a conservative context-admission amendment with measured envelope and hard overflow guards rather than labeling an estimate exact. Preserve original denominator and budget; no real source inference before applicable seals.
3. Exercise HTTP timeout/termination separately from SDK cancellation; use terminal evidence and keep unknown usage unknown, account reserved upper bounds separately. Recheck one-second monitor during actual prediction and cleanup. Reference/scorer adjudication proceeds independently.

Master 26/45; E3.1 still open. No real comparative cells or B5/B6 authority.
