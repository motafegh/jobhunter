# 2026-11-30 — serving-count investigation and native backend evidence

**Status:** bounded technical observation, not comparative qualification. Base `e85550049d86b228d32ef881c4ea7d5a61a32282`; CI 46472793667 passed. [Prospective protocol and predispatch admission corrections](2026-11-30_P16_SERVING_OBSERVATION_PROTOCOL.md). Frozen E2.6 schedule, production data and model artifacts unchanged; no real source/reference inputs, comparative cells or authority promotion.

## Executed observations

The installed CLI reports the selected GGUF engine as llama.cpp-win-x86_64-nvidia-cuda12-avx2@2.83.0. Its documented [model-input log stream](https://lmstudio.ai/docs/cli/serve/log-stream) was tested with one bounded native subscription per attempt. `p16_windows_serving_observer.py` retains only input events matching the exact owned identifier, expected event type and fictional marker; unrelated content is discarded without publication. Global subscription scope is not an exclusive server filter. The observer retains at most three matching inputs, no output, and ends on the stop sentinel or deadline. No matching serving-input events were obtained; CLI subscription readiness proves a live child process, not that the desired events are observable. The observer's automated targeted backend snapshot also yielded no matching processes. Do not equate either absence with a runtime failure.

Two M0 predispatch admissions failed, first a stale one-time readiness marker, then Windows UNC file-replacement permission error. No run directory, load or generation created for either. Replaced only the unexecuted ID prospectively; append-only fsynced heartbeat uses the working shared-file mechanism. No threshold relaxation or bypass of a denied operation. All observer/monitor processes exited (one observer exited with the recorded permission failure).

The executed longer bilingual prompt is fictional and matched between M0/M1 plans, with existing JSON schema, temperature/seed, 512 output cap, 16384 context, 65% GPU offload and CPU KV cache. The parent reserves one generation and up to 16 SDK controls per run; each native CLI subscription recorded separately. No additional cancellation generation.

| Observation | M0 serving-m0-20261130-03 | M1 serving-m1-20261130-01 |
| --- | --- | --- |
| Parent status | stopped: host freshness/clock association | stopped: unsafe local resources during load |
| Parent generation reservations | 1 | 0 |
| Control reservations | 14 | 10 |
| Accepted parent results | catalog through tokenize | catalog and empty inventories |
| Late child result | exact HTTP request completed, schema-valid green | exact owned load completed |
| SDK input tokens | 178 | not attempted |
| HTTP input tokens | 179 | not attempted |
| Completion / reasoning tokens | 233 / 212 | not attempted |
| Native host samples | 133 | 77 |
| Parent resource samples | 50 | 20 |
| Max parent monotonic gap | 1.131s | 0.994s |
| Minimum free VRAM observed | 4162 MiB | 2916 MiB |

Original receipts remain stopped/unknown outcome. Late child result-09 and response bytes verify M0's terminal HTTP answer and usage after parent stop; preserve it as secondary evidence, not admitted success or evidence of supervisor-compliant execution. The parent final sample failed the cadence requirement; WSL/native wall timestamp association changed (last observed differences -0.503 and +0.852s). Recorded healthy samples do not imply the rejected sample was healthy. M1 late result-04 confirms returned owned load identifier, not complete model/context qualification. The specific rejected local reading was not retained by the old sampler. Do not attribute failure to insufficient VRAM or a specific sensor without evidence. Neither parent performed owned unload. Separate bounded read-only inventories observed each retained instance and later absence; final M1 inventory empty, no proof of the cause or server-wide idle. No manual unload, no retry after physical dispatch. Final observer and host monitor processes exited.

Gemma's SDK/HTTP difference of +1 now occurs at 41/42 twice and 178/179 once, with valid longer output despite supervisor stop. MiMo previously matched 38/38; longer M1 HTTP was not attempted. The exact serving string and cause remain unknown. Do not assume a universal +1, label SDK counts exact, or compare the longer model quality asymmetrically. Stop pursuing this unproductive CLI route without new evidence that it can see the exact owned runtime. The next context-admission decision should use a documented direct runtime tokenization path if available, or a separately versioned prospective conservative bounded admission design (measured model/request-family margin, hard context/output limits, actual usage cross-check, stop on overflow/unknown, unchanged frozen evaluation denominators). A margin is not a proof of exact count, and this record does not amend the frozen requirements or enable comparative inference.

## Actual backend process identity

Native Windows process listing while the M1 instance remained loaded identified PID 26640, llama-server.exe at the selected CUDA12 AVX2 2.83.0 backend directory. StartTime epoch milliseconds 1796063738778, within the observed load period (not a cryptographic mapping of model instance to process). Native module enumeration observed the backend's llama-server.exe, llama-server-impl.dll, llama-common.dll, mtmd.dll, llama.dll, ggml-base.dll, ggml_llamacpp.dll, ggml-cpu.dll, ggml-cuda.dll and supporting runtimes. Four on-disk hashes captured directly:

- llama-server.exe: 949787bcefd8f358b0e251e59d2f81b13d4f10220f416e804acda2526e58ade6
- llama-server-impl.dll: bf52eb2accde6fcd57bce2451b16571320b9e62683a5c2c3fc3a13ba0792204e
- llama.dll: daf25ea66c0fcb39bcf6e25a6d582c737a1087caf45b96f403443f4c5a1efab3
- ggml-cuda.dll: c5b6187b3afe4aa39efc0adfdc662c99211fae760ee3c29328cea15446cd4b1e

This is stronger actual loaded-backend path/module evidence than a selected runtime setting or idle application version; the observed instance and process are temporally associated, not independently attested loaded memory bytes. Do not claim this establishes the backend identity for every prior or future generation. Capture equivalent evidence at actual qualification. No backend installation or configuration change.

## Concrete diagnostic repair and verification

`resource_failures` separates specific missing/unsafe GPU/WSL/OOM/thermal/swap/deadline reasons and records the rejected sample, including measurements, without loosening the previous caps; unknown swap is explicit. Host-observation errors likewise retain local/safety observations and the rejection reason. This corrects the missing failure detail discovered during M1. Tested after the actual stopped probes, not re-exercised live. The precise executed scripts are retained privately in each run and hashed against their plans. The serving route is limited to the two already consumed identifiers, not a general retry mechanism.

14 additional tests: explicit serving run IDs, single-generation budget/long prompt, observer input filtering, fresh/partial/stale heartbeat and specific resource-rejection causes. 451 focused tests passed with warnings as errors (56.01s). Ruff/diff and protected corpus/database/freeze checks passed; previous CI passed. [Safe verification receipt](2026-11-30_p16_readiness/SAFE_E3_SERVING_OBSERVATION.json). Full local suite not rerun.

**Next execution decision:** avoid another generic synthetic observer sweep. Complete independent reference adjudication and evaluator seal while selecting a justified, minimally amended context-admission/timeout policy. HTTP timeout termination remains separate from the SDK userStopped evidence; no claim of actual HTTP cancellation here. Resolve the specific sensor rejection on the next admitted runtime operation rather than hiding it. Actual primary model synthetic generation and SDK cancellation already demonstrated; master 26/45 and E3.1 still open.
