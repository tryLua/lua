import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import { jobsApi } from "~/api/endpoints/jobs";
import type { Message, TodoItem, Activity, ThinkingBlock } from "../types";
import {
  extractFirstModelText,
  parseTodosFromToolsEvent,
} from "../streaming/parse-events";
import { useToast } from "~/components/ui/toast";
import { parseSseEnvelope } from "../streaming/sse";

interface UseChatProps {
  projectId?: string;
  userId?: string;
  onFileCreate: (file: { path: string; content: string }) => void;
  onSandboxUrlChange: (url: string) => void;
}

export function useChat({
  projectId,
  userId,
  onFileCreate,
  onSandboxUrlChange,
}: UseChatProps) {
  const navigate = useNavigate();
  const { toast } = useToast();

  const [messages, setMessages] = useState<Message[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [activeTasks, setActiveTasks] = useState<TodoItem[]>([]);

  const eventSourceRef = useRef<EventSource | null>(null);
  const hasShownStreamParseErrorRef = useRef(false);
  const hasShownConnectionLostToastRef = useRef(false);

  // Helper function to show inline file activity (DRY)
  const showFileActivity = (messageId: string, toolName: string, args: any) => {
    if (toolName === "createOrUpdateFiles" && args.files) {
      const fileNames = args.files
        .map((f: any) => f.path.split("/").pop())
        .join(", ");
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId
            ? {
                ...msg,
                content:
                  msg.content +
                  `\n✓ Created ${args.files.length} file(s): ${fileNames}`,
              }
            : msg,
        ),
      );
    } else if (toolName === "readFiles" && args.paths) {
      const paths = Array.isArray(args.paths) ? args.paths : [args.paths];
      const fileNames = paths
        .map((p: string) => p.split("/").pop())
        .join(", ");
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId
            ? { ...msg, content: msg.content + `\n📖 Reading: ${fileNames}` }
            : msg,
        ),
      );
    }
  };

  // --- Cleanup event source on unmount ---
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
    };
  }, []);

  // --- Fetch conversation history ---
  useEffect(() => {
    if (projectId) {
      const fetchMessages = async () => {
        try {
          const history = await projectsApi.getMessages(projectId);
          
          if (Array.isArray(history) && history.length > 0) {
            const loadedMessages: Message[] = history.map((msg: any) => ({
                id: msg.id || crypto.randomUUID(),
                role: msg.role,
                content: msg.content,
                timestamp: new Date(
                  msg.createdAt || msg.created_at || Date.now(),
                ),
                activities: (msg.activities || []).map((act: any) => ({
                  type: act.type,
                  content: act.content,
                })),
                thinkingBlocks: msg.thinkingBlocks || [],
                status: "completed" as const,
              }));
            setMessages(loadedMessages);
          }
        } catch (error) {
          toast({
            variant: "error",
            title: "Chat",
            message: "Failed to load conversation history.",
          });
        }
      };
      fetchMessages();
    }
  }, [projectId]);

  // --- Check for active job on page load ---
  useEffect(() => {
    const checkActiveJob = async () => {
      if (!projectId || !userId) return;

      try {
        const data = await projectsApi.getActiveJob(projectId);

        if (
          data.active_job &&
          ["PENDING", "RUNNING"].includes(data.active_job.status)
        ) {
          setCurrentJobId(data.active_job.job_id);
          setIsLoading(true);

          const assistantMessageId = `job-${data.active_job.job_id}`;
          if (!messages.find((m) => m.id === assistantMessageId)) {
            setMessages((prev) => [
              ...prev,
              {
                id: assistantMessageId,
                role: "assistant",
                content:
                  data.active_job.current_step || "Resuming generation...",
                timestamp: new Date(data.active_job.created_at),
                activities: [],
                status: "generating",
              },
            ]);
          }

          subscribeToJob(data.active_job.job_id, assistantMessageId);
        }
      } catch (err) {
        toast({
          variant: "error",
          title: "Chat",
          message: "Failed to check active job.",
        });
      }
    };

    checkActiveJob();
  }, [projectId, userId]);

  const updateActivity = (
    messageId: string,
    type: Activity["type"],
    content: any,
  ) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== messageId) return msg;
        const existingActivities = msg.activities || [];
        return {
          ...msg,
          activities: [...existingActivities, { type, content }],
        };
      }),
    );
  };

  const processInteractionLog = (logs: any[], messageId: string) => {
    logs.forEach((log) => {
      const messages = log.model?.messages;
      if (!Array.isArray(messages) || messages.length === 0) return;

      messages.forEach((message: any) => {
        if (!message) return;

        if (message.tool_calls && message.tool_calls.length > 0) {
          message.tool_calls.forEach((toolCall: any) => {
            const args = toolCall.args;

            if (toolCall.name === "write_todos") {
              const todos: TodoItem[] = (args.todos || []).map(
                (t: any, i: number) => ({
                  id: `${messageId}-${i}`,
                  label: String(t?.content ?? t?.task ?? t?.label ?? t),
                  status:
                    t?.status === "done" || t?.status === "completed"
                      ? "done"
                      : "pending",
                }),
              );
              setActiveTasks(todos);
            } else if (toolCall.name === "createOrUpdateFiles") {
              // PRODUCTION: Validate and create files with error handling
              if (args.files && Array.isArray(args.files)) {
                args.files.forEach((f: any, idx: number) => {
                  try {
                    // Validate file data before processing
                    if (!f || typeof f !== "object") {
                      console.warn(
                        `[useChat] Invalid file object at index ${idx}:`,
                        f,
                      );
                      return;
                    }

                    if (!f.path || typeof f.path !== "string") {
                      console.warn(
                        `[useChat] Missing or invalid path at index ${idx}:`,
                        f,
                      );
                      return;
                    }

                    if (f.content === undefined || f.content === null) {
                      console.warn(
                        `[useChat] Missing content for file: ${f.path}`,
                      );
                      return;
                    }

                    // Create file in tree
                    onFileCreate({ path: f.path, content: f.content });
                  } catch (fileError) {
                    console.error(
                      `[useChat] Error processing file ${f?.path}:`,
                      fileError,
                    );
                  }
                });
              }

              updateActivity(messageId, "tool_call", {
                tool: "createOrUpdateFiles",
                files: (args.files || []).map((f: any) => ({
                  path: f?.path || "unknown",
                  action: "created",
                })),
              });

              showFileActivity(messageId, "createOrUpdateFiles", args);
            } else if (toolCall.name === "readFiles") {
              updateActivity(messageId, "tool_call", {
                tool: "readFiles",
                files: args.paths || [],
              });

              showFileActivity(messageId, "readFiles", args);
            }
          });
        } else if (message.additional_kwargs?.function_call) {
          const functionCall = message.additional_kwargs.function_call;
          try {
            const args = JSON.parse(functionCall.arguments);

            if (functionCall.name === "write_todos") {
              const todos: TodoItem[] = (args.todos || []).map(
                (t: any, i: number) => ({
                  id: `${messageId}-${i}`,
                  label: String(t?.content ?? t?.task ?? t?.label ?? t),
                  status:
                    t?.status === "done" || t?.status === "completed"
                      ? "done"
                      : "pending",
                }),
              );
              setActiveTasks(todos);
            } else if (functionCall.name === "createOrUpdateFiles") {
              // PRODUCTION: Validate and create files with error handling
              if (args.files && Array.isArray(args.files)) {
                args.files.forEach((f: any, idx: number) => {
                  try {
                    // Validate file data
                    if (!f?.path || f.content === undefined) {
                      console.warn(
                        `[useChat] Invalid file at index ${idx}:`,
                        f,
                      );
                      return;
                    }

                    onFileCreate({ path: f.path, content: f.content });
                  } catch (fileError) {
                    console.error(
                      `[useChat] Error processing file ${f?.path}:`,
                      fileError,
                    );
                  }
                });
              }

              updateActivity(messageId, "tool_call", {
                tool: "createOrUpdateFiles",
                files: (args.files || []).map((f: any) => ({
                  path: f?.path || "unknown",
                  action: "created",
                })),
              });

              showFileActivity(messageId, "createOrUpdateFiles", args);
            } else if (functionCall.name === "readFiles") {
              updateActivity(messageId, "tool_call", {
                tool: "readFiles",
                files: args.paths || [],
              });

              showFileActivity(messageId, "readFiles", args);
            }
          } catch (e) {
            console.error("[useChat] Error parsing function arguments:", e);
          }
        }
      });
    });
  };

  const processToolsEvent = (toolsData: any, messageId: string) => {
    try {
      const todos: TodoItem[] = parseTodosFromToolsEvent(toolsData, messageId);
      if (todos.length > 0) setActiveTasks(todos);
    } catch (e) {
      console.error("[useChat] Failed to process tools event:", e);
      if (!hasShownStreamParseErrorRef.current) {
        hasShownStreamParseErrorRef.current = true;
        toast({
          variant: "error",
          title: "Stream",
          message: "Failed to process a tasks update from the stream.",
        });
      }
    }
  };

  const subscribeToJob = (
    jobId: string,
    assistantMessageId: string,
    retryCount = 0,
  ) => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    const streamUrl = jobsApi.getStreamUrl(jobId);
    const eventSource = new EventSource(streamUrl, {
      withCredentials: true,
    });

    eventSourceRef.current = eventSource;

    // PRODUCTION: Track connection health for reliability
    let lastHeartbeat = Date.now();
    const connectionHealthCheck = setInterval(() => {
      const timeSinceHeartbeat = Date.now() - lastHeartbeat;
      // If no heartbeat for 30 seconds and still loading, connection may be stale
      if (timeSinceHeartbeat > 30000 && isLoading) {
        console.warn("[useChat] No heartbeat for 30s, connection may be stale");
      }
    }, 10000); // Check every 10 seconds

    eventSource.onmessage = (event) => {
      try {
        const parsed = parseSseEnvelope(event.data);
        if (!parsed.ok) throw new Error(parsed.error);
        const data = parsed.value;
        const payload: any = data.data;

        // Update heartbeat timestamp for connection health monitoring
        if (data.type === "heartbeat" || data.type === "status") {
          lastHeartbeat = Date.now();
          return;
        }

        if (data.type === "sandbox_url") {
          onSandboxUrlChange(String(payload?.url ?? ""));
        } else if (data.type === "thinking") {
          // Handle thinking blocks
          const thinkingBlock: ThinkingBlock = {
            content: payload?.content || "",
            timestamp: payload?.timestamp || new Date().toISOString(),
            signature: payload?.signature,
          };
          
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? {
                    ...msg,
                    thinkingBlocks: [
                      ...(msg.thinkingBlocks || []),
                      thinkingBlock,
                    ],
                  }
                : msg,
            ),
          );
        } else if (data.type === "tools") {
          processToolsEvent(payload, assistantMessageId);
        } else if (data.type === "interaction_log") {
          if (payload) {
            processInteractionLog([payload], assistantMessageId);

            const textContent = extractFirstModelText(payload);

            // Always append text content if present
            if (textContent) {
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantMessageId
                    ? { ...msg, content: msg.content + textContent }
                    : msg,
                ),
              );
            }
          }
        } else if (data.type === "content" && payload?.text) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: msg.content + String(payload.text) }
                : msg,
            ),
          );
        } else if (data.type === "error" || data.type === "failed") {
          toast({
            variant: "error",
            title: "Generation failed",
            message: String(payload?.error ?? "Something went wrong."),
          });
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? {
                    ...msg,
                    content:
                      msg.content +
                      "\n\n**Error:** " +
                      String(payload?.error ?? ""),
                    status: "error" as const,
                  }
                : msg,
            ),
          );
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "completed") {
          clearInterval(connectionHealthCheck); // Stop health monitoring

          setMessages((prev) =>
            prev.map((msg) => {
              if (msg.id === assistantMessageId) {
                const match = msg.content.match(
                  /<task_summary>(.*?)<\/task_summary>/s,
                );
                if (match) {
                  const summary = match[1].trim();
                  const newContent = msg.content
                    .replace(/<task_summary>.*?<\/task_summary>/s, "")
                    .trim();
                  return {
                    ...msg,
                    content: newContent,
                    status: "completed" as const,
                    activities: [
                      ...(msg.activities || []),
                      { type: "task_summary", content: summary },
                    ],
                  };
                }
                return { ...msg, status: "completed" as const };
              }
              return msg;
            }),
          );
          setActiveTasks((prev) =>
            prev.map((t) => ({ ...t, status: "done" as const })),
          );
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "cancelled") {
          clearInterval(connectionHealthCheck);

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, status: "stopped" as const }
                : msg,
            ),
          );
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        }
      } catch (e) {
        console.error("[useChat] Error parsing SSE event:", e);
        if (!hasShownStreamParseErrorRef.current) {
          hasShownStreamParseErrorRef.current = true;
          toast({
            variant: "error",
            title: "Stream",
            message: "Received an invalid stream message.",
          });
        }
      }
    };

    // PRODUCTION: Robust error recovery with exponential backoff
    eventSource.onerror = (error) => {
      console.error("[useChat] EventSource error:", error);
      clearInterval(connectionHealthCheck);
      eventSource.close();

      // Only retry if still loading and haven't exceeded max retries
      const MAX_RETRIES = 5;
      if (isLoading && currentJobId && retryCount < MAX_RETRIES) {
        // Exponential backoff: 2s, 4s, 8s, 16s, 32s
        const backoffDelay = Math.min(2000 * Math.pow(2, retryCount), 32000);

        setTimeout(() => {
          if (currentJobId && isLoading) {
            subscribeToJob(currentJobId, assistantMessageId, retryCount + 1);
          }
        }, backoffDelay);
      } else if (retryCount >= MAX_RETRIES) {
        console.error("[useChat] Max retries exceeded, giving up");
        if (!hasShownConnectionLostToastRef.current) {
          hasShownConnectionLostToastRef.current = true;
          toast({
            variant: "error",
            title: "Connection lost",
            message: "The stream disconnected. Please try again.",
          });
        }
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessageId
              ? {
                  ...msg,
                  content:
                    msg.content + "\n\n**Connection lost. Please try again.**",
                  status: "error" as const,
                }
              : msg,
          ),
        );
        setIsLoading(false);
        setCurrentJobId(null);
      }
    };
  };

  const handleSend = async (
    textOverride?: string,
    selectedComponents?: any[],
  ) => {
    const textToSend = textOverride || chatInput;
    if (!textToSend.trim() || isLoading) return;

    const userMessage: Message = {
      id: crypto.randomUUID(),
      content: textToSend.trim(),
      role: "user",
      timestamp: new Date(),
      status: "completed",
    };

    setChatInput("");
    setIsLoading(true);
    setMessages((prev) => [...prev, userMessage]);

    const assistantMessageId = crypto.randomUUID();
    const assistantMessage: Message = {
      id: assistantMessageId,
      content: "",
      role: "assistant",
      timestamp: new Date(),
      activities: [],
      status: "generating",
    };
    setMessages((prev) => [...prev, assistantMessage]);

    hasShownStreamParseErrorRef.current = false;
    hasShownConnectionLostToastRef.current = false;

    try {
      let projectIdToUse = projectId;
      if (!projectIdToUse && userId) {
        try {
          const newProject = await projectsApi.create({
            user_id: userId,
            name:
              textToSend.slice(0, 50) + (textToSend.length > 50 ? "..." : ""),
            description: textToSend.slice(0, 200),
          });

          projectIdToUse = newProject.id;
          navigate(`/editor?projectId=${newProject.id}`, { replace: true });
        } catch (err) {
          throw new Error("Failed to create project");
        }
      }

      const conversationHistory = messages
        .filter((m) => m.id !== "welcome" && m.content.trim())
        .map((m) => ({ role: m.role, content: m.content }));

      const job = await jobsApi.create({
        prompt: textToSend,
        project_id: projectIdToUse!,
        conversation_history: conversationHistory,
        selected_components: selectedComponents,
      });

      setCurrentJobId(job.job_id);
      subscribeToJob(job.job_id, assistantMessageId);
    } catch (error: any) {
      toast({
        variant: "error",
        title: "Generation",
        message: String(
          error?.message ?? "Sorry, something went wrong. Please try again.",
        ),
      });
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMessageId
            ? {
                ...msg,
                content:
                  error.message ||
                  "Sorry, something went wrong. Please try again.",
                status: "error" as const,
              }
            : msg,
        ),
      );
      setIsLoading(false);
    }
  };

  const handleStop = async () => {
    if (currentJobId) {
      try {
        await jobsApi.cancel(currentJobId);
      } catch (err) {
        console.error("Error cancelling job:", err);
        toast({
          variant: "error",
          title: "Cancel",
          message: "Failed to cancel job.",
        });
      }
    }

    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }

    // Mark the last assistant message as stopped
    setMessages((prev) =>
      prev.map((msg, idx) =>
        idx === prev.length - 1 && msg.role === "assistant"
          ? { ...msg, status: "stopped" as const }
          : msg
      )
    );

    setIsLoading(false);
    setCurrentJobId(null);
  };

  return {
    messages,
    chatInput,
    setChatInput,
    isLoading,
    activeTasks,
    handleSend,
    handleStop,
  };
}
