import clsx from "clsx";
import { ChevronDown, FileCode2, Folder } from "lucide-react";
import type { FileNode } from "./types";

interface FileExplorerProps {
  fileTree: FileNode[];
  activeFileId: string;
  onFileClick: (file: FileNode) => void;
}

export function FileExplorer({
  fileTree,
  activeFileId,
  onFileClick,
}: FileExplorerProps) {
  return (
    <div className="w-56 shrink-0 border-r border-neutral-800 bg-black">
      <div className="mb-3 flex h-9 items-center justify-between border-b border-neutral-800 px-4">
        <span className="mt-px text-[10px] leading-none font-bold tracking-wider text-neutral-500 uppercase">
          Explorer
        </span>
      </div>
      <div className="px-2">
        {fileTree.length > 0 ? (
          <FileTree
            nodes={fileTree}
            activeId={activeFileId}
            onFileClick={onFileClick}
          />
        ) : (
          <div className="px-2 py-4 text-center text-xs font-light text-neutral-600">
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
            className={`flex w-full items-center gap-1.5 py-1 text-xs transition-colors ${
              node.path === activeId
                ? "bg-neutral-900/50 font-medium text-white"
                : "text-neutral-400 hover:bg-neutral-900/80"
            }`}
            style={{ paddingLeft: `${level * 12 + 8}px` }}
          >
            {node.type === "folder" ? (
              <>
                <ChevronDown className="h-3 w-3 shrink-0 text-neutral-600" />
                <Folder
                  className={clsx(
                    "h-3 w-3 shrink-0",
                    node.path === activeId ? "text-white" : "text-neutral-600"
                  )}
                />
              </>
            ) : (
              <FileCode2
                className={clsx(
                  "h-3 w-3 shrink-0",
                  node.path === activeId ? "text-blue-400" : "text-neutral-600"
                )}
              />
            )}
            <span className="truncate">{node.name}</span>
          </button>
          {node.children && node.isOpen && (
            <FileTree
              nodes={node.children}
              activeId={activeId}
              onFileClick={onFileClick}
              level={level + 1}
            />
          )}
        </div>
      ))}
    </div>
  );
}
