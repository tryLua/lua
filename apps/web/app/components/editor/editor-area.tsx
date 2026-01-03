import { Code2, FileCode2, X, Lock } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import type { FileNode } from "./types";
import { getFileById } from "./utils";
import { logger } from "~/utils/logger";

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
  const [MonacoEditor, setMonacoEditor] =
    useState<MonacoEditorComponent | null>(null);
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
        logger.error("Failed to load Monaco editor", { error });
      });
    return () => {
      isMounted = false;
    };
  }, []);

  const configureMonaco = (monaco: any) => {
    // Ensure TSX parses correctly and avoid noisy red squiggles for
    // unresolved modules/types in this in-browser editor.
    try {
      const ts = monaco.languages.typescript;

      ts.typescriptDefaults.setCompilerOptions({
        allowJs: true,
        allowNonTsExtensions: true,
        checkJs: false,
        esModuleInterop: true,
        jsx: ts.JsxEmit.ReactJSX,
        module: ts.ModuleKind.ESNext,
        moduleResolution: ts.ModuleResolutionKind.NodeJs,
        noEmit: true,
        resolveJsonModule: true,
        strict: false,
        target: ts.ScriptTarget.ES2020,
      });

      // Keep syntax validation (real TS/JS syntax errors), but disable semantic
      // validation to avoid false positives like "Cannot find module 'react'".
      ts.typescriptDefaults.setDiagnosticsOptions({
        noSemanticValidation: true,
        noSyntaxValidation: false,
      });

      // Apply the same defaults for JS/JSX files.
      ts.javascriptDefaults.setCompilerOptions({
        allowJs: true,
        allowNonTsExtensions: true,
        checkJs: false,
        jsx: ts.JsxEmit.ReactJSX,
        module: ts.ModuleKind.ESNext,
        moduleResolution: ts.ModuleResolutionKind.NodeJs,
        noEmit: true,
        target: ts.ScriptTarget.ES2020,
      });
      ts.javascriptDefaults.setDiagnosticsOptions({
        noSemanticValidation: true,
        noSyntaxValidation: false,
      });
    } catch (e) {
      logger.warn("Failed to configure Monaco TS defaults", { error: e });
    }
  };

  return (
    <div className="flex flex-1 flex-col bg-black">
      {/* Tabs */}
      <div className="scrollbar-hide flex h-9 items-end overflow-x-auto overflow-y-hidden border-b border-neutral-800 bg-black px-2">
        {openFiles.map((filePath) => {
          const file = getFileById(fileTree, filePath);
          if (!file) return null;
          const isActive = activeFileId === filePath;
          return (
            <div
              key={filePath}
              onClick={() => setActiveFileId(filePath)}
              className={`group mr-1 flex max-w-40 min-w-[100px] cursor-pointer items-center justify-between border-t border-r border-l px-3 py-1.5 text-xs transition-all ${
                isActive
                  ? "border-neutral-800 border-b-transparent bg-neutral-900/50 text-white"
                  : "border-transparent border-b-transparent bg-transparent text-neutral-600 hover:bg-neutral-900/30 hover:text-neutral-300"
              }`}
              style={{ marginBottom: "-1px" }}
            >
              <div className="flex items-center gap-2 truncate">
                <FileCode2
                  className={`h-3 w-3 shrink-0 ${isActive ? "text-blue-400" : "opacity-70"}`}
                />
                <span className="truncate">{file.name}</span>
              </div>
              <button
                onClick={(e) => closeFile(e, filePath)}
                className={`ml-2 p-0.5 opacity-0 transition-opacity group-hover:opacity-100 hover:bg-neutral-800 hover:text-neutral-200 ${
                  isActive && "opacity-100"
                }`}
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          );
        })}
      </div>

      {/* File Path Bar */}
      {activeFileNode && (
        <div className="flex h-8 shrink-0 items-center justify-between border-b border-neutral-800 bg-black px-4 text-[11px] font-medium tracking-wide">
          <div className="flex items-center gap-2 text-neutral-400">
            <span className="text-neutral-600">
              {activeFilePath
                ? activeFilePath.split(" / ").slice(0, -1).join(" / ")
                : ""}{" "}
              /
            </span>
            <span className="font-semibold text-white">
              {activeFileNode.name}
            </span>
          </div>
          <div className="flex items-center gap-3 text-neutral-600">
            <span className="font-mono text-[10px]">UTF-8</span>
            <div className="h-3 w-px bg-neutral-800" />
            {activeFileLanguage && (
              <span className="font-mono text-[10px]">
                {activeFileLanguage}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Code Content */}
      <div className="relative flex-1 overflow-hidden bg-black">
        {!isPro && activeFileNode && (
          <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-black/50 backdrop-blur-sm">
            <div className="flex flex-col items-center gap-4 border border-neutral-800 bg-neutral-900 p-8 text-center">
              <div className="bg-neutral-800 p-4">
                <Lock className="h-8 w-8 text-neutral-400" />
              </div>
              <div className="space-y-2">
                <h3 className="text-lg font-medium text-white">
                  Code View Locked
                </h3>
                <p className="max-w-[250px] text-sm font-light text-neutral-400">
                  Upgrade to Pro to view and edit the generated code directly.
                </p>
              </div>
              <Link
                to="/pricing"
                className="bg-white px-6 py-2 text-sm font-medium text-black transition-colors hover:bg-neutral-200"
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
              beforeMount={configureMonaco}
              value={activeFileNode.content ?? ""}
              options={{
                ...editorOptions,
                readOnly: !isPro, // Also make it read-only at editor level
              }}
            />
          ) : (
            <div className="flex h-full flex-col items-center justify-center gap-3 text-xs font-light text-neutral-600">
              <span className="inline-flex h-5 w-5 animate-spin border-2 border-neutral-700 border-t-neutral-400" />
              <span>Loading editor...</span>
            </div>
          )
        ) : (
          <div className="flex h-full flex-col items-center justify-center gap-2 font-light text-neutral-600">
            <div className="bg-neutral-900/50 p-3">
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
  );
}
