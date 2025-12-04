import React, { useState, useRef, useEffect } from "react";
import {
  ArrowUp,
  RotateCcw,
  Settings,
  ChevronDown,
  Clock,
  Zap,
  Users,
  Edit3,
  Trash2,
  Loader2,
  CheckCircle2,
  Circle,
  Terminal,
  FileCode,
  ExternalLink,
  FileText,
  CheckCheck,
  Square,
  StopCircle,
} from "lucide-react";
import { Link } from "react-router";
import clsx from "clsx";
import { motion, AnimatePresence } from "framer-motion";
import { usePromptStore } from "../stores/prompt-store";
import { authClient } from "~/utils/auth-client";

type Activity = {
  type: "todo" | "tool_call" | "task_summary";
  content: any;
};

type Message = {
  id: string;
  content: string;
  role: "user" | "assistant";
  timestamp: Date;
  activities?: Activity[];
  status?: "generating" | "completed" | "stopped" | "error";
};

interface ChatPanelProps {
  onFileUpdate?: (file: { path: string; content: string }) => void;
  onSandboxUrlChange?: (url: string) => void;
  sandboxUrl?: string | null;
  projectId?: string;
}

export default function ChatPanel({
  onFileUpdate,
  onSandboxUrlChange,
  sandboxUrl,
  projectId,
}: ChatPanelProps) {
  const { prompt, image, setPrompt, setImage } = usePromptStore();
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "1",
      content:
        "Welcome to Lua — your assistant is ready to help you build anything.",
      role: "assistant",
      timestamp: new Date(Date.now() - 120000),
      status: "completed",
    },
  ]);
  const [input, setInput] = useState("");
  const [showProjectDetails, setShowProjectDetails] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const hasStartedRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Auth Session
  const { data: session } = authClient.useSession();

  const projectInfo = {
    name: "Landing Page Builder",
    description: "Modern landing page with hero, pricing, and contact sections",
    lastUpdated: "2 minutes ago",
    tokensUsed: "12,450",
    framework: "React + Tailwind CSS",
    environments: [
      { name: "Development", status: "active", url: "dev.example.com" },
      { name: "Preview", status: "deployed", url: "preview.example.com" },
      { name: "Production", status: "live", url: "example.com" },
    ],
  };

  useEffect(() => {
    if (scrollerRef.current) {
      scrollerRef.current.scrollTo({
        top: scrollerRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [messages]);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 96)}px`;
    }
  }, [input]);

  // Auto-start if prompt exists in store and projectId is available
  useEffect(() => {
    if (prompt && projectId && !hasStartedRef.current) {
      hasStartedRef.current = true;
      handleSend(prompt);
      setPrompt(""); // Clear store
    }
  }, [prompt, projectId, setPrompt]);

  // Fetch conversation history if projectId is present
  useEffect(() => {
    if (projectId) {
      const fetchMessages = async () => {
        try {
          const engineUrl =
            import.meta.env.VITE_LUA_ENGINE_URL ||
            (import.meta.env.DEV ? "http://localhost:8000" : "");
          const response = await fetch(
            `${engineUrl}/api/projects/${projectId}/messages`,
            {
              credentials: "include", // Send session cookies for auth
            },
          );
          if (response.ok) {
            const history = await response.json();
            if (Array.isArray(history) && history.length > 0) {
              // Map backend messages to frontend format
              const mappedMessages: Message[] = history.map((msg: any) => ({
                id: msg.id,
                content: msg.content,
                role: msg.role,
                timestamp: new Date(msg.createdAt),
                activities:
                  msg.activities?.map((act: any) => ({
                    type: act.type,
                    content: act.content,
                  })) || [],
              }));

              // Prepend welcome message if needed, or just set messages
              // If we have history, we might not want the generic welcome message
              // But keeping it as the very first item is usually nice context
              setMessages([
                {
                  id: "welcome",
                  content: "Welcome back! I've loaded your project history.",
                  role: "assistant",
                  timestamp: new Date(Date.now() - 1000),
                },
                ...mappedMessages,
              ]);
            }
          }
        } catch (error) {
          console.error("Failed to load conversation history:", error);
        }
      };
      fetchMessages();
    }
  }, [projectId]);

  const processInteractionLog = (logs: any[], messageId: string) => {
    logs.forEach((log) => {
      const message = log.model?.messages?.[0];
      if (!message) return;

      // 1. Handle Tool Calls (Standard "tool_calls" property)
      if (message.tool_calls && message.tool_calls.length > 0) {
        message.tool_calls.forEach((toolCall: any) => {
          const args = toolCall.args;

          if (toolCall.name === "write_todos") {
            updateActivity(messageId, "todo", args.todos);
          } else if (toolCall.name === "createOrUpdateFiles") {
            // Handle file updates
            if (args.files && onFileUpdate) {
              args.files.forEach((file: any) => onFileUpdate(file));
            }
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => f.path),
            });
          } else if (toolCall.name === "readFiles") {
            updateActivity(messageId, "tool_call", {
              tool: "readFiles",
              files: args.paths || [],
            });
          }
        });
      }
      // 2. Handle Legacy Function Call (additional_kwargs.function_call)
      else if (message.additional_kwargs?.function_call) {
        const functionCall = message.additional_kwargs.function_call;
        try {
          const args = JSON.parse(functionCall.arguments);

          if (functionCall.name === "write_todos") {
            updateActivity(messageId, "todo", args.todos);
          } else if (functionCall.name === "createOrUpdateFiles") {
            // Handle file updates
            if (args.files && onFileUpdate) {
              args.files.forEach((file: any) => onFileUpdate(file));
            }
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => f.path),
            });
          } else if (functionCall.name === "readFiles") {
            updateActivity(messageId, "tool_call", {
              tool: "readFiles",
              files: args.paths || [],
            });
          }
        } catch (e) {
          console.error("Error parsing function arguments", e);
        }
      }
    });
  };

  const updateActivity = (
    messageId: string,
    type: Activity["type"],
    content: any,
  ) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== messageId) return msg;

        const existingActivities = msg.activities || [];
        // Check if we need to update an existing activity or add new
        // For simple todos, we just replace the list
        if (type === "todo") {
          const todoActivityIndex = existingActivities.findIndex(
            (a) => a.type === "todo",
          );
          if (todoActivityIndex >= 0) {
            const newActivities = [...existingActivities];
            newActivities[todoActivityIndex] = { type, content };
            return { ...msg, activities: newActivities };
          }
        }

        return {
          ...msg,
          activities: [...existingActivities, { type, content }],
        };
      }),
    );
  };

  // const [sandboxUrl, setSandboxUrl] = useState<string | null>(null);

  // Handle stop generation
  const handleStop = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsLoading(false);
    
    // Mark the current generating message as stopped
    setMessages(prev => prev.map(msg => 
      msg.status === "generating" 
        ? { ...msg, status: "stopped" as const, content: msg.content + "\n\n*[Generation stopped by user]*" }
        : msg
    ));
  };

  const handleSend = async (textOverride?: string) => {
    const textToSend = textOverride || input;
    if (!textToSend.trim() || isLoading) return;

    // Create AbortController for this request
    abortControllerRef.current = new AbortController();

    const userMessage: Message = {
      id: crypto.randomUUID(),
      content: textToSend.trim(),
      role: "user",
      timestamp: new Date(),
      status: "completed",
    };

    // Clear input immediately and set loading
    setInput("");
    setIsLoading(true);

    // Add user message
    setMessages((prev) => [...prev, userMessage]);

    // Create placeholder assistant message with generating status
    const assistantMessageId = crypto.randomUUID();
    const assistantMessage: Message = {
      id: assistantMessageId,
      content: "", // Will be filled by stream
      role: "assistant",
      timestamp: new Date(),
      activities: [],
      status: "generating",
    };
    setMessages((prev) => [...prev, assistantMessage]);

    try {
      const engineUrl = import.meta.env.VITE_LUA_ENGINE_URL || (import.meta.env.DEV ? "http://localhost:8000" : "");
      
      // Build conversation history from previous messages (excluding welcome and current)
      const conversationHistory = messages
        .filter(m => m.id !== 'welcome' && m.id !== '1' && m.content.trim())
        .map(m => ({
          role: m.role,
          content: m.content
        }));
      
      const response = await fetch(`${engineUrl}/api/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: 'include', // Send session cookies for auth
        signal: abortControllerRef.current.signal, // Add abort signal
        body: JSON.stringify({
          prompt: textToSend,
          project_id: projectId,
          user_id: session?.user?.id,
          conversation_history: conversationHistory
        }),
      });

      if (!response.body) throw new Error("No response body");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");

        // Keep the last part in buffer if it doesn't end with \n
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.trim() || !line.startsWith("data: ")) continue;

          try {
            const jsonStr = line.slice(6);
            const event = JSON.parse(jsonStr);

            // DEBUG LOG
            console.log("🟢 Client received event:", event.type);

            if (event.type === "sandbox_url") {
              console.log("🔗 Sandbox URL:", event.data.url);
              if (onSandboxUrlChange) {
                onSandboxUrlChange(event.data.url);
              }
            } else if (event.type === "interaction_log") {
              // Handle activities (todos, files)
              if (event.data) {
                processInteractionLog([event.data], assistantMessageId);

                // Extract and append text content
                const modelMsg = event.data?.model?.messages?.[0];
                let textContent = "";

                if (modelMsg?.content) {
                  if (typeof modelMsg.content === "string") {
                    textContent = modelMsg.content;
                  } else if (Array.isArray(modelMsg.content)) {
                    // Handle array content (e.g. from multimodal models)
                    textContent = modelMsg.content
                      .filter((c: any) => c.type === "text")
                      .map((c: any) => c.text)
                      .join("");
                  }
                }

                if (textContent) {
                  console.log(
                    "📝 Client content chunk:",
                    textContent.slice(0, 20),
                  );
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === assistantMessageId
                        ? { ...msg, content: msg.content + textContent }
                        : msg,
                    ),
                  );
                }
              }
            } else if (event.type === "content" && event.data?.text) {
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantMessageId
                    ? { ...msg, content: msg.content + event.data.text }
                    : msg,
                ),
              );
            } else if (event.type === "error") {
              console.error("❌ Received error event:", event.data.error);
              setMessages((prev) =>
                prev.map((msg) =>
                  msg.id === assistantMessageId
                    ? {
                        ...msg,
                        content:
                          msg.content + "\n\n**Error:** " + event.data.error,
                      }
                    : msg,
                ),
              );
            }
          } catch (e) {
            console.error("Error parsing JSON chunk", e);
          }
        }
      }

      // Stream finished, extract task_summary and mark as completed
      setMessages(prev => prev.map(msg => {
        if (msg.id === assistantMessageId) {
          const match = msg.content.match(/<task_summary>(.*?)<\/task_summary>/s);
          if (match) {
            const summary = match[1].trim();
            const newContent = msg.content.replace(/<task_summary>.*?<\/task_summary>/s, "").trim();
            return {
              ...msg,
              content: newContent,
              status: "completed" as const,
              activities: [...(msg.activities || []), { type: "task_summary", content: summary }]
            };
          }
          return { ...msg, status: "completed" as const };
        }
        return msg;
      }));

    } catch (error: any) {
      // Check if this was an abort (user clicked stop)
      if (error.name === 'AbortError') {
        console.log("🛑 Generation aborted by user");
        // Message already marked as stopped by handleStop
        return;
      }
      
      console.error("Generation error:", error);
      setMessages(prev => prev.map(msg =>
        msg.id === assistantMessageId
          ? { ...msg, content: msg.content || "Sorry, something went wrong. Please try again.", status: "error" as const }
          : msg
      ));
    } finally {
      setIsLoading(false);
      abortControllerRef.current = null;
    }
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const formatTime = (date: Date) => {
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const minutes = Math.floor(diff / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return `${minutes}m ago`;
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return `${hours}h ago`;
    return date.toLocaleDateString();
  };

  return (
    <div className="flex h-full flex-col border-r border-white/5 bg-neutral-900/50 text-white">
      <div className="flex items-center gap-2 p-2 text-xs text-white/70">
        <Link
          to="/"
          className="cursor-pointer font-serif text-lg font-normal text-white"
        >
          Lua
        </Link>
        <div className="ml-auto flex items-center gap-1">
          {sandboxUrl && (
            <a
              href={sandboxUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="flex cursor-pointer items-center gap-1 rounded border border-green-500/30 bg-green-500/10 px-2.5 py-1 text-[10px] text-green-400 transition-colors hover:bg-green-500/20"
              title="Open Sandbox"
            >
              <ExternalLink className="h-3 w-3" />
              Preview
            </a>
          )}
          <button
            type="button"
            className="cursor-pointer rounded border border-white/15 bg-white/5 px-2.5 py-1 text-[10px] text-white transition-colors hover:bg-white/15"
            title="My Projects"
          >
            My Projects
          </button>
          <Link
            to="/settings"
            className="cursor-pointer rounded border border-white/15 bg-white/5 px-1 py-1 text-[10px] text-white transition-colors hover:bg-white/15"
            title="Settings"
          >
            <Settings className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
      {/* Project info section */}
      <div className="relative border-t border-b border-white/15">
        <button
          type="button"
          onClick={() => setShowProjectDetails(!showProjectDetails)}
          className="w-full cursor-pointer px-2 py-3 text-left transition-colors hover:bg-white/5"
        >
          <div className="flex items-center justify-between">
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-medium text-white">
                {projectInfo.name}
              </div>
              <div className="mt-0.5 text-[10px] text-white/50">
                Updated {projectInfo.lastUpdated}
              </div>
            </div>
            <ChevronDown
              className={clsx("h-4 w-4 text-white/50 transition-transform", {
                "rotate-180": showProjectDetails,
              })}
            />
          </div>
        </button>

        <AnimatePresence>
          {showProjectDetails && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="absolute top-full right-0 left-0 z-50 mx-1 mt-2 mr-1.5 overflow-hidden rounded-lg border border-white/15 bg-neutral-900 shadow-2xl"
            >
              {/* Header */}
              <div className="border-b border-white/10 p-3">
                <div className="flex items-start gap-3">
                  <div className="min-w-0 flex-1">
                    <h3 className="truncate text-sm font-semibold text-white">
                      {projectInfo.name}
                    </h3>
                    <p className="mt-0.5 text-[11px] font-light text-white/60">
                      {projectInfo.description}
                    </p>
                  </div>
                </div>
              </div>

              {/* Project details */}
              <div className="space-y-3 p-3">
                {/* Metadata */}
                <div className="grid grid-cols-2 gap-2">
                  <div className="flex items-center gap-2.5">
                    <Clock className="h-4 w-4 text-white/50" />
                    <div>
                      <div className="text-[9px] tracking-wide text-white/50 uppercase">
                        Updated
                      </div>
                      <div className="text-xs text-white/90">
                        {projectInfo.lastUpdated}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <Zap className="h-4 w-4 text-white/50" />
                    <div>
                      <div className="text-[9px] tracking-wide text-white/50 uppercase">
                        Tokens
                      </div>
                      <div className="text-xs text-white/90">
                        {projectInfo.tokensUsed}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Quick actions */}
              <div className="border-t border-white/10 p-2">
                <div className="grid grid-cols-4 gap-1">
                  <button className="flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded border border-white/10 bg-white/5 px-1.5 py-1 text-[10px] text-white shadow-sm transition-colors hover:bg-white/15 hover:text-white">
                    <Edit3 className="h-2.5 w-2.5" />
                    Rename
                  </button>
                  <button className="flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded border border-white/10 bg-white/5 px-1.5 py-1 text-[10px] text-white shadow-sm transition-colors hover:bg-white/15 hover:text-white">
                    <Users className="h-2.5 w-2.5" />
                    Share
                  </button>
                  <button className="flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded border border-white/10 bg-white/5 px-1.5 py-1 text-[10px] text-white shadow-sm transition-colors hover:bg-white/15 hover:text-white">
                    <Settings className="h-2.5 w-2.5" />
                    Settings
                  </button>
                  <button className="flex min-w-0 flex-1 cursor-pointer items-center justify-center gap-1.5 rounded border border-white/10 bg-red-500/5 px-1.5 py-1 text-[10px] text-white shadow-sm transition-colors hover:bg-red-500/20 hover:text-red-400">
                    <Trash2 className="h-2.5 w-2.5" />
                    Delete
                  </button>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Messages area */}
      <div
        ref={scrollerRef}
        className="scrollbar-thin scrollbar-track-transparent scrollbar-thumb-white/10 hover:scrollbar-thumb-white/20 flex-1 space-y-2 overflow-auto px-4 py-6"
        style={{
          scrollbarWidth: "thin",
          scrollbarColor: "rgba(255, 255, 255, 0.1) transparent",
        }}
      >
        {messages.map((msg) => (
          <div
            key={msg.id}
            className={clsx("flex flex-col", {
              "items-end": msg.role === "user",
              "items-start": msg.role === "assistant",
            })}
          >
            {/* Message bubble */}
            <div
              className={`max-w-[85%] ${msg.role === "user" ? "order-1" : ""}`}
            >
              <div
                className={clsx("rounded-2xl px-3 py-2", {
                  "bg-white text-black": msg.role === "user",
                  "border border-white/10 bg-white/5 text-white/95":
                    msg.role === "assistant",
                })}
              >
                {msg.content &&
                  (() => {
                    // Extract task_summary if present
                    const taskSummaryMatch = msg.content.match(
                      /<task_summary>([\s\S]*?)<\/task_summary>/,
                    );
                    if (taskSummaryMatch) {
                      return (
                        <div className="rounded border border-green-500/20 bg-green-500/10 p-3 text-xs leading-relaxed whitespace-pre-wrap text-green-400">
                          {taskSummaryMatch[1].trim()}
                        </div>
                      );
                    }
                    return (
                      <p className="text-xs leading-relaxed whitespace-pre-wrap">
                        {msg.content}
                      </p>
                    );
                  })()}

                {/* Activities (Todos, Tool Calls, Task Summary) */}
                {msg.activities &&
                  msg.activities.length > 0 &&
                  (() => {
                    // Only show the LAST todo activity (final state)
                    const todoActivities = msg.activities.filter(
                      (a) => a.type === "todo",
                    );
                    const lastTodoActivity =
                      todoActivities.length > 0
                        ? todoActivities[todoActivities.length - 1]
                        : null;

                    // Show all tool_call activities
                    const toolCallActivities = msg.activities.filter(
                      (a) => a.type === "tool_call",
                    );

                    return (
                      <div className="mt-4 space-y-4">
                        {/* Render last todo state only */}
                        {lastTodoActivity &&
                          Array.isArray(lastTodoActivity.content) && (
                            <div className="key={`todo-final`} text-xs">
                              <div className="space-y-2">
                                {lastTodoActivity.content.map(
                                  (todo: any, i: number) => (
                                    <div
                                      key={i}
                                      className="group flex items-start gap-3"
                                    >
                                      {todo.status === "completed" ? (
                                        <div className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-green-500/20 text-green-400">
                                          <CheckCircle2 className="h-3 w-3" />
                                        </div>
                                      ) : todo.status === "in_progress" ? (
                                        <div className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-blue-400">
                                          <Loader2 className="h-3 w-3 animate-spin" />
                                        </div>
                                      ) : (
                                        <div className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-white/20 transition-colors group-hover:border-white/40"></div>
                                      )}
                                      <span
                                        className={clsx(
                                          "leading-relaxed text-white/90",
                                          {
                                            "text-white/50 line-through":
                                              todo.status === "completed",
                                          },
                                        )}
                                      >
                                        {todo.content}
                                      </span>
                                    </div>
                                  ),
                                )}
                              </div>
                            </div>
                          )}

                        {/* Render all tool_call activities */}
                        {toolCallActivities.map((activity, idx) => (
                          <div key={`tool-${idx}`} className="text-xs">
                            {activity.type === "tool_call" && (
                              <div className="space-y-2">
                                {activity.content.tool ===
                                "createOrUpdateFiles" ? (
                                  <div className="space-y-2">
                                    {Array.isArray(activity.content.files) &&
                                      activity.content.files.map(
                                        (file: string, i: number) => (
                                          <div
                                            key={i}
                                            className="flex items-center gap-3 text-white/80"
                                          >
                                            <div className="flex h-4 w-4 shrink-0 items-center justify-center rounded bg-white/10 text-white/60">
                                              <FileCode className="h-3 w-3" />
                                            </div>
                                            <span className="font-mono text-[11px] text-blue-300">
                                              {file}
                                            </span>
                                            <span className="text-[10px] text-white/40">
                                              Created/Updated
                                            </span>
                                          </div>
                                        ),
                                      )}
                                  </div>
                                ) : activity.content.tool === "readFiles" ? (
                                  <div className="space-y-2">
                                    {Array.isArray(activity.content.files) &&
                                      activity.content.files.map(
                                        (file: string, i: number) => (
                                          <div
                                            key={i}
                                            className="flex items-center gap-3 text-white/80"
                                          >
                                            <div className="flex h-4 w-4 shrink-0 items-center justify-center rounded bg-white/10 text-white/60">
                                              <FileText className="h-3 w-3" />
                                            </div>
                                            <span className="font-mono text-[11px] text-yellow-300">
                                              {file}
                                            </span>
                                            <span className="text-[10px] text-white/40">
                                              Read
                                            </span>
                                          </div>
                                        ),
                                      )}
                                  </div>
                                ) : (
                                  <div className="flex items-center gap-3 text-white/60">
                                    <Terminal className="h-4 w-4" />
                                    {activity.type === "tool_call" &&
                                    typeof activity.content === "object" &&
                                    activity.content ? (
                                      <div className="rounded border border-white/10 bg-white/5 p-2 font-mono text-[10px]">
                                        <div className="flex items-center gap-2 text-white/50">
                                          <Terminal className="h-3 w-3" />
                                          <span>{activity.content.tool}</span>
                                        </div>
                                        {activity.content.files &&
                                          Array.isArray(
                                            activity.content.files,
                                          ) && (
                                            <div className="mt-1 space-y-0.5 pl-5 text-white/70">
                                              {activity.content.files.map(
                                                (file: string, i: number) => (
                                                  <div key={i}>{file}</div>
                                                ),
                                              )}
                                            </div>
                                          )}
                                      </div>
                                    ) : (
                                      <span className="font-mono text-[11px]">
                                        {JSON.stringify(activity.content)}
                                      </span>
                                    )}
                                  </div>
                                )}
                              </div>
                            )}
                            {activity.type === "task_summary" && (
                              <div className="mt-4 rounded-lg border border-green-500/20 bg-green-500/5 p-3">
                                <div className="mb-2 flex items-center gap-2 text-green-400">
                                  <CheckCheck className="h-4 w-4" />
                                  <span className="text-xs font-medium tracking-wider uppercase">
                                    Task Completed
                                  </span>
                                </div>
                                <p className="text-xs leading-relaxed text-white/80">
                                  {activity.content}
                                </p>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    );
                  })()}
              </div>
              {/* Timestamp and actions */}
              <div
                className={clsx("mt-1.5 flex items-center gap-2 px-2", {
                  "justify-end": msg.role === "user",
                  "justify-start": msg.role === "assistant",
                })}
              >
                <span className="text-[10px] text-white/40">
                  {formatTime(msg.timestamp)}
                </span>
                {msg.role === "assistant" &&
                  msg.id ===
                    messages.filter((m) => m.role === "assistant").pop()
                      ?.id && (
                    <button
                      type="button"
                      className="cursor-pointer rounded p-0.5 text-white/40 transition-colors hover:bg-white/10 hover:text-white/70"
                      title="Regenerate response"
                    >
                      <RotateCcw className="h-3 w-3" />
                    </button>
                  )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Input area */}
      <div className="border-t border-white/10 p-2">
        <div className="flex w-full flex-col gap-2 rounded-2xl border border-white/10 bg-white/5 p-1.5 transition-all duration-150 ease-in-out focus-within:border-white/20 hover:border-white/20">
          <textarea
            ref={textareaRef}
            className="flex max-h-24 min-h-10 w-full resize-none border-none bg-transparent px-2 py-2 text-xs text-white placeholder:text-white/60 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
            placeholder="Describe what you want to build..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            disabled={isLoading}
            rows={1}
          />
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={isLoading}
              className="inline-flex h-7 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-white/10 bg-white/10 px-2 py-1 text-[10px] font-medium whitespace-nowrap text-white shadow-sm transition-all duration-150 ease-in-out hover:bg-white/15 hover:brightness-95 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Zap className="h-3 w-3 shrink-0 text-white" />
              <span className="hidden md:flex">Library</span>
            </button>
            <div className="ml-auto flex items-center gap-1.5">
              {isLoading ? (
                <button
                  onClick={handleStop}
                  type="button"
                  className="flex h-7 items-center justify-center gap-1 rounded-full bg-red-500 px-2.5 text-white transition-all duration-150 ease-in-out hover:bg-red-600 focus-visible:outline-none"
                  title="Stop generation"
                >
                  <Square className="h-3 w-3 shrink-0 fill-current" />
                  <span className="text-[10px] font-medium">Stop</span>
                </button>
              ) : (
                <button
                  onClick={() => handleSend()}
                  disabled={!input.trim()}
                  type="button"
                  className="flex h-7 w-7 items-center justify-center rounded-full bg-white text-black transition-all duration-150 ease-in-out hover:brightness-95 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ArrowUp className="h-3.5 w-3.5 shrink-0 text-black" />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
