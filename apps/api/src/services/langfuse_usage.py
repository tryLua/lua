import os
import asyncio
from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class LangfuseTotals:
    input_tokens: int
    output_tokens: int
    cost_usd: float


def _default_trace_timeout_s() -> int:
    try:
        return int(os.getenv("LANGFUSE_USAGE_SYNC_TRACE_TIMEOUT_S", "30"))
    except Exception:
        return 30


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

    def _pluck_token_count(value: Any) -> int:
        if isinstance(value, (int, float, str)):
            return _as_int(value)
        if isinstance(value, dict):
            for k in ("tokens", "tokenCount", "totalTokens", "count", "value"):
                if k in value:
                    return _as_int(value.get(k))
        return 0

    def _get_ci(d: dict, key: str) -> Any:
        # Case-insensitive key lookup.
        if key in d:
            return d.get(key)
        lk = key.lower()
        for k, v in d.items():
            if isinstance(k, str) and k.lower() == lk:
                return v
        return None

    # Common shapes we see across providers/SDKs (including camelCase variants).
    for in_key, out_key in [
        ("input", "output"),
        ("promptTokens", "completionTokens"),
        ("inputTokens", "outputTokens"),
        ("input_tokens", "output_tokens"),
        ("prompt_tokens", "completion_tokens"),
        ("promptTokenCount", "candidatesTokenCount"),
        ("prompt_token_count", "candidates_token_count"),
    ]:
        if in_key in usage_details or out_key in usage_details:
            return _pluck_token_count(usage_details.get(in_key)), _pluck_token_count(usage_details.get(out_key))

    # Nested shapes (e.g. {input:{tokens:..}, output:{tokens:..}})
    in_val = _get_ci(usage_details, "input")
    out_val = _get_ci(usage_details, "output")
    if in_val is not None or out_val is not None:
        return _pluck_token_count(in_val), _pluck_token_count(out_val)

    return 0, 0


def _extract_total_cost_from_trace(trace_obj: Any) -> Optional[float]:
    # The SDK response shape can vary (TypedDict-like, Pydantic model, etc.).
    if trace_obj is None:
        return None

    if isinstance(trace_obj, dict):
        # Common top-level key.
        if "totalCost" in trace_obj:
            return _as_float(trace_obj.get("totalCost"))

        metrics = trace_obj.get("metrics")
        if isinstance(metrics, dict) and "totalCost" in metrics:
            return _as_float(metrics.get("totalCost"))

        return None

    # Attribute access fallback.
    for attr in ["totalCost", "total_cost"]:
        if hasattr(trace_obj, attr):
            return _as_float(getattr(trace_obj, attr))

    metrics = getattr(trace_obj, "metrics", None)
    if metrics is not None:
        if isinstance(metrics, dict) and "totalCost" in metrics:
            return _as_float(metrics.get("totalCost"))
        if hasattr(metrics, "totalCost"):
            return _as_float(getattr(metrics, "totalCost"))

    return None


def _fetch_trace_total_cost_usd(api: Any, trace_id: str) -> Optional[float]:
    try:
        from langfuse.api.core.request_options import RequestOptions

        request_options: RequestOptions = {
            "timeout_in_seconds": _default_trace_timeout_s(),
            # Keep retries modest; our outer retry loop handles eventual consistency.
            "max_retries": 1,
        }
        trace_obj = api.trace.get(trace_id, request_options=request_options)
        return _extract_total_cost_from_trace(trace_obj)
    except Exception:
        return None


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
    any_observations = False

    # Prefer trace-level total cost (this is what Langfuse UI shows).
    # Observations can be eventually-consistent and may return empty even when the trace exists.
    trace_cost = _fetch_trace_total_cost_usd(api, trace_id)
    have_trace_cost = bool(trace_cost is not None and trace_cost > 0)
    if have_trace_cost:
        total_cost = float(trace_cost or 0.0)

    for _ in range(max_pages):
        resp = api.observations_v_2.get_many(
            trace_id=trace_id,
            fields="core,usage",
            limit=1000,
            cursor=cursor,
        )

        data = getattr(resp, "data", None) or []
        meta = getattr(resp, "meta", None)

        if data:
            any_observations = True

        for obs in data:
            if not isinstance(obs, dict):
                continue

            usage_details = obs.get("usageDetails")
            in_tok, out_tok = _extract_usage_tokens(usage_details)
            total_in += in_tok
            total_out += out_tok

            # Only sum observation-level cost when trace-level totalCost isn't available.
            if not have_trace_cost and "totalCost" in obs:
                total_cost += _as_float(obs.get("totalCost"))

        cursor = getattr(meta, "cursor", None) if meta is not None else None
        if not cursor:
            break

    # If neither trace-level cost nor any observations are available yet, avoid writing zeros.
    if not any_observations and (trace_cost is None or trace_cost <= 0):
        return None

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
                # If we only have cost (tokens still 0), Langfuse may be eventually-consistent
                # on observations/usageDetails. Keep retrying a bit longer to fill tokens.
                if (totals.input_tokens > 0 or totals.output_tokens > 0) or attempt >= attempts:
                    return totals
        except Exception:
            # Best-effort retries only.
            pass

        if attempt < attempts:
            await asyncio.sleep(base_delay_s * attempt)

    return None
