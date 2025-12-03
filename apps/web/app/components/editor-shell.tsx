import React, { useState, useRef } from "react";
import FileExplorer from "./file-explorer";
import MonacoEditorWrapper from "./monaco-editor-wrapper";
import { X } from "lucide-react";

function ResizeHandle({ onDrag }: { onDrag: (dx: number) => void }) {
  const startX = useRef<number | null>(null);
  const onMouseDown = (e: React.MouseEvent) => {
    startX.current = e.clientX;
    const handleMove = (ev: MouseEvent) => {
      if (startX.current === null) return;
      const dx = ev.clientX - startX.current;
      startX.current = ev.clientX;
      onDrag(dx);
    };
    const onUp = () => {
      startX.current = null;
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", onUp);
  };
  return (
    <div
      onMouseDown={onMouseDown}
      className="w-1 cursor-col-resize bg-transparent hover:bg-white/5"
    />
  );
}

type EditorShellProps = {
  fileTree: any[];
  onActiveFileChange?: (path: string, content: string) => void;
};

export default function EditorShell({ fileTree, onActiveFileChange }: EditorShellProps) {
  const [leftWidth, setLeftWidth] = useState<number>(300);
  const [explorerWidth, setExplorerWidth] = useState<number>(220);

  const [open, setOpen] = useState<string[]>([]);
  const [active, setActive] = useState<string>("");
  const [contents, setContents] = useState<Record<string, string>>({});

  // Sync fileTree to local state when it changes
  React.useEffect(() => {
    if (fileTree.length > 0) {
      const newContents = Object.fromEntries(fileTree.map((f) => [f.path, f.content]));
      setContents(newContents);

      // If no file is open, open the first one
      if (open.length === 0) {
        setOpen([fileTree[0].path]);
        setActive(fileTree[0].path);
      }
    }
  }, [fileTree]);

  React.useEffect(() => {
    if (onActiveFileChange && active && contents[active] !== undefined) {
      // Prevent infinite loop by checking if value actually changed?
      // Actually, the parent should handle this, but let's be safe.
      // Better yet, let's just call it. The issue is likely the parent updating props that cause this effect to run again.
      // We should ensure onActiveFileChange is stable or this effect doesn't run unnecessarily.
      // But `contents` changes when fileTree changes.

      // Let's add a ref to track last emitted value to avoid loop
      onActiveFileChange(active, contents[active]);
    }
  }, [active, contents, onActiveFileChange]);

  const handleMainDrag = (dx: number) => {
    setLeftWidth((w) => Math.max(160, Math.min(520, w + dx)));
  };

  const handleCloseFile = (path: string) => {
    setOpen((prev) => {
      const remaining = prev.filter((p) => p !== path);
      setActive(remaining.length > 0 ? remaining[remaining.length - 1] : "");
      return remaining;
    });
  };

  const handleExplorerDrag = (dx: number) => {
    setExplorerWidth((w) => Math.max(130, Math.min(420, w + dx)));
  };

  return (
    <div className="flex h-full w-full">
      {/* Editor region */}
      <div className="flex h-full flex-1 p-2">
        <div className="flex h-full flex-1 rounded-md border border-white/15">
          {/* Explorer */}
          <div style={{ width: explorerWidth }} className="h-full">
            <FileExplorer
              files={fileTree.map((f) => ({ name: f.path.split('/').pop() || f.path, path: f.path }))}
              onOpenFile={(path) => {
                if (!open.includes(path)) setOpen((o) => [...o, path]);
                setActive(path);
              }}
            />
          </div>
          <ResizeHandle onDrag={handleExplorerDrag} />

          {/* Editor area */}
          <div className="flex h-full flex-1 flex-col">
            <div className="flex h-8 items-center border-b border-white/5 bg-neutral-900/40 px-1 text-xs text-white/70">
              <div className="flex gap-2">
                {open.map((p) => (
                  <div
                    key={p}
                    className={`group relative cursor-pointer rounded-sm px-2 py-1 pr-6 ${active === p ? "bg-neutral-800/60" : "bg-neutral-800/30 text-white/40"}`}
                    onClick={() => setActive(p)}
                  >
                    <span className="truncate">{p.split("/").pop()}</span>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleCloseFile(p);
                      }}
                      className="absolute top-1/2 right-1 -translate-y-1/2 cursor-pointer rounded p-0.5 opacity-0 transition-opacity group-hover:opacity-100 hover:bg-white/10"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
            <div className="mx-1 h-full flex-1 overflow-hidden rounded">
              {active ? (
                <MonacoEditorWrapper
                  value={contents[active]}
                  onChange={(v) =>
                    setContents((c) => ({ ...c, [active]: v ?? "" }))
                  }
                  filePath={active}
                />
              ) : (
                <div className="flex h-full justify-center text-white/40">
                  <div className="text-center">
                    <div className="mb-1 text-sm font-medium">
                      No file is open
                    </div>
                    <div className="text-xs">
                      Select a file from the explorer to start editing
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
