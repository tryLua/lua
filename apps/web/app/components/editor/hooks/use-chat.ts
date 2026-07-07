import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import { jobsApi } from "~/api/endpoints/jobs";
import type { Message, TodoItem, Activity, ThinkingBlock } from "../types";
import { logger } from "~/utils/logger";
import { trackEvent } from "~/lib/posthog";
import {
  extractFirstModelText,
  parseTodosFromToolsEvent,
} from "../streaming/parse-events";
import { useToast } from "~/components/ui/toast";
import { parseSseEnvelope } from "../streaming/sse";


/**
 * Check if a file path should be hidden from the UI.
 * Files in _memory folder are internal agent state and shouldn't be shown to users.
 */
const isHiddenPath = (path: string | undefined | null): boolean => {
  if (!path) return false;
  const normalized = path.replace(/^\/+/, ""); // strip leading slashes
  return normalized.startsWith("_memory/") || normalized === "_memory";
};

interface UseChatProps {
  projectId?: string;
  userId?: string;
  onFileCreate: (file: { path: string; content: string }) => void;
  onSandboxUrlChange: (url: string) => void;
  onFilesReloaded?: () => Promise<void>;
}

export function useChat({
  projectId,
  userId,
  onFileCreate,
  onSandboxUrlChange,
  onFilesReloaded,
}: UseChatProps) {
  const navigate = useNavigate();
  const { toast } = useToast();

  const [messages, setMessages] = useState<Message[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [activeTasks, setActiveTasks] = useState<TodoItem[]>([]);

  const eventSourceRef = useRef<EventSource | null>(null);
  const hasShownStreamParseErrorRef = useRef(false);
  const hasShownConnectionLostToastRef = useRef(false);

  const jobStartedAtMsRef = useRef<number | null>(null);
  const trackedCompletedJobsRef = useRef<Set<string>>(new Set());

  // Track files already processed via file_create events to avoid duplicates
  const processedFilesRef = useRef<Set<string>>(new Set());

  // Track the real message ID from database (updated via tracking event)
  const realMessageIdRef = useRef<string | null>(null);

  const trackJobCompletion = (jobId: string, terminalEventType: string) => {
    if (!trackedCompletedJobsRef.current.has(jobId)) {
      trackedCompletedJobsRef.current.add(jobId);
      const startedAt = jobStartedAtMsRef.current;
      trackEvent("generation_completed", {
        job_id: jobId,
        project_id: projectId ?? null,
        user_id: userId ?? null,
        duration_ms:
          typeof startedAt === "number" ? Date.now() - startedAt : null,
        terminal_event_type: terminalEventType,
      });
    }
  };

  // Helper function to show inline file activity (DRY)
  // Note: file_create events handle their own inline text, so we check for duplicates
  const showFileActivity = (messageId: string, toolName: string, args: any) => {
    if (toolName === "createOrUpdateFiles" && args.files) {
      // Filter out files already processed via file_create events
      // Use just file path for dedup (processedFilesRef is cleared per message)
      const newFiles = args.files.filter((f: any) => {
        return !processedFilesRef.current.has(f?.path);
      });

      // Only show message for files not already announced
      if (newFiles.length > 0) {
        const fileNames = newFiles
          .map((f: any) => f.path.split("/").pop())
          .join(", ");
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === messageId
              ? {
                  ...msg,
                  content:
                    msg.content +
                    `\n✓ Created ${newFiles.length} file(s): ${fileNames}`,
                }
              : msg,
          ),
        );
      }
    } else if (toolName === "readFiles" && args.paths) {
      const paths = Array.isArray(args.paths) ? args.paths : [args.paths];
      const fileNames = paths.map((p: string) => p.split("/").pop()).join(", ");
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId
            ? { ...msg, content: msg.content + `\n📖 Reading: ${fileNames}` }
            : msg,
        ),
      );
    }
  };

  // Helper to reconstruct file activity text from activities (for message history)
  const buildFileActivityText = (activities: Activity[]): string => {
    let activityText = "";

    activities.forEach((activity) => {
      if (activity.type === "tool_call" && activity.content) {
        const tool = activity.content.tool || "";

        if (tool === "createOrUpdateFiles" && activity.content.files) {
          const files = activity.content.files;
          const fileNames = files
            .map((f: any) => (f.path || "").split("/").pop())
            .filter(Boolean)
            .join(", ");
          if (fileNames) {
            activityText += `\n✓ Created ${files.length} file(s): ${fileNames}`;
          }
        } else if (tool === "readFiles") {
          // readFiles can store paths in either 'files' array or nested in 'args.files'
          const files =
            activity.content.files || activity.content.args?.files || [];
          const fileNames = (Array.isArray(files) ? files : [files])
            .map((f: any) => {
              // Handle both string paths and object with path
              const path = typeof f === "string" ? f : f?.path;
              return path ? path.split("/").pop() : null;
            })
            .filter(Boolean)
            .join(", ");
          if (fileNames) {
            activityText += `\n📖 Reading: ${fileNames}`;
          }
        }
      }
    });

    return activityText;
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
        setIsLoadingHistory(true);
        try {
          const history = await projectsApi.getMessages(projectId);

          if (Array.isArray(history) && history.length > 0) {
            logger.debug("[use-chat] Loading message history", {
              messageCount: history.length,
            });

            const loadedMessages: Message[] = history.map((msg: any) => {
              const thinkingBlocks = msg.thinkingBlocks || [];
              if (thinkingBlocks.length > 0) {
                logger.debug("[use-chat] Message has thinking blocks", {
                  messageId: msg.id,
                  count: thinkingBlocks.length,
                });
              }

              const activities = (msg.activities || []).map((act: any) => ({
                type: act.type,
                content: act.content,
              }));

              const selectedComponentsFromDb =
                activities.find((a: any) => a.type === "selected_components")
                  ?.content?.selected_components || undefined;

              // Log activities for debugging
              if (activities.length > 0) {
                logger.debug("[use-chat] Message activities", {
                  messageId: msg.id,
                  count: activities.length,
                });
              }

              // Reconstruct file activity text to match streaming UI
              const fileActivityText = buildFileActivityText(activities);
              if (fileActivityText) {
                logger.debug("[use-chat] Reconstructed file activity text", {
                  messageId: msg.id,
                });
              }

              // Strip task_summary tags from content (should only show in summary section)
              let cleanContent = msg.content || "";
              cleanContent = cleanContent
                .replace(/<task_summary>[\s\S]*?<\/task_summary>/g, "")
                .trim();

              const fullContent = cleanContent + fileActivityText;

              return {
                id: msg.id || crypto.randomUUID(),
                role: msg.role,
                content: fullContent,
                timestamp: new Date(
                  msg.createdAt || msg.created_at || Date.now(),
                ),
                selectedComponents: Array.isArray(selectedComponentsFromDb)
                  ? selectedComponentsFromDb
                  : undefined,
                activities: activities,
                thinkingBlocks: thinkingBlocks,
                status: "completed" as const,
              };
            });
            setMessages(loadedMessages);
          }
        } catch (error) {
          toast({
            variant: "error",
            title: "Chat",
            message: "Failed to load conversation history.",
          });
        } finally {
          setIsLoadingHistory(false);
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

          const createdAtMs = Number(
            new Date(data.active_job.created_at).getTime(),
          );
          jobStartedAtMsRef.current = Number.isFinite(createdAtMs)
            ? createdAtMs
            : Date.now();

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
              // UI UPDATE: Add files to in-memory tree for immediate display
              // NOTE: Backend handles persistence via checkpoint sync
              // This is just for real-time UI updates during streaming
              // Skip if already processed via file_create events
              if (args.files && Array.isArray(args.files)) {
                args.files.forEach((f: any, idx: number) => {
                  try {
                    // Validate file data before processing
                    if (!f || typeof f !== "object") {
                      logger.warn("[useChat] Invalid file object", {
                        index: idx,
                      });
                      return;
                    }

                    if (!f.path || typeof f.path !== "string") {
                      logger.warn("[useChat] Missing or invalid path", {
                        index: idx,
                      });
                      return;
                    }

                    if (f.content === undefined || f.content === null) {
                      logger.warn("[useChat] Missing content for file", {
                        path: f.path,
                      });
                      return;
                    }

                    // Skip _memory folder files - internal agent state, not for users
                    if (isHiddenPath(f.path)) {
                      return;
                    }

                    // Skip if already processed via file_create event
                    const fileKey = `${messageId}:${f.path}`;
                    if (processedFilesRef.current.has(fileKey)) {
                      logger.debug(
                        "[useChat] Skipping duplicate file from interaction_log",
                        { path: f.path },
                      );
                      return;
                    }
                    processedFilesRef.current.add(fileKey);

                    // Create file in UI tree (not persisted, just for display)
                    onFileCreate({ path: f.path, content: f.content });
                  } catch (fileError) {
                    logger.error("[useChat] Error processing file", {
                      path: f?.path,
                      error: fileError,
                    });
                  }
                });
              }

              updateActivity(messageId, "tool_call", {
                tool: "createOrUpdateFiles",
                files: (args.files || [])
                  .filter((f: any) => !isHiddenPath(f?.path))
                  .map((f: any) => ({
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
                      logger.warn("[useChat] Invalid file", { index: idx });
                      return;
                    }

                    onFileCreate({ path: f.path, content: f.content });
                  } catch (fileError) {
                    logger.error("[useChat] Error processing file", {
                      path: f?.path,
                      error: fileError,
                    });
                  }
                });
              }

              updateActivity(messageId, "tool_call", {
                tool: "createOrUpdateFiles",
                files: (args.files || [])
                  .filter((f: any) => !isHiddenPath(f?.path))
                  .map((f: any) => ({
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
            logger.error("[useChat] Error parsing function arguments", {
              error: e,
            });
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
      logger.error("[useChat] Failed to process tools event", { error: e });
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
    // Initialize the real message ID ref with the temp ID
    realMessageIdRef.current = assistantMessageId;

    let lastHeartbeat = Date.now();
    const connectionHealthCheck = setInterval(() => {
      const timeSinceHeartbeat = Date.now() - lastHeartbeat;
      // If no heartbeat for 30 seconds and still loading, connection may be stale
      if (timeSinceHeartbeat > 30000 && isLoading) {
        logger.warn("[useChat] No heartbeat for 30s, connection may be stale");
      }
    }, 10000); // Check every 10 seconds

    // Helper to get the current message ID (real if available, else temp)
    const getCurrentMsgId = () =>
      realMessageIdRef.current || assistantMessageId;

    eventSource.onmessage = async (event) => {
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
        } else if (data.type === "tracking") {
          // Update message IDs to match database records
          // This ensures messages persist correctly after refresh
          const realAssistantMsgId = payload?.assistant_message_id;
          const realUserMsgId = payload?.user_message_id;

          logger.debug("[use-chat] Received tracking IDs", {
            tempAssistantId: assistantMessageId,
            realAssistantId: realAssistantMsgId,
            realUserId: realUserMsgId,
          });

          if (realAssistantMsgId) {
            // Store the real ID for use by subsequent events
            realMessageIdRef.current = realAssistantMsgId;

            // Update both assistant and user message IDs to match database
            setMessages((prev) => {
              const updated = [...prev];

              // Find and update the assistant message
              const assistantIdx = updated.findIndex(
                (m) => m.id === assistantMessageId,
              );
              if (assistantIdx >= 0) {
                updated[assistantIdx] = {
                  ...updated[assistantIdx],
                  id: realAssistantMsgId,
                };

                // Update the preceding user message if we have a real ID for it
                if (realUserMsgId && assistantIdx > 0) {
                  const prevMsg = updated[assistantIdx - 1];
                  if (prevMsg.role === "user" && prevMsg.id !== realUserMsgId) {
                    updated[assistantIdx - 1] = {
                      ...prevMsg,
                      id: realUserMsgId,
                    };
                  }
                }
              }

              return updated;
            });
          }
        } else if (data.type === "thinking") {
          // Handle thinking blocks
          const thinkingBlock: ThinkingBlock = {
            content: payload?.content || "",
            timestamp: payload?.timestamp || new Date().toISOString(),
            signature: payload?.signature,
          };

          logger.debug("[use-chat] Received thinking block", {
            messageId: getCurrentMsgId(),
            timestamp: thinkingBlock.timestamp,
          });

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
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
          processToolsEvent(payload, getCurrentMsgId());
        } else if (data.type === "todo") {
          // Handle direct todo events from the new streaming architecture
          const todos = parseTodosFromToolsEvent(payload, getCurrentMsgId());
          if (todos.length > 0) {
            logger.debug("[use-chat] Todo event received", {
              count: todos.length,
            });
            setActiveTasks(todos);
          }
        } else if (data.type === "file_create") {
          // Handle file creation events - add to explorer immediately
          // This is the PREFERRED path for streaming file updates
          if (payload?.path && payload?.content !== undefined) {
            // Track this file to avoid duplicates from interaction_log
            // Use just file path for dedup (processedFilesRef is cleared per message)
            if (processedFilesRef.current.has(payload.path)) {
              logger.debug("[use-chat] Skipping duplicate file", {
                path: payload.path,
              });
              return;
            }
            processedFilesRef.current.add(payload.path);

            const currentMsgId = getCurrentMsgId();
            logger.debug("[use-chat] File create event", {
              path: payload.path,
            });
            onFileCreate({ path: payload.path, content: payload.content });

            // Add activity for file operations panel
            updateActivity(currentMsgId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: [{ path: payload.path, action: "created" }],
            });

            // Show inline text
            const fileName = payload.path.split("/").pop() || payload.path;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === currentMsgId
                  ? {
                      ...msg,
                      content: msg.content + `\n✓ Created: ${fileName}`,
                    }
                  : msg,
              ),
            );
          }
        } else if (data.type === "interaction_log") {
          if (payload) {
            processInteractionLog([payload], getCurrentMsgId());

            const textContent = extractFirstModelText(payload);

            // Always append text content if present
            if (textContent) {
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === getCurrentMsgId()
                    ? { ...msg, content: msg.content + textContent }
                    : msg,
                ),
              );
            }
          }
        } else if (data.type === "agent_retry") {
          const attempt = Number(payload?.attempt ?? 1);
          const maxAttempts = Number(payload?.max_attempts ?? 2);
          const reason = String(payload?.reason ?? "");

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
                ? {
                    ...msg,
                    content:
                      msg.content +
                      `\n\n_Retrying automatically (${attempt}/${maxAttempts})${reason ? `: ${reason}` : ""}_\n\n`,
                  }
                : msg,
            ),
          );
        } else if (data.type === "credits_exhausted") {
          const reserved = Number(payload?.reserved_credits ?? 0);
          const used = Number(payload?.estimated_credits_used ?? 0);

          toast({
            variant: "error",
            title: "Credits exhausted",
            message: "Please add credits to continue.",
          });

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
                ? {
                    ...msg,
                    content:
                      msg.content +
                      `\n\n**Credits exhausted** (used ~${used.toFixed(2)} / reserved ${reserved.toFixed(2)}).\nPlease add credits to continue.\n\n`,
                  }
                : msg,
            ),
          );
        } else if (data.type === "content" && payload?.text) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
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
              msg.id === getCurrentMsgId()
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
        } else if (data.type === "files_synced") {
          // Backend has synced files from checkpoint to database
          const syncResult = payload;
          logger.debug("[use-chat] Files synced from checkpoint", {
            synced: syncResult?.synced,
          });

          // Reload files from database to update file tree with persisted versions
          if (syncResult?.synced > 0) {
            logger.debug("Files persisted to database", {
              synced: syncResult.synced,
            });

            // Reload files from database
            if (onFilesReloaded) {
              try {
                await onFilesReloaded();
                logger.debug("Files reloaded from database");
              } catch (error) {
                logger.error("Failed to reload files after sync", { error });
              }
            }
          }
        } else if (data.type === "files_sync_error") {
          // Non-fatal: file sync failed but generation completed
          logger.warn("[use-chat] File sync error", {
            error: payload?.error,
          });
        } else if (data.type === "complete") {
          // Backend may emit "complete" when the agent finishes (before billing/files sync).
          // Treat it as terminal on the frontend so the UI doesn't get stuck disabled if the
          // stream closes before we receive the final "completed" event.
          clearInterval(connectionHealthCheck); // Stop health monitoring

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
                ? { ...msg, status: "completed" as const }
                : msg,
            ),
          );
          setActiveTasks((prev) =>
            prev.map((t) => ({ ...t, status: "done" as const })),
          );

          trackJobCompletion(jobId, data.type);

          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "completed") {
          clearInterval(connectionHealthCheck); // Stop health monitoring

          setMessages((prev) =>
            prev.map((msg) => {
              if (msg.id === getCurrentMsgId()) {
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

          trackJobCompletion(jobId, data.type);

          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "cancelled") {
          clearInterval(connectionHealthCheck);

          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === getCurrentMsgId()
                ? { ...msg, status: "stopped" as const }
                : msg,
            ),
          );
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        }
      } catch (e) {
        logger.error("[useChat] Error parsing SSE event", { error: e });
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
      logger.error("[useChat] EventSource error", { error });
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
        logger.error("[useChat] Max retries exceeded, giving up");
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
            msg.id === getCurrentMsgId()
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
    referenceImages?: any[],
  ) => {
    const textToSend = textOverride || chatInput;
    const imageRefs = Array.isArray(referenceImages) ? referenceImages : [];
    const effectivePrompt = textToSend.trim()
      ? textToSend.trim()
      : imageRefs.length
        ? "Recreate this layout exactly using the attached reference images."
        : "";
    if (!effectivePrompt || isLoading) return;

    if (!userId) {
      toast({
        variant: "error",
        title: "Authentication",
        message: "You must be logged in to send messages.",
      });
      return;
    }

    const userMessage: Message = {
      id: crypto.randomUUID(),
      content: effectivePrompt,
      role: "user",
      timestamp: new Date(),
      status: "completed",
      referenceImages: imageRefs.length ? imageRefs : undefined,
      selectedComponents:
        selectedComponents && selectedComponents.length > 0
          ? selectedComponents
          : undefined,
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

    // Clear processed files for new message
    processedFilesRef.current.clear();

    // Reset real message ID ref (will be set by tracking event)
    realMessageIdRef.current = null;

    hasShownStreamParseErrorRef.current = false;
    hasShownConnectionLostToastRef.current = false;

    try {
      let projectIdToUse = projectId;
      if (!projectIdToUse && userId) {
        try {
          const newProject = await projectsApi.create({
            user_id: userId,
            name:
              effectivePrompt.slice(0, 50) + (effectivePrompt.length > 50 ? "..." : ""),
            description: effectivePrompt.slice(0, 200),
          });

          projectIdToUse = newProject.id;
          navigate(`/editor?projectId=${newProject.id}`, { replace: true });
        } catch (err) {
          throw new Error("Failed to create project");
        }
      }

      const conversationHistory = messages
        .filter((m) => m.id !== "welcome" && m.content.trim())
        .map((m) => ({ role: m.role, content: m.content, imageUrls: m.imageUrls }));

      const job = await jobsApi.create({
        prompt: effectivePrompt,
        project_id: projectIdToUse!,
        conversation_history: conversationHistory,
        selected_components: selectedComponents,
        reference_images: imageRefs.map((img: any) => ({ data_url: img.dataUrl, name: img.name })),
      });

      jobStartedAtMsRef.current = Date.now();
      trackedCompletedJobsRef.current.delete(job.job_id);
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
        logger.error("Error cancelling job", { error: err });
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
          : msg,
      ),
    );

    setIsLoading(false);
    setCurrentJobId(null);
  };

  return {
    messages,
    chatInput,
    setChatInput,
    isLoading,
    isLoadingHistory,
    activeTasks,
    handleSend,
    handleStop,
  };
}
