import { useEffect, useRef, useState } from "react";
import { useSearchParams, useLocation, useNavigate } from "react-router";
import { Loader2, Square } from "lucide-react";

import { authClient } from "~/utils/auth-client";
import { usePromptStore } from "../stores/prompt-store";
import { billingApi } from "~/api/endpoints/billing";
import { projectsApi } from "~/api/endpoints/projects";
import { logger } from "~/utils/logger";

import { EditorNavbar } from "./editor/editor-navbar";
import { ActiveTasks } from "./editor/active-tasks";
import { ChatBubble } from "./editor/chat-bubble";
import { ChatInput } from "./editor/chat-input";
import { EditorArea } from "./editor/editor-area";
import { FileExplorer } from "./editor/file-explorer";
import { PreviewView } from "./editor/preview-view";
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
        const isProUser =
          subscription?.plan === "PRO" && subscription?.is_active;
        setIsPro(isProUser);
      } catch (error) {
        logger.error("[EditorWorkspace] Failed to fetch subscription", {
          error,
        });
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
    addFileToTree,
    reloadFiles,
  } = useFileSystem(initialFiles);

  // --- Sandbox State ---
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(
    externalSandboxUrl || null,
  );
  const [isPreviewLoading, setIsPreviewLoading] = useState(
    externalIsLoadingPreview,
  );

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

  // Lazy start preview only when the user opens Preview mode.
  useEffect(() => {
    if (mode !== "preview") return;
    if (!projectId) return;
    if (sandboxUrl) return;
    if (isPreviewLoading) return;
    if (initialFiles.length === 0) return;

    const pid = projectId;

    let cancelled = false;

    async function startPreview() {
      try {
        setIsPreviewLoading(true);
        const data = await projectsApi.startPreview(pid);
        if (!cancelled && data?.url) {
          handleSandboxUrlChange(data.url);
        }
      } catch (error) {
        logger.error("[EditorWorkspace] Failed to start preview", { error });
      } finally {
        if (!cancelled) {
          setIsPreviewLoading(false);
        }
      }
    }

    startPreview();

    return () => {
      cancelled = true;
    };
  }, [mode, projectId, sandboxUrl, initialFiles.length]);

  // Callback to reload files from database after checkpoint sync
  const handleFilesReloaded = async () => {
    if (!projectId) return;

    try {
      const files = await projectsApi.getFiles(projectId);
      reloadFiles(files);
      logger.debug("Reloaded files from database", { count: files.length });
    } catch (error) {
      logger.error("Failed to reload files", { error });
    }
  };

  // --- Chat Hook ---
  const {
    messages,
    chatInput,
    setChatInput,
    isLoading,
    isLoadingHistory,
    activeTasks,
    handleSend,
    handleStop,
  } = useChat({
    projectId,
    userId: session?.user?.id,
    onFileCreate: addFileToTree,
    onSandboxUrlChange: handleSandboxUrlChange,
    onFilesReloaded: handleFilesReloaded,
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
    const referenceImagesFromState = (location.state as any)?.referenceImages;
    const promptToUse = urlPrompt || prompt;

    if (promptToUse && !hasStartedRef.current && session?.user?.id) {
      hasStartedRef.current = true;

      // Pass components from navigation state
      handleSend(promptToUse, componentsFromState || null, referenceImagesFromState || null);
      if (prompt) setPrompt("");
    }
  }, [prompt, searchParams, location.state, session, setPrompt, handleSend]);

  // --- Download Handler ---
  const handleDownload = async () => {
    if (!projectId || !isPro) {
      logger.warn("Download requires a saved project and Pro subscription", {
        projectId,
        isPro,
      });
      return;
    }

    try {
      const blob = await projectsApi.download(projectId);

      // Create blob URL and download
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `project-${projectId}.tar.gz`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      logger.error("Download failed", { error, projectId });
    }
  };

  // --- Render ---
  return (
    <div className="flex h-screen w-full flex-col overflow-hidden bg-black text-white">
      {/* Editor Navbar */}
      <EditorNavbar
        mode={mode}
        setMode={setMode}
        onDownload={handleDownload}
        projectId={projectId}
        isPro={isPro}
      />

      <div className="flex flex-1 overflow-hidden">
        {/* --- LEFT SIDEBAR --- */}
        <aside className="flex w-96 flex-col border-r border-neutral-800 bg-black">
          {/* Chat History */}
          <div ref={scrollerRef} className="flex-1 overflow-y-auto px-4 py-6">
            <div className="space-y-6">
              {isLoadingHistory ? (
                <div className="flex items-center justify-center gap-2 py-8 text-xs font-light text-neutral-500">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  <span>Loading conversation...</span>
                </div>
              ) : (
                <>
                  {messages.map((msg) => (
                    <ChatBubble
                      key={msg.id}
                      message={msg}
                      onFileClick={handleFileClick}
                      fileTree={fileTree}
                    />
                  ))}
                  {isLoading &&
                    messages[messages.length - 1]?.role === "user" && (
                      <div className="flex items-center gap-2 px-1 text-xs font-light text-neutral-500">
                        <Loader2 className="h-3 w-3 animate-spin" />
                        <span className="animate-pulse">Thinking...</span>
                      </div>
                    )}
                </>
              )}
            </div>
          </div>

          {/* Bottom Section: Tasks & Input */}
          <div className="border-t border-neutral-800 bg-black">
            <ActiveTasks tasks={activeTasks} />
            <ChatInput
              chatInput={chatInput}
              setChatInput={setChatInput}
              isLoading={isLoading}
              onSend={(text, selectedComponents, referenceImages) =>
                handleSend(text, selectedComponents, referenceImages)
              }
              onStop={handleStop}
            />
          </div>
        </aside>

        {/* --- RIGHT MAIN: Workspace --- */}
        <main className="flex flex-1 flex-col bg-black">
          {/* Content Area */}
          <div className="relative flex-1 overflow-hidden">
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
    </div>
  );
}
