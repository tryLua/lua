import React, { useRef, useEffect, useState } from "react";
import Editor from "@monaco-editor/react";
import type { OnMount } from "@monaco-editor/react";

type Props = {
  value?: string;
  language?: string;
  onChange?: (v: string | undefined) => void;
  filePath?: string;
};

export default function MonacoEditorWrapper({
  value = "",
  language,
  onChange,
  filePath,
}: Props) {
  const editorRef = useRef<any>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  // Simple language detection for web development
  const detectLanguage = (path: string): string => {
    if (!path) return "javascript";

    const ext = path.split(".").pop()?.toLowerCase();

    const languageMap: Record<string, string> = {
      // JavaScript/TypeScript
      js: "javascript",
      jsx: "javascript",
      ts: "typescript",
      tsx: "typescript",
      // Web formats
      json: "json",
      html: "html",
      css: "css",
      scss: "scss",
      // Other common formats
      md: "markdown",
      py: "python",
      rs: "rust",
      go: "go",
      php: "php",
      rb: "ruby",
      java: "java",
      cpp: "cpp",
      c: "c",
      cs: "csharp",
      sh: "shell",
      sql: "sql",
    };

    return languageMap[ext || ""] || "javascript";
  };

  const detectedLanguage =
    language || (filePath ? detectLanguage(filePath) : "javascript");

  const handleEditorDidMount: OnMount = (editor) => {
    editorRef.current = editor;
    editor.updateOptions({
      minimap: { enabled: false },
      scrollbar: { vertical: "auto" },
    });
  };

  return (
    <div className="h-full bg-neutral-900">
      {mounted ? (
        <Editor
          theme="vs-dark"
          height="100%"
          language={detectedLanguage}
          value={value}
          onChange={onChange}
          options={{
            fontSize: 13,
            lineNumbers: "on",
            minimap: { enabled: false },
            padding: { top: 6, bottom: 6 },
            scrollBeyondLastLine: false,
          }}
          onMount={handleEditorDidMount}
        />
      ) : (
        <div className="flex h-full items-center justify-center text-white/40">
          Loading editor…
        </div>
      )}
    </div>
  );
}
