import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { projectsApi } from "~/api/endpoints/projects";
import { jobsApi } from "~/api/endpoints/jobs";
import type { Message, TodoItem, Activity } from "../types";

interface UseChatProps {
  projectId?: string;
  userId?: string;
  onFileCreate: (file: { path: string; content: string }) => void;
  onSandboxUrlChange: (url: string) => void;
}

export function useChat({ projectId, userId, onFileCreate, onSandboxUrlChange }: UseChatProps) {
  const navigate = useNavigate();
  
  const [messages, setMessages] = useState<Message[]>([
  ]);
  const [chatInput, setChatInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const [activeTasks, setActiveTasks] = useState<TodoItem[]>([]);
  
  const eventSourceRef = useRef<EventSource | null>(null);

  // Helper function to show inline file activity (DRY)
  const showFileActivity = (messageId: string, toolName: string, args: any) => {
    if (toolName === "createOrUpdateFiles" && args.files) {
      const fileNames = args.files.map((f: any) => f.path.split('/').pop()).join(', ');
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === messageId
            ? { ...msg, content: msg.content + `\n✓ Created ${args.files.length} file(s): ${fileNames}` }
            : msg,
        ),
      );
    } else if (toolName === "readFiles" && args.paths) {
      const fileNames = args.paths.map((p: string) => p.split('/').pop()).join(', ');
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
              timestamp: new Date(msg.createdAt || msg.created_at || Date.now()),
              activities: (msg.activities || []).map((act: any) => ({
                type: act.type,
                content: act.content,
              })),
              status: "completed" as const,
            }));
            setMessages(loadedMessages);
          }
        } catch (error) {
          // Failed to load conversation history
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
        
        if (data.active_job && ["PENDING", "RUNNING"].includes(data.active_job.status)) {
          setCurrentJobId(data.active_job.job_id);
          setIsLoading(true);
          
          const assistantMessageId = `job-${data.active_job.job_id}`;
          if (!messages.find(m => m.id === assistantMessageId)) {
            setMessages(prev => [...prev, {
              id: assistantMessageId,
              role: "assistant",
              content: data.active_job.current_step || "Resuming generation...",
              timestamp: new Date(data.active_job.created_at),
              activities: [],
              status: "generating",
            }]);
          }
          
          subscribeToJob(data.active_job.job_id, assistantMessageId);
        }
      } catch (err) {
        // Error checking for active job
      }
    };
    
    checkActiveJob();
  }, [projectId, userId]);

  const updateActivity = (messageId: string, type: Activity["type"], content: any) => {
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
      const message = log.model?.messages?.[0];
      if (!message) return;

      if (message.tool_calls && message.tool_calls.length > 0) {
        message.tool_calls.forEach((toolCall: any) => {
          const args = toolCall.args;

          if (toolCall.name === "write_todos") {
            const todos: TodoItem[] = (args.todos || []).map((t: any, i: number) => ({
              id: `${messageId}-${i}`,
              label: t.task || t.label || t,
              status: t.status === "done" ? "done" : "pending",
            }));
            setActiveTasks(todos);
          } else if (toolCall.name === "createOrUpdateFiles") {
            if (args.files) {
              args.files.forEach((f: any) => {
                onFileCreate({ path: f.path, content: f.content });
              });
            }
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => ({ path: f.path, action: "created" })),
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
      }
      else if (message.additional_kwargs?.function_call) {
        const functionCall = message.additional_kwargs.function_call;
        try {
          const args = JSON.parse(functionCall.arguments);

          if (functionCall.name === "write_todos") {
            const todos: TodoItem[] = (args.todos || []).map((t: any, i: number) => ({
              id: `${messageId}-${i}`,
              label: t.task || t.label || t,
              status: t.status === "done" ? "done" : "pending",
            }));
            setActiveTasks(todos);
          } else if (functionCall.name === "createOrUpdateFiles") {
            if (args.files) {
              args.files.forEach((f: any) => {
                onFileCreate({ path: f.path, content: f.content });
              });
            }
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => ({ path: f.path, action: "created" })),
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
          // Error parsing function arguments
        }
      }
    });
  };

  const subscribeToJob = (jobId: string, assistantMessageId: string) => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }
    
    const streamUrl = jobsApi.getStreamUrl(jobId);
    const eventSource = new EventSource(streamUrl, {
      withCredentials: true,
    });
    
    eventSourceRef.current = eventSource;
    
    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        
        if (data.type === "heartbeat" || data.type === "status") return;
        
        if (data.type === "sandbox_url") {
          onSandboxUrlChange(data.data.url);
        } else if (data.type === "interaction_log") {
          if (data.data) {
            processInteractionLog([data.data], assistantMessageId);

            const modelMsg = data.data?.model?.messages?.[0];
            let textContent = "";

            if (modelMsg?.content) {
              if (typeof modelMsg.content === "string") {
                textContent = modelMsg.content;
              } else if (Array.isArray(modelMsg.content)) {
                textContent = modelMsg.content
                  .filter((c: any) => c.type === "text")
                  .map((c: any) => c.text)
                  .join("");
              }
            }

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
        } else if (data.type === "content" && data.data?.text) {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: msg.content + data.data.text }
                : msg,
            ),
          );
        } else if (data.type === "error" || data.type === "failed") {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: msg.content + "\n\n**Error:** " + data.data.error, status: "error" as const }
                : msg,
            ),
          );
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "completed") {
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
          setActiveTasks(prev => prev.map(t => ({ ...t, status: "done" as const })));
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        } else if (data.type === "cancelled") {
          setMessages(prev => prev.map(msg =>
            msg.id === assistantMessageId
              ? { ...msg, status: "stopped" as const }
              : msg
          ));
          eventSource.close();
          setIsLoading(false);
          setCurrentJobId(null);
        }
      } catch (e) {
        // Error parsing job event
      }
    };
    
    eventSource.onerror = () => {
      eventSource.close();
      if (isLoading && currentJobId) {
        setTimeout(() => {
          if (currentJobId) {
            subscribeToJob(currentJobId, assistantMessageId);
          }
        }, 2000);
      }
    };
  };

  const handleSend = async (textOverride?: string, selectedComponents?: any[]) => {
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

    try {
      let projectIdToUse = projectId;
      if (!projectIdToUse && userId) {
        try {
          const newProject = await projectsApi.create({
            user_id: userId,
            name: textToSend.slice(0, 50) + (textToSend.length > 50 ? "..." : ""),
            description: textToSend.slice(0, 200)
          });
          
          projectIdToUse = newProject.id;
          navigate(`/editor?projectId=${newProject.id}`, { replace: true });
        } catch (err) {
          throw new Error("Failed to create project");
        }
      }
      
      const conversationHistory = messages
        .filter(m => m.id !== 'welcome' && m.content.trim())
        .map(m => ({ role: m.role, content: m.content }));
      
      const job = await jobsApi.create({
        prompt: textToSend,
        project_id: projectIdToUse!,
        conversation_history: conversationHistory,
        selected_components: selectedComponents
      });

      setCurrentJobId(job.job_id);
      subscribeToJob(job.job_id, assistantMessageId);

    } catch (error: any) {
      setMessages(prev => prev.map(msg =>
        msg.id === assistantMessageId
          ? { ...msg, content: error.message || "Sorry, something went wrong. Please try again.", status: "error" as const }
          : msg
      ));
      setIsLoading(false);
    }
  };

  const handleStop = async () => {
    if (currentJobId) {
      try {
        await jobsApi.cancel(currentJobId);
      } catch (err) {
        console.error("Error cancelling job:", err);
      }
    }
    
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    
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
    handleStop
  };
}
