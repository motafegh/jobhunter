# 2026-12-03 — parent-owned adapter transport and exchange evidence

**Status:** E3.1 parent/child physical-request boundary implemented and verified with mock transport; live transport and E3.4 executable seal remain open. Base `867001c1c249d4da0675e11d7156be820e04ba8d`; prior CI [46492761477](https://github.com/motafegh/jobhunter/actions/runs/46492761477) passed. Continues [reference/evaluator and delivery closure](2026-11-30_P16_EVOLUTION_E3_REFERENCE_EVALUATOR_AND_DELIVERY.md), not a new experiment or architecture arm. Zero new actual model/control requests, model load, source acquisition, translation, comparative cells or production writes.

## Implementation and authority

| Component | New behavior | Boundary |
| --- | --- | --- |
| `p16_lab_broker.rehearse_broker` | Parent owns separate OfflineRun, request admission, exact model role/cell and independent budget, physical MockTransport and journal. Launch audited adapter in isolated Python subprocess, pass only exact framed method/URL/body/hash over stdin/stdout, independently revalidate route, sequence, digest, body limits and generation fit/reservations before mock dispatch. | No real HTTP transport, no live token/resource proof. Fixtures only, or pinned retained case/cell; not actual ordered schedule. Child cannot access real network through approved path. Trusted Python audit hook, not OS sandbox. |
| `Pipe` and `child_transport` | Bounded nonblocking parent read/write with one absolute deadline, 4 MiB frame and 2 MiB raw body caps, strict JSON duplicate-key/nonfinite rejection, exact response/body digest and sequence association. On failed/expired protocol kill/reap child, sticky stop, no auto retry. | Only mock JSON content-type reconstructed, no claim of preserving arbitrary HTTP headers/TLS/framing. Parent fixture handler synchronous, bounded authored computation; real HTTP call supervision, resource monitoring throughout requests and server cancellation not yet attached. Child deadline is not HTTP/server termination evidence. |
| `p16_lab_provider_worker` | Existing actual A0 V30 service/Instructor and A1 repaired provider, A2 compact execution all use existing guarded mock seam; broker mode forwards rather than dispatching locally. Retained M0 replies independently fetched by parent and matched by child; no challenger replay attribution. Preserve original standalone mode and reusable candidate/receipt verification. | Existing child budget also active, parent reservations independent. Two journals describe the same mock exchanges, not two physical requests. No live authority from mock success. |
| `OfflineGuard` | Add request-body SHA-256 for control reservations and response-body SHA-256 for all readable results. Generation body identity unchanged. | Exact body bytes, not attested transport or loaded runtime. Older receipts retained. |
| `verify_broker_result` | Parent persists each exact prepared body and response in private files, records reservation/result/preparation/publication ordering; compares parent and child reservation records and result hashes, exact file bytes, manifest/receipt hashes, child candidate verification, storage identity and stopped state. Hash-bound broker_verified event before seal; independent readback refuses altered payload or report. | Trusted filesystem/code, not adversarial attestation. Unverified or timed-out child has no admitted combined candidate. Candidate quality/accepted authority not established. |

## Executed evidence

Nine verified final separate parent/adapter runs and one controlled post-response deadline under `data/local-acceptance/p16-evolution-e3/e31-broker-*-final`. Same frozen schedule and limits, each run independent.

| Scenario | Parent generation/control | Outcome |
| --- | ---: | --- |
| A0 synthetic | 1/1 | Fresh pending artifact; previous accepted fixture retained |
| A1 synthetic | 1/1 | Pending candidate |
| A2 whole | 1/1 | Qualified partial |
| Nested incumbent retries | 4/4 | Completed; all nested requests parent-accounted |
| A2 malformed | 1/1 | Verified adapter rejection, source-only |
| D3 M0 A0 L0 | 2/1 | Verified retained failure; exact fresh failed attempt, no artifact |
| D3 M0 A1 L0 | 2/1 | Pending candidate recovered from matching retained responses |
| D3 M0 A2 L3 | 1/1 | Authored mock bilingual partial delivery |
| R1 challenger A2 L0 | 1/1 | Authored mock, M1 synthetic role |
| Stall after mock generation response | 1/1 | Parent deadline, child killed/reaped; parent known mock exchange, no child terminal receipt or verified candidate |

15 parent generation, 13 control reservations across the ten rehearsals. Seven verified completions, two verified adapter rejections, one deadline. No outstanding parent reservation, no real dispatch, no server-idle claim. The child stall occurs after parent returns the mock generation response, not during real inference. A0/A1 retained failures and A1 recovery are not new model generation or comparative results.

## Next technical decision, based on actual prepared request shapes

Parent-recorded generation bodies from actual adapter paths use OpenAI-compatible JSON schema response_format, model, max_tokens, temperature, seed and messages (A2 additionally explicit stream=false). A0/A1 inherited correction requests include assistant/user history (system,user,assistant,user); initial and tested A2 requests use system,user. The safe receipt inventories these shapes with hashes/counts, no source/prompt/response text. Qualify the actual request families, including reasks, rather than a single unrelated short synthetic prompt. The previous proposed conservative reservation remains proposal-only; no universal Gemma +1 correction, no inferred exact fit. Do not send retained job/source/reference material until applicable preflight and source-inference seals pass.

Next connect the parent-owned request seam to the **already measured owned-runtime/host-monitor implementation**, using a separately guarded real transport path, exact runtime/instance/lease identity, actual measured fit or a prospective versioned conservative admission amendment with qualified overflow behavior, and monitored terminal/idle/cleanup handling. Parent request allowance must cover every control operation and every nested generation, with no silent retry. Preserve actual SDK cancellation evidence separately from HTTP timeout cancellation; stop and withhold when terminal/usage/idle unverified. Connect actual receipt-bound review intake and seal the executable manifest before E3.4. No further generic offline architecture or observer sweep. E3.1 and E3.4–6 still open; E3.2/3 completed isolated; master 28/45. Frozen rubric/schedule/caps unchanged; no B5/B6 authority.

## Verification

18 new broker tests; full regression 1,698 tests with warnings as errors (124.74s), repository-wide Ruff, pip check and diff passed. Existing exposed evaluator seal reverified unchanged (24 A2 qualified partial views, 47 not-attempted cells; exact implementation/reference hashes and review order). Frozen requirements/design/governance and protected production corpus/database reconciliation passed. [Safe verification receipt](2026-12-03_p16_readiness/SAFE_E3_PARENT_BROKER_VERIFICATION.json).
