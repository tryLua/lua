import { ChevronDown, FileCode2, Folder } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import type { FileNode } from "./types";

interface FileExplorerProps {
  fileTree: FileNode[];
  activeFileId: string;
  onFileClick: (file: FileNode) => void;
}

export function FileExplorer({ fileTree, activeFileId, onFileClick }: FileExplorerProps) {
  return (
    <div className={cn(
      "w-56 shrink-0 border-r",
      tokens.colors.background.surface,
      tokens.colors.border.subtle
    )}>
      <div className={cn(
        "mb-3 border-b h-9 px-4 flex items-center justify-between",
        tokens.colors.border.subtle
      )}>
        <span className={cn(
          "text-[10px] mt-px font-bold uppercase leading-none tracking-wider",
          tokens.colors.text.secondary
        )}>
          Explorer
        </span>
      </div>
      <div className="px-2">
        {fileTree.length > 0 ? (
          <FileTree nodes={fileTree} activeId={activeFileId} onFileClick={onFileClick} />
        ) : (
          <div className={cn("text-xs px-2 py-4 text-center", tokens.colors.text.tertiary)}>
            No files yet. Start a conversation to generate code.
          </div>
        )}
      </div>
    </div>
  );
}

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
              "flex w-full items-center gap-1.5 rounded-md py-1 text-xs transition-colors cursor-pointer",
              node.path === activeId
                ? cn(tokens.colors.background.input, tokens.colors.text.primary, "font-medium")
                : cn(tokens.colors.text.secondary, "hover:bg-neutral-900/80")
            )}
            style={{ paddingLeft: `${level * 12 + 8}px` }}
          >
            {node.type === "folder" ? (
              <>
                <ChevronDown className={cn("h-3 w-3 shrink-0", tokens.colors.text.tertiary)} />
                <Folder
                  className={cn(
                    "h-3 w-3 shrink-0",
                    node.path === activeId ? tokens.colors.text.primary : tokens.colors.text.tertiary
                  )}
                />
              </>
            ) : (
              <FileCode2
                className={cn(
                  "h-3 w-3 shrink-0",
                  node.path === activeId ? "text-blue-400" : tokens.colors.text.tertiary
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
