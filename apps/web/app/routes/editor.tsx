import type { Route } from "./+types/editor";
import { usePromptStore } from "../stores/prompt-store";
import EditorShell from "../components/editor-shell";
import EditorPreviewToggle from "../components/editor-preview-toggle";
import Preview from "../components/preview";
import ChatPanel from "../components/chat-panel";
import { useState, useCallback, useEffect } from "react";
import { useSearchParams } from "react-router";

export function meta({ }: Route.MetaArgs) {
  return [
    { title: "Editor" },
    { name: "description", content: "A compact editor UI" },
  ];
}

export default function Editor() {
  const [isPreview, setIsPreview] = useState(false);
  const [activeFile, setActiveFile] = useState({ path: "", content: "" });
  const [fileTree, setFileTree] = useState<any[]>([]);
  const [sandboxUrl, setSandboxUrl] = useState<string | null>(null);

  const [searchParams] = useSearchParams();
  const projectId = searchParams.get("projectId") || undefined;

  // Fetch existing files if projectId is present
  useEffect(() => {
    if (projectId) {
      const fetchFiles = async () => {
        try {
          const engineUrl = import.meta.env.VITE_LUA_ENGINE_URL || (import.meta.env.DEV ? "http://localhost:8000" : "");
          const response = await fetch(`${engineUrl}/api/projects/${projectId}/files`, {
            credentials: 'include', // Send session cookies for auth
          });
          if (response.ok) {
            const files = await response.json();
            // Transform to file tree format if needed, or just array
            // Assuming files is array of { path, content }
            setFileTree(files);

            // Set first file as active if available
            if (files.length > 0) {
              setActiveFile(files[0]);

              // Start Preview automatically
              // We do this in a separate async call to not block file rendering
              fetch(`${engineUrl}/api/projects/${projectId}/preview`, { 
                method: 'POST',
                credentials: 'include', // Send session cookies for auth
              })
                .then(res => res.json())
                .then(data => {
                  if (data.url) {
                    setSandboxUrl(data.url);
                  }
                })
                .catch(err => console.error("Failed to start preview:", err));
            }
          }
        } catch (error) {
          console.error("Failed to load project files:", error);
        }
      };
      fetchFiles();
    }
  }, [projectId]);

  const handleActiveFileChange = useCallback((path: string, content: string) => {
    setActiveFile(prev => {
      if (prev.path === path && prev.content === content) return prev;
      return { path, content };
    });
  }, []);

  const handleFileUpdate = (newFile: { path: string; content: string }) => {
    setFileTree((prev) => {
      const existingIndex = prev.findIndex((f) => f.path === newFile.path);
      if (existingIndex >= 0) {
        const newTree = [...prev];
        newTree[existingIndex] = newFile;
        return newTree;
      }
      return [...prev, newFile];
    });

    // Also update active file if it matches or if it's the first file
    if (!activeFile.path || activeFile.path === newFile.path) {
      setActiveFile(newFile);
    }
  };

  return (
    <div className="flex h-[calc(100vh-0px)]">
      {/* Left side: Chat panel */}
      <div className="h-full max-w-96">
        <ChatPanel
          onFileUpdate={handleFileUpdate}
          onSandboxUrlChange={setSandboxUrl}
          sandboxUrl={sandboxUrl}
          projectId={projectId}
        />
      </div>

      {/* Right side: Toggle at top, content below */}
      <div className="flex h-full flex-1 flex-col border-l border-white/15">
        {/* Toolbar at top */}
        <div className="flex items-center justify-center pt-1">
          <EditorPreviewToggle
            isPreview={isPreview}
            setIsPreview={setIsPreview}
          />
        </div>

        {/* Content area below toggle */}
        <div className="h-full flex-1">
          {isPreview ? (
            <Preview
              content={activeFile.content}
              filePath={activeFile.path}
              sandboxUrl={sandboxUrl}
            />
          ) : (
            <EditorShell
              fileTree={fileTree}
              onActiveFileChange={handleActiveFileChange}
            />
          )}
        </div>
      </div>
    </div>
  );
}
