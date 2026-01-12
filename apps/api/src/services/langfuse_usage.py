import os
import asyncio
from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class LangfuseTotals:
    input_tokens: int
    output_tokens: int
    cost_usd: float


def _is_langfuse_configured() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def _create_langfuse_client():
    """Create a Langfuse client with API access.

    We intentionally create a new client instance here instead of relying on the
    tracing singleton because we need `.api.*` endpoints for usage/cost sync.
    """
    from langfuse import Langfuse

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    base_url = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    return Langfuse(public_key=public_key, secret_key=secret_key, host=base_url)


def _as_int(value: Any) -> int:
    try:
        if value is None:
            return 0
        return int(value)
    except Exception:
        return 0


def _as_float(value: Any) -> float:
    try:
        if value is None:
            return 0.0
        return float(value)
    except Exception:
        return 0.0


def _extract_usage_tokens(usage_details: Any) -> Tuple[int, int]:
    """Best-effort extraction of (input_tokens, output_tokens) from Langfuse usageDetails."""
    if not isinstance(usage_details, dict):
        return 0, 0

    # Common shapes we see across providers/SDKs.
    for in_key, out_key in [
        ("input", "output"),
        ("promptTokens", "completionTokens"),
        ("input_tokens", "output_tokens"),
        ("prompt_tokens", "completion_tokens"),
    ]:
        if in_key in usage_details or out_key in usage_details:
            return _as_int(usage_details.get(in_key)), _as_int(usage_details.get(out_key))

    return 0, 0


def fetch_trace_totals(trace_id: str, *, max_pages: int = 50) -> Optional[LangfuseTotals]:
    """Fetch authoritative token usage + total cost for a Langfuse trace.

    Uses the Observations v2 endpoint with `fields="usage"` and sums only observations
    that carry usage/cost fields.

    Returns None if Langfuse is not configured.
    """
    if not trace_id:
        return None
    if not _is_langfuse_configured():
        return None

    lf = _create_langfuse_client()

    # If `.api` is missing, Langfuse likely initialized in a disabled state.
    api = getattr(lf, "api", None)
    if api is None:
        return None

    cursor: Optional[str] = None
    total_in = 0
    total_out = 0
    total_cost = 0.0

    for _ in range(max_pages):
        resp = api.observations_v_2.get_many(
            trace_id=trace_id,
            fields="core,usage",
            limit=1000,
            cursor=cursor,
        )

        data = getattr(resp, "data", None) or []
        meta = getattr(resp, "meta", None)

        for obs in data:
            if not isinstance(obs, dict):
                continue

            usage_details = obs.get("usageDetails")
            in_tok, out_tok = _extract_usage_tokens(usage_details)
            total_in += in_tok
            total_out += out_tok

            # Prefer the observation-level totalCost if present.
            if "totalCost" in obs:
                total_cost += _as_float(obs.get("totalCost"))

        cursor = getattr(meta, "cursor", None) if meta is not None else None
        if not cursor:
            break

    return LangfuseTotals(input_tokens=total_in, output_tokens=total_out, cost_usd=total_cost)


async def fetch_trace_totals_with_retry(
    trace_id: str,
    *,
    attempts: int = 3,
    base_delay_s: float = 0.5,
) -> Optional[LangfuseTotals]:
    """Retry wrapper to handle eventual consistency between trace flush and API availability."""
    if not trace_id:
        return None

    for attempt in range(1, max(1, attempts) + 1):
        try:
            totals = fetch_trace_totals(trace_id)
            if totals is not None:
                return totals
        except Exception:
            # Best-effort retries only.
            pass

        if attempt < attempts:
            await asyncio.sleep(base_delay_s * attempt)

    return None
