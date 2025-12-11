import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams, useLocation } from "react-router";
import { Loader2, Square } from "lucide-react";

import { authClient } from "~/utils/auth-client";
import { usePromptStore } from "../stores/prompt-store";
import { billingApi } from "~/api/endpoints/billing";

import { ActiveTasks } from "./editor/active-tasks";
import { ChatBubble } from "./editor/chat-bubble";
import { ChatInput } from "./editor/chat-input";
import { EditorArea } from "./editor/editor-area";
import { FileExplorer } from "./editor/file-explorer";
import { PreviewView } from "./editor/preview-view";
import { WorkspaceHeader } from "./editor/workspace-header";
import type { ViewMode } from "./editor/types";

import { useFileSystem } from "./editor/hooks/use-file-system";
import { useChat } from "./editor/hooks/use-chat";

// --- Props ---

interface EditorWorkspaceProps {
  projectId?: string;
  initialFiles?: { path: string; content: string }[];
  sandboxUrl?: string | null;
  onSandboxUrlChange?: (url: string) => void;
  isLoadingPreview?: boolean;
}

// --- Main Component ---

export default function EditorWorkspace({
  projectId,
  initialFiles = [],
  sandboxUrl: externalSandboxUrl,
  onSandboxUrlChange: externalOnSandboxUrlChange,
  isLoadingPreview: externalIsLoadingPreview = false,
}: EditorWorkspaceProps) {
  // --- Navigation & Search Params ---
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const { prompt, setPrompt } = usePromptStore();

  // --- Auth ---
  const { data: session } = authClient.useSession();
  
  // --- Pro Status (fetched from API, not session) ---
  const [isPro, setIsPro] = useState(false);
  
  useEffect(() => {
    async function fetchSubscription() {
      if (!session?.user?.id) {
        setIsPro(false);
        return;
      }
      
      try {
        const subscription = await billingApi.getSubscription(session.user.id);
        const isProUser = subscription?.plan === "PRO" && subscription?.is_active;
        setIsPro(isProUser);
      } catch (error) {
        console.error('[EditorWorkspace] Failed to fetch subscription:', error);
        setIsPro(false);
      }
    }
    
    fetchSubscription();
  }, [session?.user?.id]);

  // --- View State ---
  const [mode, setMode] = useState<ViewMode>("code");
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const hasStartedRef = useRef(false);

  // --- File System Hook ---
  const {
    fileTree,
    openFiles,
    activeFileId,
    setActiveFileId,
    activeFileNode,
    activeFilePath,
    activeFileLanguage,
    handleFileClick,
    closeFile,
    addFileToTree
  } = useFileSystem(initialFiles);

  // --- Sandbox State ---
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(externalSandboxUrl || null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(externalIsLoadingPreview);

  useEffect(() => {
    setIsPreviewLoading(externalIsLoadingPreview);
  }, [externalIsLoadingPreview]);

  useEffect(() => {
    if (externalSandboxUrl) {
      setSandboxUrl(externalSandboxUrl);
    }
  }, [externalSandboxUrl]);

  const handleSandboxUrlChange = (url: string) => {
    setSandboxUrl(url);
    if (externalOnSandboxUrlChange) {
      externalOnSandboxUrlChange(url);
    }
  };

  // --- Chat Hook ---
  const {
    messages,
    chatInput,
    setChatInput,
    isLoading,
    activeTasks,
    handleSend,
    handleStop
  } = useChat({
    projectId,
    userId: session?.user?.id,
    onFileCreate: addFileToTree,
    onSandboxUrlChange: handleSandboxUrlChange
  });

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
    const componentsFromState = (location.state as any)?.selectedComponents;
    const promptToUse = urlPrompt || prompt;
    
    if (promptToUse && !hasStartedRef.current && session?.user?.id) {
      hasStartedRef.current = true;
      
      // Pass components from navigation state
      handleSend(promptToUse, componentsFromState || null);
      if (prompt) setPrompt("");
    }
  }, [prompt, searchParams, location.state, session, setPrompt, handleSend]);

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
                  {projectId ? "Project" : "New Project"}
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
          <ActiveTasks tasks={activeTasks} />
          <ChatInput 
            chatInput={chatInput} 
            setChatInput={setChatInput} 
            isLoading={isLoading} 
            onSend={() => handleSend()} 
          />
        </div>
      </aside>

      {/* --- RIGHT MAIN: Workspace --- */}
      <main className="flex flex-1 flex-col bg-neutral-950">
        <WorkspaceHeader 
          mode={mode} 
          setMode={setMode} 
          session={session} 
          fileTree={fileTree}
          isPro={isPro}
          projectId={projectId}
        />

        {/* Content Area */}
        <div className="flex-1 overflow-hidden relative">
          {mode === "code" ? (
            <div className="flex h-full">
              <FileExplorer 
                fileTree={fileTree} 
                activeFileId={activeFileId} 
                onFileClick={handleFileClick} 
              />

              <EditorArea 
                fileTree={fileTree}
                openFiles={openFiles}
                activeFileId={activeFileId}
                setActiveFileId={setActiveFileId}
                closeFile={closeFile}
                activeFileNode={activeFileNode}
                activeFilePath={activeFilePath}
                activeFileLanguage={activeFileLanguage}
                isPro={isPro}
              />
            </div>
          ) : (
            <PreviewView url={sandboxUrl} isLoading={isPreviewLoading} />
          )}
        </div>
      </main>
    </div>
  );
}
