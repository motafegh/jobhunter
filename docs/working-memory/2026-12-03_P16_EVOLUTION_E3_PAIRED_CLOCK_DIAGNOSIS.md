# 2026-12-03 — final bounded paired-clock monitor diagnosis

**Status:** current clock-domain discrepancy independently observed; explains the magnitude and trend of the monitor association gap, without establishing an OS-level root cause or future safety. Base `16949c872fdf20ae46db4e67e44ca2518b7ca707`; exact-commit CI 47143790605 passed (owner confirmed). Continues [freshness diagnosis](2026-12-03_P16_EVOLUTION_E3_MONITOR_FRESHNESS_DIAGNOSIS.md); its two private trace hashes match. No clock changes, thresholds/gates changed, SDK/LM Studio calls, model changes, generation, comparative cells or production changes.

## Single capture and measurement method

Private run paired-clock-20261203-01, six-second existing native monitor, one WSL observer and native read-only clock responder. Both processes exited 0; 24 native samples, 24 publication records and all 24 sequences observed. No repeat. The existing monitor source was unchanged. Private instrumentation delegates file writes and fsync to the actual functions, recording Windows wall and monotonic clocks immediately before write and before/after fsync. WSL records before/after complete stable reads and previous stable read; first observation is not inferred from mtime.

Independently, WSL timestamps before writing a unique request; Windows reads that request, timestamps, then writes its response; WSL timestamps after reading the response. For each causal exchange, offset WSL minus Windows is bracketed by WSL-before minus native and WSL-after minus native; no symmetric-latency assumption. Monotonic round-trip duration bounds the exchange latency, not either individual direction. These are event-local brackets subject to wall-clock continuity and clock precision. The initial handshake took 7.206861s including startup and is too wide for precise offset (-2.281194 to +4.925666s); retained, not pooled into short pairs.

## Observations

| Quantity | Observed |
| --- | --- |
| Short clock pairs | 21 |
| Short round-trip duration | 23.332–34.208ms |
| First short offset (WSL minus Windows) | +4.854294 to +4.878557s |
| Last short offset | +4.340138 to +4.364447s |
| Monitor mtime minus native sample time | +4.409525 to +4.886220s |
| Native write through fsync, monotonic | 0–15ms measured |
| WSL stable-read poll gap (where previous stable read exists) | 20.237–32.731ms |
| Nearest short reference distance in native wall time | 0–149.797ms |
| Mtime gap minus nearby clock bracket (envelope) | -28.705 to +31.926ms |
| Write to first stable observation, nearby-clock estimate envelope | -20.832 to +48.809ms |
| Fsync return to first stable observation, nearby-clock estimate envelope | -24.950 to +41.302ms |

The offset decreases about half a second over the capture. Short pair WSL wall vs monotonic elapsed difference is at most 0.514 microseconds measured; this does not verify Windows clock behavior between observations. Native duration zero means below measurement resolution, not instantaneous disk persistence. The nearest-reference estimates are conditional on offset not moving substantially between nearby clock and sample events, not rigorous per-sample latency bounds. Negative endpoints express uncertainty, not negative physical transit; file visibility can also precede fsync return. First stable read is an observation bound, not an exact arrival timestamp. No individual one-way network/filesystem latency established.

## Interpretation and stop

The independent clock brackets establish a multi-second WSL-ahead-of-Windows relationship during this capture, of the same magnitude and changing trend as the association gap. The nearby-reference residuals are tens of milliseconds rather than seconds. In particular two samples have the same reported native wall timestamp as a short clock reference (not proof of physical simultaneity): their mtime gaps lie within the respective offset brackets. This supports clock-domain mismatch as the dominant explanation for the present rejection; sample delivery alone is not needed to explain the multi-second gap. It does not identify which clock is correct, why the relationship changes, exclude every timestamp/delivery effect, reconstruct the original stopped attempt, or qualify future monitoring. No independent absolute UTC reference or rigorous offset bound between all pairs.

Recommend **hold live E3** pending a separately authorized clock/freshness engineering decision and verification. Do not repeat this monitor-only capture. Exact sizing, continuous resource freshness, server termination and cleanup gates remain distinct and unresolved; E3.1 open, master 28/45. No runtime retry or fix in this increment.

[Sanitized machine-readable evidence](2026-12-03_p16_readiness/SAFE_E3_PAIRED_CLOCK_DIAGNOSIS.json) contains aggregate intervals and hashes of private capture scripts and traces; raw host data stays local.
