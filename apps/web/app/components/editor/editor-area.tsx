import { Code2, FileCode2, X, Lock } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import type { FileNode } from "./types";
import { getFileById } from "./utils";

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

interface EditorAreaProps {
  fileTree: FileNode[];
  openFiles: string[];
  activeFileId: string;
  setActiveFileId: (id: string) => void;
  closeFile: (e: React.MouseEvent, id: string) => void;
  activeFileNode?: FileNode;
  activeFilePath: string | null;
  activeFileLanguage?: string;
  isPro?: boolean;
}

export function EditorArea({
  fileTree,
  openFiles,
  activeFileId,
  setActiveFileId,
  closeFile,
  activeFileNode,
  activeFilePath,
  activeFileLanguage,
  isPro = false,
}: EditorAreaProps) {
  const [MonacoEditor, setMonacoEditor] = useState<MonacoEditorComponent | null>(null);
  const monacoConfig = getMonacoConfig(activeFileNode?.name);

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

  return (
    <div className={cn("flex flex-1 flex-col", tokens.colors.background.surface)}>
      {/* Tabs */}
      <div className={cn(
        "flex h-9 items-end border-b px-2 overflow-x-auto overflow-y-hidden scrollbar-hide",
        tokens.colors.border.subtle,
        tokens.colors.background.surface
      )}>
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
                  ? cn(tokens.colors.border.subtle, tokens.colors.background.input, tokens.colors.text.primary, "border-b-transparent")
                  : cn("border-transparent bg-transparent hover:bg-neutral-900/30 hover:text-neutral-300", tokens.colors.text.tertiary, "border-b-transparent")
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
        <div className={cn(
          "flex h-8 shrink-0 items-center justify-between border-b px-4 text-[11px] font-medium tracking-wide",
          tokens.colors.border.subtle,
          tokens.colors.background.surface
        )}>
          <div className={cn("flex items-center gap-2", tokens.colors.text.secondary)}>
            <span className={tokens.colors.text.tertiary}>
              {activeFilePath ? activeFilePath.split(" / ").slice(0, -1).join(" / ") : ""} /
            </span>
            <span className={cn("font-semibold", tokens.colors.text.primary)}>{activeFileNode.name}</span>
          </div>
          <div className={cn("flex items-center gap-3", tokens.colors.text.tertiary)}>
            <span className="text-[10px] font-mono">UTF-8</span>
            <div className="h-3 w-px bg-neutral-800" />
            {activeFileLanguage && (
              <span className="text-[10px] font-mono">{activeFileLanguage}</span>
            )}
          </div>
        </div>
      )}

      {/* Code Content */}
      <div className={cn("flex-1 overflow-hidden relative", tokens.colors.background.surface)}>
        {!isPro && activeFileNode && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-black/50 backdrop-blur-sm">
            <div className="flex flex-col items-center gap-4 rounded-xl border border-neutral-800 bg-neutral-900 p-8 text-center shadow-2xl">
              <div className="rounded-full bg-neutral-800 p-4">
                <Lock className="h-8 w-8 text-neutral-400" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium text-white">Code View Locked</h3>
                <p className="max-w-[250px] text-sm text-neutral-400">
                  Upgrade to Pro to view and edit the generated code directly.
                </p>
              </div>
              <Link
                to="/pricing"
                className="rounded-md bg-white px-6 py-2 text-sm font-medium text-black transition-colors hover:bg-neutral-200"
              >
                Upgrade to Pro
              </Link>
            </div>
          </div>
        )}
        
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
              options={{
                ...editorOptions,
                readOnly: !isPro, // Also make it read-only at editor level
              }}
            />
          ) : (
            <div className={cn("flex h-full flex-col items-center justify-center gap-3 text-xs", tokens.colors.text.tertiary)}>
              <span className="inline-flex h-5 w-5 animate-spin rounded-full border-2 border-neutral-700 border-t-neutral-400" />
              <span>Loading editor...</span>
            </div>
          )
        ) : (
          <div className={cn("flex h-full flex-col items-center justify-center gap-2", tokens.colors.text.tertiary)}>
            <div className="p-3 rounded-full bg-neutral-900/50">
              <Code2 className="h-6 w-6 opacity-50" />
            </div>
            <span className="text-xs font-medium">No file is open</span>
            <span className={cn("text-[10px]", tokens.colors.text.tertiary)}>
              Select a file from the explorer or generate code
            </span>
          </div>
        )}
      </div>
    </div>
  );
}
