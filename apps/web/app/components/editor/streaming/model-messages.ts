export type ToolCall = { name: string; args: unknown };

const safeJsonLoads = (v: unknown): unknown => {
  if (typeof v !== "string") return v;
  try {
    return JSON.parse(v);
  } catch {
    return v;
  }
};

const getMessageContentText = (content: unknown): string => {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";

  return content
    .filter((p: any) => p && typeof p === "object" && p.type === "text")
    .map((p: any) => String(p.text ?? ""))
    .join("");
};

export const extractTextFromModelMessages = (messages: unknown): string => {
  if (!Array.isArray(messages) || messages.length === 0) return "";
  return messages
    .map((m: any) => getMessageContentText(m?.content))
    .filter(Boolean)
    .join("");
};

const extractToolCallsFromMessage = (msg: any): ToolCall[] => {
  const out: ToolCall[] = [];

  // New format: tool_calls
  const toolCalls = msg?.tool_calls;
  if (Array.isArray(toolCalls) && toolCalls.length > 0) {
    for (const tc of toolCalls) {
      const name = tc?.name;
      if (typeof name !== "string" || !name) continue;
      out.push({ name, args: safeJsonLoads(tc?.args) });
    }
    return out;
  }

  // Legacy format: additional_kwargs.function_call (single)
  const fc = msg?.additional_kwargs?.function_call ?? msg?.function_call;
  if (fc && typeof fc === "object") {
    const name = (fc as any).name;
    if (typeof name === "string" && name) {
      out.push({ name, args: safeJsonLoads((fc as any).arguments) });
    }
  }

  return out;
};

export const extractToolCallsFromModelMessages = (
  messages: unknown,
): ToolCall[] => {
  if (!Array.isArray(messages) || messages.length === 0) return [];
  const toolCalls: ToolCall[] = [];
  for (const msg of messages)
    toolCalls.push(...extractToolCallsFromMessage(msg));
  return toolCalls;
};
