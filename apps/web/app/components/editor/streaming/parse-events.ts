import type { TodoItem } from "../types";
import { extractTextFromModelMessages } from "./model-messages";

const normalizeTodoStatus = (status: any): TodoItem["status"] => {
  const s = String(status ?? "pending");
  if (s === "done" || s === "completed") return "done";
  return "pending";
};

const toTodoLabel = (t: any): string => {
  if (t && typeof t === "object")
    return String(t.content ?? t.task ?? t.label ?? "");
  return String(t);
};

export const parseTodosFromToolsEvent = (
  toolsData: any,
  messageId: string,
): TodoItem[] => {
  const todosRaw = toolsData?.todos;
  if (!Array.isArray(todosRaw) || todosRaw.length === 0) return [];

  return todosRaw.map((t: any, i: number) => ({
    id: `${messageId}-${i}`,
    label: toTodoLabel(t),
    status: normalizeTodoStatus(t?.status),
  }));
};

export const extractFirstModelText = (interactionLogData: any): string => {
  const messages = interactionLogData?.model?.messages;
  if (!Array.isArray(messages) || messages.length === 0) return "";
  return extractTextFromModelMessages([messages[0]]);
};
