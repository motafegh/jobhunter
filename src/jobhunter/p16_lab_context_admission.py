"""Proposed conservative admission, NOT exact fit or live authorization."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from jobhunter.p16_lab import digest


@dataclass(frozen=True)
class ConservativeReservation:
    body_sha256: str
    instance: str
    model: str
    artifact_sha256: str
    runtime_sha256: str
    template_sha256: str
    rendered_prompt_sha256: str
    lease_id: str
    sdk_input_tokens: int
    reserved_input_tokens: int
    output_tokens: int
    context_tokens: int = 16384
    authority: str = "proposal_only_not_exact_fit"


def propose_reservation(
    body: bytes,
    *,
    instance: str,
    model: str,
    artifact_sha256: str,
    runtime_sha256: str,
    template_sha256: str,
    rendered_prompt_sha256: str,
    lease_id: str,
    sdk_input_tokens: int,
) -> ConservativeReservation:
    """Reserve an empirical safety margin, not a proved upper bound.

    The caller must establish the actual rendered prompt and runtime identities.
    No dispatch, permission, or server overflow guarantee is created here.
    """
    identities = (artifact_sha256, runtime_sha256, template_sha256, rendered_prompt_sha256)
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in identities):
        raise ValueError("identity evidence missing")
    if not all(isinstance(v, str) and v for v in (instance, model, lease_id)):
        raise ValueError("instance binding missing")
    if type(sdk_input_tokens) is not int or sdk_input_tokens <= 0:
        raise ValueError("invalid measured token count")
    request = json.loads(body)
    allowed = {
        "model",
        "messages",
        "response_format",
        "stream",
        "temperature",
        "max_tokens",
        "seed",
    }
    if not isinstance(request, dict) or set(request) - allowed:
        raise ValueError("unsupported request shape")
    if request.get("model") != instance or request.get("stream", False) is not False:
        raise ValueError("instance or streaming mismatch")
    messages = request.get("messages")
    if (
        not isinstance(messages, list)
        or not messages
        or any(
            not isinstance(m, dict)
            or set(m) != {"role", "content"}
            or m["role"] not in {"system", "user", "assistant"}
            or not isinstance(m["content"], str)
            for m in messages
        )
    ):
        raise ValueError("unsupported messages")
    fmt = request.get("response_format")
    if not isinstance(fmt, dict) or fmt.get("type") != "json_schema":
        raise ValueError("structured response required")
    output = request.get("max_tokens")
    if type(output) is not int or not 1 <= output <= 8192:
        raise ValueError("output cap invalid")
    reserve = sdk_input_tokens + max(1024, (sdk_input_tokens + 9) // 10)
    if reserve + output > 16384:
        raise ValueError("conservative capacity exceeded")
    return ConservativeReservation(
        digest(body),
        instance,
        model,
        artifact_sha256,
        runtime_sha256,
        template_sha256,
        rendered_prompt_sha256,
        lease_id,
        sdk_input_tokens,
        reserve,
        output,
    )


def reconcile_usage(
    reservation: ConservativeReservation, body: bytes, response: dict | None
) -> str:
    """Return a diagnostic disposition; never assert idle or authorize a retry."""
    if reservation.body_sha256 != digest(body):
        return "quarantine_request_identity_stop"
    if not isinstance(response, dict):
        return "unknown_terminal_stop"
    choices = response.get("choices")
    if (
        response.get("model") != reservation.instance
        or not isinstance(choices, list)
        or len(choices) != 1
        or not isinstance(choices[0], dict)
        or choices[0].get("finish_reason") not in {"stop", "length"}
    ):
        return "unknown_terminal_stop"
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return "unknown_usage_stop"
    p, c, t = (usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
    if any(type(n) is not int or n < 0 for n in (p, c, t)):
        return "unknown_usage_stop"
    if (
        not reservation.sdk_input_tokens <= p <= reservation.reserved_input_tokens
        or c > reservation.output_tokens
        or t != p + c
        or t > reservation.context_tokens
    ):
        return "quarantine_capacity_stop"
    return "observed_within_reservation_not_idle_proof"
