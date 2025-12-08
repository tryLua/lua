import { useEffect, useState, useRef } from "react";
import {
  Bell,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Code2,
  FileCode2,
  Folder,
  Library,
  ListTodo,
  Monitor,
  Settings,
  CornerDownLeft,
  X,
  User,
  LogOut,
  CreditCard,
  Sparkles,
  FileText,
  FilePlus,
  Loader2,
  Square,
} from "lucide-react";
import { cn } from "../lib/utils";
import { Link, useNavigate, useSearchParams } from "react-router";
import { usePromptStore } from "../stores/prompt-store";
import { authClient } from "~/utils/auth-client";
import { getApiUrl } from "~/utils/config";

// --- Types ---

type ViewMode = "code" | "preview";

type Activity = {
  type: "todo" | "tool_call" | "task_summary";
  content: any;
};

interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  activities?: Activity[];
  status?: "generating" | "completed" | "stopped" | "error";
}

interface TodoItem {
  id: string;
  label: string;
  status: "done" | "pending";
}

interface FileNode {
  id: string;
  name: string;
  path: string;
  type: "file" | "folder";
  content?: string;
  isOpen?: boolean;
  children?: FileNode[];
}

// --- Props ---

interface EditorWorkspaceProps {
  projectId?: string;
  initialFiles?: { path: string; content: string }[];
  sandboxUrl?: string | null;
  onSandboxUrlChange?: (url: string) => void;
  isLoadingPreview?: boolean;
}

// --- Monaco Config ---

type MonacoEditorComponent = typeof import("@monaco-editor/react").default;

const editorOptions = {
  readOnly: false,
  minimap: { enabled: false },
  scrollBeyondLastLine: false,
  smoothScrolling: true,
  fontSize: 12,
  fontFamily: "JetBrains Mono,Menlo,Consolas,monospace",
  contextmenu: false,
  automaticLayout: true,
  renderLineHighlight: "none" as const,
  occurrencesHighlight: "off" as const,
  lineNumbersMinChars: 3,
  padding: { top: 16, bottom: 16 },
};

const getMonacoConfig = (fileName?: string) => {
  if (!fileName) {
    return { language: "plaintext", path: "file.txt" };
  }

  const ext = fileName.split(".").pop()?.toLowerCase();
  switch (ext) {
    case "tsx":
    case "ts":
      return { language: "typescript", path: fileName };
    case "jsx":
    case "js":
      return { language: "javascript", path: fileName };
    case "json":
      return { language: "json", path: fileName };
    case "css":
      return { language: "css", path: fileName };
    case "html":
      return { language: "html", path: fileName };
    case "md":
    case "mdx":
      return { language: "markdown", path: fileName };
    default:
      return { language: "plaintext", path: fileName };
  }
};

// --- Helper: Build file tree from flat paths ---

function buildFileTree(files: { path: string; content: string }[]): FileNode[] {
  const root: FileNode[] = [];
  
  for (const file of files) {
    const parts = file.path.split("/").filter(Boolean);
    let currentLevel = root;
    let currentPath = "";
    
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      const isFile = i === parts.length - 1;
      
      let existing = currentLevel.find(n => n.name === part);
      
      if (!existing) {
        existing = {
          id: currentPath,
          name: part,
          path: currentPath,
          type: isFile ? "file" : "folder",
          content: isFile ? file.content : undefined,
          isOpen: true,
          children: isFile ? undefined : [],
        };
        currentLevel.push(existing);
      } else if (isFile) {
        existing.content = file.content;
      }
      
      if (!isFile && existing.children) {
        currentLevel = existing.children;
      }
    }
  }
  
  return root;
}

// --- Main Component ---

export default function EditorWorkspace({
  projectId: initialProjectId,
  initialFiles = [],
  sandboxUrl: externalSandboxUrl,
  onSandboxUrlChange,
  isLoadingPreview: externalIsLoadingPreview = false,
}: EditorWorkspaceProps) {
  // --- Navigation & Search Params ---
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { prompt, setPrompt } = usePromptStore();

  // --- Auth ---
  const { data: session } = authClient.useSession();

  // --- View State ---
  const [mode, setMode] = useState<ViewMode>("code");
  const [isTodoOpen, setIsTodoOpen] = useState(true);
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // --- Project State ---
  const [currentProjectId, setCurrentProjectId] = useState<string | undefined>(initialProjectId);

  // --- Chat State ---
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "welcome",
      role: "assistant",
      content: "Welcome to Lua — your assistant is ready to help you build anything.",
      timestamp: new Date(),
      status: "completed",
    },
  ]);
  const [chatInput, setChatInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [currentJobId, setCurrentJobId] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const hasStartedRef = useRef(false);

  // --- Active Tasks (Pinned) ---
  const [activeTasks, setActiveTasks] = useState<TodoItem[]>([]);

  // --- File System State ---
  const [fileTree, setFileTree] = useState<FileNode[]>([]);
  const [openFiles, setOpenFiles] = useState<string[]>([]);
  const [activeFileId, setActiveFileId] = useState<string>("");
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(externalSandboxUrl || null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(externalIsLoadingPreview);

  // --- Monaco Editor ---
  const [MonacoEditor, setMonacoEditor] = useState<MonacoEditorComponent | null>(null);

  // --- Sync external loading state ---
  useEffect(() => {
    setIsPreviewLoading(externalIsLoadingPreview);
  }, [externalIsLoadingPreview]);

  // --- Sync external sandbox URL prop ---
  useEffect(() => {
    if (externalSandboxUrl) {
      setSandboxUrl(externalSandboxUrl);
    }
  }, [externalSandboxUrl]);

  // --- Initialize files from props ---
  useEffect(() => {
    if (initialFiles.length > 0) {
      const tree = buildFileTree(initialFiles);
      setFileTree(tree);
      
      // Open first file
      if (initialFiles[0]) {
        const firstPath = initialFiles[0].path;
        setOpenFiles([firstPath]);
        setActiveFileId(firstPath);
      }
    }
  }, [initialFiles]);

  // --- Load Monaco ---
  useEffect(() => {
    let isMounted = true;
    import("@monaco-editor/react")
      .then((mod) => {
        if (isMounted) {
          setMonacoEditor(() => mod.default);
        }
      })
      .catch((error) => {
        console.error("Failed to load Monaco editor", error);
      });
    return () => {
      isMounted = false;
    };
  }, []);

  // --- Close user menu on click outside ---
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setIsUserMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // --- Auto-scroll chat ---
  useEffect(() => {
    if (scrollerRef.current) {
      scrollerRef.current.scrollTo({
        top: scrollerRef.current.scrollHeight,
        behavior: "smooth",
      });
    }
  }, [messages]);

  // --- Auto-start if prompt exists ---
  useEffect(() => {
    const urlPrompt = searchParams.get("prompt");
    const promptToUse = urlPrompt || prompt;
    
    if (promptToUse && !hasStartedRef.current && session?.user?.id) {
      hasStartedRef.current = true;
      handleSend(promptToUse);
      if (prompt) setPrompt("");
    }
  }, [prompt, searchParams, session, setPrompt]);

  // --- Check for active job on page load (reconnection support) ---
  useEffect(() => {
    const checkActiveJob = async () => {
      if (!currentProjectId || !session?.user?.id) return;
      
      const apiUrl = getApiUrl();
      
      try {
        const response = await fetch(`${apiUrl}/api/projects/${currentProjectId}/active-job`, {
          credentials: "include",
        });
        
        if (response.ok) {
          const data = await response.json();
          if (data.active_job && ["PENDING", "RUNNING"].includes(data.active_job.status)) {
            // Found active job, reconnecting
            setCurrentJobId(data.active_job.job_id);
            setIsLoading(true);
            
            // Create assistant message for ongoing job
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
            
            // Subscribe to job events
            subscribeToJob(data.active_job.job_id, assistantMessageId);
          }
        }
      } catch (err) {
        // Error checking for active job
      }
    };
    
    checkActiveJob();
  }, [currentProjectId, session?.user?.id]);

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
    if (currentProjectId) {
      const fetchMessages = async () => {
        try {
          const apiUrl = getApiUrl();
          const response = await fetch(`${apiUrl}/api/projects/${currentProjectId}/messages`, {
            credentials: "include",
          });
          if (response.ok) {
            const data = await response.json();
            
            // Handle both old (array) and new (pagination object) response formats
            const history = Array.isArray(data) ? data : (data.messages || []);
            
            if (Array.isArray(history) && history.length > 0) {
              const loadedMessages: Message[] = history.map((msg: any) => ({
                id: msg.id || crypto.randomUUID(),
                role: msg.role,
                content: msg.content,
                timestamp: new Date(msg.createdAt || msg.created_at || Date.now()),
                // Map activities from backend format { id, messageId, type, content } 
                // to frontend format { type, content }
                activities: (msg.activities || []).map((act: any) => ({
                  type: act.type,
                  content: act.content,
                })),
                status: "completed" as const,
              }));
              setMessages(loadedMessages);
            }
          }
        } catch (error) {
          // Failed to load conversation history
        }
      };
      fetchMessages();
    }
  }, [currentProjectId]);

  // --- File helpers ---
  const getFileById = (nodes: FileNode[], id: string): FileNode | undefined => {
    for (const node of nodes) {
      if (node.id === id || node.path === id) return node;
      if (node.children) {
        const found = getFileById(node.children, id);
        if (found) return found;
      }
    }
    return undefined;
  };

  const activeFileNode = getFileById(fileTree, activeFileId);

  const getFilePath = (nodes: FileNode[], id: string, breadcrumbs: string[] = []): string | null => {
    for (const node of nodes) {
      const currentTrail = [...breadcrumbs, node.name];
      if (node.id === id || node.path === id) {
        return currentTrail.join(" / ");
      }
      if (node.children) {
        const found = getFilePath(node.children, id, currentTrail);
        if (found) return found;
      }
    }
    return null;
  };

  const activeFilePath = activeFileId ? getFilePath(fileTree, activeFileId) : null;
  const activeFileLanguage = activeFileNode?.name.split(".").pop()?.toUpperCase();
  const monacoConfig = getMonacoConfig(activeFileNode?.name);

  const handleFileClick = (file: FileNode) => {
    if (file.type === "folder") return;
    if (!openFiles.includes(file.path)) {
      setOpenFiles([...openFiles, file.path]);
    }
    setActiveFileId(file.path);
  };

  const closeFile = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    const newOpen = openFiles.filter((fid) => fid !== id);
    setOpenFiles(newOpen);
    if (activeFileId === id && newOpen.length > 0) {
      setActiveFileId(newOpen[newOpen.length - 1]);
    } else if (newOpen.length === 0) {
      setActiveFileId("");
    }
  };

  // --- Update file in tree ---
  const updateFileInTree = (path: string, content: string) => {
    const updateNode = (nodes: FileNode[]): FileNode[] => {
      return nodes.map(node => {
        if (node.path === path) {
          return { ...node, content };
        }
        if (node.children) {
          return { ...node, children: updateNode(node.children) };
        }
        return node;
      });
    };
    setFileTree(prev => updateNode(prev));
  };

  // --- Add file to tree ---
  const addFileToTree = (file: { path: string; content: string }) => {
    const existingFile = getFileById(fileTree, file.path);
    if (existingFile) {
      updateFileInTree(file.path, file.content);
    } else {
      // Rebuild tree with new file
      const allFiles: { path: string; content: string }[] = [];
      
      const collectFiles = (nodes: FileNode[]) => {
        for (const node of nodes) {
          if (node.type === "file" && node.content !== undefined) {
            allFiles.push({ path: node.path, content: node.content });
          }
          if (node.children) {
            collectFiles(node.children);
          }
        }
      };
      collectFiles(fileTree);
      allFiles.push(file);
      
      setFileTree(buildFileTree(allFiles));
    }
    
    // Open the file
    if (!openFiles.includes(file.path)) {
      setOpenFiles(prev => [...prev, file.path]);
    }
    setActiveFileId(file.path);
  };

  // --- Process interaction logs (todos, files) ---
  const processInteractionLog = (logs: any[], messageId: string) => {
    logs.forEach((log) => {
      const message = log.model?.messages?.[0];
      if (!message) return;

      // Handle Tool Calls
      if (message.tool_calls && message.tool_calls.length > 0) {
        message.tool_calls.forEach((toolCall: any) => {
          const args = toolCall.args;

          if (toolCall.name === "write_todos") {
            // Update pinned active tasks
            const todos: TodoItem[] = (args.todos || []).map((t: any, i: number) => ({
              id: `${messageId}-${i}`,
              label: t.task || t.label || t,
              status: t.status === "done" ? "done" : "pending",
            }));
            setActiveTasks(todos);
          } else if (toolCall.name === "createOrUpdateFiles") {
            // Add files to tree
            if (args.files) {
              args.files.forEach((f: any) => {
                addFileToTree({ path: f.path, content: f.content });
              });
            }
            // Update message activity for file badges
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => ({ path: f.path, action: "created" })),
            });
          } else if (toolCall.name === "readFiles") {
            updateActivity(messageId, "tool_call", {
              tool: "readFiles",
              files: args.paths || [],
            });
          }
        });
      }
      // Handle Legacy Function Call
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
                addFileToTree({ path: f.path, content: f.content });
              });
            }
            updateActivity(messageId, "tool_call", {
              tool: "createOrUpdateFiles",
              files: args.files.map((f: any) => ({ path: f.path, action: "created" })),
            });
          }
        } catch (e) {
          // Error parsing function arguments
        }
      }
    });
  };

  const updateActivity = (messageId: string, type: Activity["type"], content: any) => {
    setMessages((prev) =>
      prev.map((msg) => {
        if (msg.id !== messageId) return msg;
        const existingActivities = msg.activities || [];
        
        if (type === "tool_call") {
          // Append to existing tool calls
          return {
            ...msg,
            activities: [...existingActivities, { type, content }],
          };
        }
        
        return {
          ...msg,
          activities: [...existingActivities, { type, content }],
        };
      }),
    );
  };

  // --- Subscribe to job events (SSE) ---
  const subscribeToJob = (jobId: string, assistantMessageId: string) => {
    // Close existing connection
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }
    
    const apiUrl = getApiUrl();
    const eventSource = new EventSource(`${apiUrl}/api/jobs/${jobId}/stream`, {
      withCredentials: true,
    });
    
    eventSourceRef.current = eventSource;
    
    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        
        // Handle different event types
        if (data.type === "heartbeat") {
          // Keep-alive, ignore
          return;
        }
        
        if (data.type === "status") {
          // Status update
          return;
        }
        
        if (data.type === "sandbox_url") {
          setSandboxUrl(data.data.url);
          if (onSandboxUrlChange) {
            onSandboxUrlChange(data.data.url);
          }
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
        } else if (data.type === "billing" || data.type === "billing_final") {
          // Billing events - could update UI to show credits
        }
      } catch (e) {
        // Error parsing job event
      }
    };
    
    eventSource.onerror = () => {
      eventSource.close();
      
      // Auto-reconnect after 2 seconds if still loading
      if (isLoading && currentJobId) {
        setTimeout(() => {
          if (currentJobId) {
            subscribeToJob(currentJobId, assistantMessageId);
          }
        }, 2000);
      }
    };
  };

  // --- Send message (Job-based) ---
  const handleSend = async (textOverride?: string) => {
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
      const apiUrl = getApiUrl();
      
      // Create project if needed
      let projectIdToUse = currentProjectId;
      if (!projectIdToUse && session?.user?.id) {
        try {
          const createProjectRes = await fetch(`${apiUrl}/api/projects`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: 'include',
            body: JSON.stringify({
              user_id: session.user.id,
              name: textToSend.slice(0, 50) + (textToSend.length > 50 ? "..." : ""),
              description: textToSend.slice(0, 200)
            }),
          });
          
          if (createProjectRes.ok) {
            const newProject = await createProjectRes.json();
            projectIdToUse = newProject.id;
            setCurrentProjectId(newProject.id);
            navigate(`/editor?projectId=${newProject.id}`, { replace: true });
          } else {
            throw new Error("Failed to create project");
          }
        } catch (err) {
          throw err;
        }
      }
      
      const conversationHistory = messages
        .filter(m => m.id !== 'welcome' && m.content.trim())
        .map(m => ({ role: m.role, content: m.content }));
      
      // Create job (returns immediately)
      const jobResponse = await fetch(`${apiUrl}/api/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: 'include',
        body: JSON.stringify({
          prompt: textToSend,
          project_id: projectIdToUse,
          conversation_history: conversationHistory
        }),
      });

      if (!jobResponse.ok) {
        const error = await jobResponse.json();
        if (error.detail?.error === "insufficient_credits") {
          throw new Error(`Insufficient credits: need ${error.detail.required?.toFixed(2)}, have ${error.detail.available?.toFixed(2)}`);
        }
        throw new Error(error.detail || "Failed to create job");
      }

      const job = await jobResponse.json();
      console.log("📋 Job created:", job.job_id);
      setCurrentJobId(job.job_id);
      
      // Subscribe to job events via SSE
      subscribeToJob(job.job_id, assistantMessageId);

    } catch (error: any) {
      console.error("Generation error:", error);
      setMessages(prev => prev.map(msg =>
        msg.id === assistantMessageId
          ? { ...msg, content: error.message || "Sorry, something went wrong. Please try again.", status: "error" as const }
          : msg
      ));
      setIsLoading(false);
    }
  };

  // --- Stop generation ---
  const handleStop = async () => {
    if (currentJobId) {
      const apiUrl = getApiUrl();
      try {
        await fetch(`${apiUrl}/api/jobs/${currentJobId}/cancel`, {
          method: "POST",
          credentials: 'include',
        });
        console.log("🛑 Cancel request sent");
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

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  // --- Render ---
  return (
    <div className="flex h-screen w-full bg-black text-neutral-200 overflow-hidden font-sans">
      {/* --- LEFT SIDEBAR --- */}
      <aside className="flex w-96 flex-col border-r border-neutral-800 bg-neutral-950">
        {/* Header */}
        <div className="flex px-4 h-12 border-b border-neutral-800 items-center justify-between cursor-pointer group">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="font-serif text-lg tracking-wide text-neutral-100 group-hover:text-white transition-colors">
              Lua
            </span>
          </Link>
        </div>

        {/* Project Info */}
        <div className="flex flex-col gap-3 bg-neutral-950">
          <div className="flex items-center justify-between border-b border-neutral-800 bg-neutral-900/30 py-2.5 px-3 cursor-pointer hover:bg-neutral-900 transition-all group">
            <div className="flex items-center gap-2.5">
              <div className="flex items-center gap-3">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-linear-to-br overflow-hidden from-neutral-800 to-neutral-900 border border-neutral-700/50 shadow-inner">
                  <img src="https://api.dicebear.com/9.x/glass/svg" alt="avatar" />
                </div>
              </div>
              <div className="flex flex-col">
                <span className="text-xs mt-px font-semibold text-neutral-200 leading-tight group-hover:text-white">
                  {currentProjectId ? "Project" : "New Project"}
                </span>
                <span className="text-[10px] mt-px text-neutral-500 font-medium">
                  {session?.user?.name || "Guest"}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Chat History */}
        <div ref={scrollerRef} className="flex-1 overflow-y-auto px-4 py-4 scrollbar-thin scrollbar-thumb-neutral-800">
          <div className="space-y-6">
            {messages.map((msg) => (
              <ChatBubble key={msg.id} message={msg} onFileClick={handleFileClick} fileTree={fileTree} />
            ))}
            {isLoading && (
              <div className="flex items-center gap-2 text-neutral-500 text-xs">
                <Loader2 className="h-3 w-3 animate-spin" />
                <span>Generating...</span>
                <button
                  onClick={handleStop}
                  className="ml-auto flex items-center gap-1 text-red-400 hover:text-red-300 cursor-pointer"
                >
                  <Square className="h-3 w-3" />
                  Stop
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Bottom Section: Tasks & Input */}
        <div className="border-t border-neutral-800 bg-neutral-950">
          {/* Pinned Todo Panel */}
          {activeTasks.length > 0 && (
            <div className="border-b border-neutral-800">
              <button
                onClick={() => setIsTodoOpen(!isTodoOpen)}
                className={cn(
                  "flex w-full items-center justify-between px-4 py-2 text-[10px] font-bold tracking-wider text-neutral-500 hover:bg-neutral-900 transition-colors uppercase cursor-pointer",
                  isTodoOpen && "border-b border-neutral-800/80"
                )}
              >
                <div className="flex items-center gap-2">
                  <ListTodo className="h-3.5 w-3.5" />
                  <span className="leading-none">Active Tasks</span>
                </div>
                {isTodoOpen ? (
                  <ChevronDown className="h-3.5 w-3.5" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5" />
                )}
              </button>

              {isTodoOpen && (
                <div className="px-2 py-1.5">
                  <ul className="space-y-0.5">
                    {activeTasks.map((todo) => (
                      <li
                        key={todo.id}
                        className="group flex items-center gap-3 rounded-md px-2 py-1.5 hover:bg-neutral-900 transition-colors cursor-pointer"
                      >
                        {todo.status === "done" ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />
                        ) : (
                          <Circle className="h-3.5 w-3.5 text-neutral-500 group-hover:text-neutral-300 animate-pulse" />
                        )}
                        <span
                          className={cn(
                            "text-xs",
                            todo.status === "done"
                              ? "text-neutral-500 line-through"
                              : "text-neutral-400 group-hover:text-neutral-300"
                          )}
                        >
                          {todo.label}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Chat Input Area */}
          <div className="p-3">
            <div className="relative flex flex-col gap-2 rounded-xl border border-neutral-800 bg-neutral-900/30 p-2 focus-within:border-neutral-700 focus-within:bg-neutral-900/50 focus-within:shadow-md transition-all">
              <textarea
                ref={textareaRef}
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                onKeyDown={onKeyDown}
                placeholder="Ask Lua to edit or generate code..."
                disabled={isLoading}
                className="w-full resize-none bg-transparent px-2 py-1 text-xs text-neutral-200 placeholder:text-neutral-600 focus:outline-none min-h-10 disabled:opacity-50"
              />
              <div className="flex items-center justify-between px-1 pt-1">
                <button className="flex items-center gap-1.5 rounded-md bg-neutral-800/50 px-2 py-1 text-[10px] font-medium text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200 transition-colors border border-neutral-800/50 hover:border-neutral-700 cursor-pointer">
                  <Library className="h-3 w-3" />
                  Library
                </button>
                <button
                  onClick={() => handleSend()}
                  disabled={!chatInput || isLoading}
                  className={cn(
                    "flex h-6 w-6 items-center justify-center rounded-md transition-all",
                    chatInput && !isLoading
                      ? "bg-neutral-200 text-black hover:bg-white shadow-sm cursor-pointer"
                      : "bg-neutral-800 text-neutral-500 cursor-not-allowed"
                  )}
                >
                  <CornerDownLeft className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </aside>

      {/* --- RIGHT MAIN: Workspace --- */}
      <main className="flex flex-1 flex-col bg-neutral-950">
        {/* Header */}
        <header className="flex h-12 shrink-0 items-center justify-between border-b border-neutral-800 px-4 bg-neutral-950">
          {/* Mode Switcher */}
          <div className="flex items-center gap-1 bg-neutral-900/50 p-0.5 rounded-lg border border-neutral-800/60">
            <button
              onClick={() => setMode("code")}
              className={cn(
                "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all cursor-pointer",
                mode === "code"
                  ? "bg-neutral-800 border border-neutral-700/80 text-white shadow-sm"
                  : "text-neutral-500 hover:text-neutral-300 border border-transparent"
              )}
            >
              <Code2 className="h-3 w-3" />
              Code
            </button>
            <button
              onClick={() => setMode("preview")}
              className={cn(
                "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all cursor-pointer",
                mode === "preview"
                  ? "bg-neutral-800 border border-neutral-700/80 text-white shadow-sm"
                  : "text-neutral-500 hover:text-neutral-300 border border-transparent"
              )}
            >
              <Monitor className="h-3 w-3" />
              Preview
            </button>
          </div>

          {/* Right Side Controls */}
          <div className="flex items-center gap-2">
            <div className="hidden sm:flex h-8 items-center gap-0.5 rounded-md border border-neutral-800 bg-neutral-900/50 p-1">
              <button
                className="flex aspect-square h-full items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200 cursor-pointer"
                aria-label="Notifications"
              >
                <Bell className="h-3.5 w-3.5" />
              </button>
              <div className="h-3 w-px bg-neutral-800 mx-0.5" />
              <Link
                to="/settings"
                className="flex aspect-square h-full items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200 cursor-pointer"
                aria-label="Settings"
              >
                <Settings className="h-3.5 w-3.5" />
              </Link>
            </div>

            {/* User Profile Dropdown */}
            <div className="relative" ref={userMenuRef}>
              <button
                onClick={() => setIsUserMenuOpen(!isUserMenuOpen)}
                className={cn(
                  "flex h-8 items-center gap-2 rounded-md border border-neutral-800 bg-neutral-900/50 pl-1.5 pr-2.5 transition-all cursor-pointer",
                  isUserMenuOpen ? "bg-neutral-800 border-neutral-700" : "hover:bg-neutral-900"
                )}
              >
                <div className="flex h-5 w-5 items-center justify-center overflow-hidden rounded-sm bg-neutral-800 border border-neutral-700/50">
                  {session?.user?.image ? (
                    <img src={session.user.image} alt="User" className="h-full w-full object-cover" />
                  ) : (
                    <User className="h-3 w-3 text-neutral-400" />
                  )}
                </div>
                <div className="flex flex-col items-start">
                  <span className="text-[11px] font-medium text-neutral-200 leading-none">
                    {session?.user?.name || "Guest"}
                  </span>
                </div>
                <ChevronDown
                  className={cn(
                    "ml-0.5 h-3 w-3 text-neutral-500 transition-transform",
                    isUserMenuOpen && "rotate-180"
                  )}
                />
              </button>

              {isUserMenuOpen && (
                <div className="absolute right-0 top-full mt-2 w-56 rounded-lg border border-neutral-800 bg-neutral-900 shadow-lg shadow-black/50 z-50 overflow-hidden animate-in fade-in zoom-in-95 duration-100">
                  <div className="p-2 border-b border-neutral-800">
                    <div className="text-xs font-medium text-neutral-200">{session?.user?.name || "Guest"}</div>
                    <div className="text-[10px] text-neutral-500">{session?.user?.email || ""}</div>
                  </div>
                  <div className="p-1">
                    <Link to="/settings" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                      <User className="h-3.5 w-3.5 text-neutral-500" />
                      Profile
                    </Link>
                    <Link to="/settings" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                      <CreditCard className="h-3.5 w-3.5 text-neutral-500" />
                      Billing & Plans
                    </Link>
                    <button className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                      <Sparkles className="h-3.5 w-3.5 text-neutral-500" />
                      Feature Preview
                    </button>
                  </div>
                  <div className="p-1 border-t border-neutral-800">
                    <button
                      onClick={() => authClient.signOut()}
                      className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-red-400 hover:bg-red-950/30 transition-colors text-left cursor-pointer"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Log out
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Content Area */}
        <div className="flex-1 overflow-hidden relative">
          {mode === "code" ? (
            <div className="flex h-full">
              {/* File Explorer */}
              <div className="w-56 shrink-0 border-r border-neutral-800 bg-neutral-950">
                <div className="mb-3 border-b h-9 border-neutral-800 px-4 flex items-center justify-between">
                  <span className="text-[10px] mt-px font-bold uppercase leading-none tracking-wider text-neutral-500">
                    Explorer
                  </span>
                </div>
                <div className="px-2">
                  {fileTree.length > 0 ? (
                    <FileTree nodes={fileTree} activeId={activeFileId} onFileClick={handleFileClick} />
                  ) : (
                    <div className="text-xs text-neutral-600 px-2 py-4 text-center">
                      No files yet. Start a conversation to generate code.
                    </div>
                  )}
                </div>
              </div>

              {/* Editor Area */}
              <div className="flex flex-1 flex-col bg-neutral-950">
                {/* Tabs */}
                <div className="flex h-9 items-end border-b border-neutral-800 bg-neutral-950 px-2 overflow-x-auto overflow-y-hidden scrollbar-hide">
                  {openFiles.map((filePath) => {
                    const file = getFileById(fileTree, filePath);
                    if (!file) return null;
                    const isActive = activeFileId === filePath;
                    return (
                      <div
                        key={filePath}
                        onClick={() => setActiveFileId(filePath)}
                        className={cn(
                          "group flex min-w-[100px] max-w-40 cursor-pointer items-center justify-between rounded-t-md border-t border-l border-r px-3 py-1.5 text-xs transition-all mr-1",
                          isActive
                            ? "border-neutral-800 bg-neutral-900 text-neutral-100 border-b-neutral-900"
                            : "border-transparent bg-transparent text-neutral-500 hover:bg-neutral-900/30 hover:text-neutral-300 border-b-neutral-800"
                        )}
                        style={{ marginBottom: "-1px" }}
                      >
                        <div className="flex items-center gap-2 truncate">
                          <FileCode2
                            className={cn("h-3 w-3 shrink-0", isActive ? "text-blue-400" : "opacity-70")}
                          />
                          <span className="truncate">{file.name}</span>
                        </div>
                        <button
                          onClick={(e) => closeFile(e, filePath)}
                          className={cn(
                            "ml-2 rounded-sm p-0.5 opacity-0 hover:bg-neutral-800 hover:text-neutral-200 group-hover:opacity-100 transition-opacity cursor-pointer",
                            isActive && "opacity-100"
                          )}
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    );
                  })}
                </div>

                {/* File Path Bar */}
                {activeFileNode && (
                  <div className="flex h-8 shrink-0 items-center justify-between border-b border-neutral-800 bg-neutral-950 px-4 text-[11px] font-medium tracking-wide">
                    <div className="flex items-center gap-2 text-neutral-500">
                      <span className="text-neutral-600">
                        {activeFilePath ? activeFilePath.split(" / ").slice(0, -1).join(" / ") : ""} /
                      </span>
                      <span className="text-neutral-300 font-semibold">{activeFileNode.name}</span>
                    </div>
                    <div className="flex items-center gap-3 text-neutral-600">
                      <span className="text-[10px] font-mono">UTF-8</span>
                      <div className="h-3 w-px bg-neutral-800" />
                      {activeFileLanguage && (
                        <span className="text-[10px] font-mono">{activeFileLanguage}</span>
                      )}
                    </div>
                  </div>
                )}

                {/* Code Content */}
                <div className="flex-1 overflow-hidden bg-neutral-950 relative">
                  {activeFileNode ? (
                    MonacoEditor ? (
                      <MonacoEditor
                        key={activeFileNode.id}
                        height="100%"
                        width="100%"
                        theme="vs-dark"
                        language={monacoConfig.language}
                        path={monacoConfig.path}
                        value={activeFileNode.content ?? ""}
                        options={editorOptions}
                      />
                    ) : (
                      <div className="flex h-full flex-col items-center justify-center gap-3 text-xs text-neutral-500">
                        <span className="inline-flex h-5 w-5 animate-spin rounded-full border-2 border-neutral-700 border-t-neutral-400" />
                        <span>Loading editor...</span>
                      </div>
                    )
                  ) : (
                    <div className="flex h-full flex-col items-center justify-center gap-2 text-neutral-700">
                      <div className="p-3 rounded-full bg-neutral-900/50">
                        <Code2 className="h-6 w-6 opacity-50" />
                      </div>
                      <span className="text-xs font-medium">No file is open</span>
                      <span className="text-[10px] text-neutral-600">
                        Select a file from the explorer or generate code
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : (
            <PreviewView url={sandboxUrl} isLoading={isPreviewLoading} />
          )}
        </div>
      </main>
    </div>
  );
}

// --- Sub-components ---

function FileTree({
  nodes,
  activeId,
  onFileClick,
  level = 0,
}: {
  nodes: FileNode[];
  activeId: string;
  onFileClick: (n: FileNode) => void;
  level?: number;
}) {
  return (
    <div className="flex flex-col gap-0.5">
      {nodes.map((node) => (
        <div key={node.id}>
          <button
            onClick={() => onFileClick(node)}
            className={cn(
              "flex w-full items-center gap-1.5 rounded-md py-1 text-xs transition-colors hover:bg-neutral-900/80 cursor-pointer",
              node.path === activeId
                ? "bg-neutral-900 text-neutral-100 font-medium"
                : "text-neutral-400"
            )}
            style={{ paddingLeft: `${level * 12 + 8}px` }}
          >
            {node.type === "folder" ? (
              <>
                <ChevronDown className="h-3 w-3 text-neutral-600 shrink-0" />
                <Folder
                  className={cn(
                    "h-3 w-3 shrink-0",
                    node.path === activeId ? "text-neutral-200" : "text-neutral-600"
                  )}
                />
              </>
            ) : (
              <FileCode2
                className={cn(
                  "h-3 w-3 shrink-0",
                  node.path === activeId ? "text-blue-400" : "text-neutral-600"
                )}
              />
            )}
            <span className="truncate">{node.name}</span>
          </button>
          {node.children && node.isOpen && (
            <FileTree nodes={node.children} activeId={activeId} onFileClick={onFileClick} level={level + 1} />
          )}
        </div>
      ))}
    </div>
  );
}

interface ChatBubbleProps {
  message: Message;
  onFileClick: (file: FileNode) => void;
  fileTree: FileNode[];
}

function ChatBubble({ message, onFileClick, fileTree }: ChatBubbleProps) {
  const isAssistant = message.role === "assistant";
  
  // Get file activities from this message
  const fileActivities = message.activities?.filter(a => a.type === "tool_call" && a.content?.tool === "createOrUpdateFiles") || [];

  return (
    <div className={cn("flex flex-col gap-1.5", !isAssistant && "items-end")}>
      <div className="flex items-center gap-2 px-1">
        <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-500">
          {isAssistant ? "Lua" : "You"}
        </span>
        {message.status === "generating" && (
          <Loader2 className="h-3 w-3 animate-spin text-neutral-500" />
        )}
      </div>

      <div
        className={cn(
          "max-w-[95%] rounded-lg p-3 text-xs leading-relaxed border",
          isAssistant
            ? "border-neutral-800 bg-neutral-900/30 text-neutral-300"
            : "border-neutral-800 bg-neutral-800 text-neutral-100"
        )}
      >
        {/* Thinking/Reasoning block - only show for assistant */}
        {isAssistant && message.activities?.some(a => a.type === "task_summary") && (
          <div className="mb-2 rounded-md bg-neutral-950/50 p-2 border border-neutral-800/50">
            <div className="flex items-center gap-1.5 mb-1.5 text-[9px] font-bold uppercase tracking-wider text-neutral-500">
              <Brain className="h-2.5 w-2.5" />
              Summary
            </div>
            <div className="font-mono text-[10px] leading-normal text-neutral-500 whitespace-pre-line pl-1 border-l-2 border-neutral-800">
              {message.activities.find(a => a.type === "task_summary")?.content}
            </div>
          </div>
        )}
        
        {/* Message content */}
        <div className="whitespace-pre-wrap">{message.content}</div>

        {/* File changes badges */}
        {fileActivities.length > 0 && (
          <div className="mt-3 pt-2 border-t border-neutral-800/50">
            <div className="flex items-center gap-1.5 mb-2 text-[9px] font-bold uppercase tracking-wider text-neutral-500">
              <FileText className="h-2.5 w-2.5" />
              Files Modified
            </div>
            <div className="flex flex-wrap gap-1.5">
              {fileActivities.flatMap(activity => 
                (activity.content.files || [])
                  .filter((f: any) => f) // Allow both string and object formats
                  .map((f: any) => {
                    // Handle both formats: string path or { path: string } object
                    const filePath = typeof f === 'string' ? f : f.path;
                    if (!filePath) return null;
                    
                    return (
                      <button
                        key={filePath}
                        onClick={() => {
                          const file = fileTree.find(n => n.path === filePath) || { 
                            id: filePath, 
                            name: filePath.split("/").pop() || filePath, 
                            path: filePath, 
                            type: "file" as const 
                          };
                          onFileClick(file as FileNode);
                        }}
                        className="flex items-center gap-1.5 rounded-md bg-neutral-800/50 px-2 py-1 text-[10px] text-neutral-400 hover:bg-neutral-800 hover:text-neutral-200 transition-colors border border-neutral-800/50 cursor-pointer"
                      >
                        <FilePlus className="h-3 w-3 text-green-500" />
                        {filePath.split("/").pop()}
                      </button>
                    );
                  }).filter(Boolean)
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function PreviewView({ url, isLoading = false }: { url: string | null; isLoading?: boolean }) {
  if (url) {
    return (
      <div className="h-full w-full bg-neutral-950 relative">
        {/* URL bar */}
        <div className="absolute top-0 left-0 right-0 bg-neutral-900 border-b border-neutral-800 px-3 py-1.5 flex items-center gap-2 z-10">
          <div className="h-2 w-2 rounded-full bg-green-500" />
          <span className="text-[10px] text-neutral-400 font-mono truncate flex-1">{url}</span>
          <a 
            href={url} 
            target="_blank" 
            rel="noopener noreferrer"
            className="text-[10px] text-blue-400 hover:text-blue-300"
          >
            Open ↗
          </a>
        </div>
        <iframe
          src={url}
          className="h-full w-full border-0 pt-8"
          title="Preview"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups"
        />
      </div>
    );
  }

  return (
    <div className="h-full w-full bg-neutral-950 flex flex-col items-center justify-center p-8">
      <div className="w-full h-full max-w-2xl max-h-[400px] rounded-xl border border-dashed border-neutral-800 bg-neutral-900/10 flex flex-col items-center justify-center text-neutral-500 gap-4">
        {isLoading ? (
          <>
            <div className="p-4 rounded-full bg-neutral-900 border border-neutral-800">
              <Loader2 className="h-6 w-6 text-blue-500 animate-spin" />
            </div>
            <div className="text-center space-y-1">
              <p className="text-sm font-medium text-neutral-300">Starting Preview...</p>
              <p className="text-xs text-neutral-600">
                Setting up sandbox environment
              </p>
            </div>
          </>
        ) : (
          <>
            <div className="p-4 rounded-full bg-neutral-900 border border-neutral-800">
              <Monitor className="h-6 w-6 text-neutral-600" />
            </div>
            <div className="text-center space-y-1">
              <p className="text-sm font-medium text-neutral-300">Preview Mode</p>
              <p className="text-xs text-neutral-600">
                Generate code to see the live preview here
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
