export type SseEnvelope<TType extends string = string, TData = unknown> = {
  type: TType;
  data?: TData;
};

export type ParseResult<T> =
  | { ok: true; value: T }
  | { ok: false; error: string; raw?: unknown };

export const safeJsonParse = <T = unknown>(raw: string): ParseResult<T> => {
  try {
    return { ok: true, value: JSON.parse(raw) as T };
  } catch (e) {
    return {
      ok: false,
      error: e instanceof Error ? e.message : "Invalid JSON",
      raw,
    };
  }
};

export const parseSseEnvelope = (
  rawEventData: string,
): ParseResult<SseEnvelope> => {
  const parsed = safeJsonParse<unknown>(rawEventData);
  if (!parsed.ok) return parsed;

  const val = parsed.value as any;
  if (!val || typeof val !== "object") {
    return {
      ok: false,
      error: "SSE payload is not an object",
      raw: parsed.value,
    };
  }

  const type = val.type;
  if (typeof type !== "string" || type.length === 0) {
    return {
      ok: false,
      error: "SSE payload missing string 'type'",
      raw: parsed.value,
    };
  }

  return { ok: true, value: { type, data: (val as any).data } };
};
