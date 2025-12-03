import React from "react";
import { Folder, File } from "lucide-react";

export type FileNode = { name: string; path: string; children?: FileNode[] };

type FileExplorerProps = {
  files?: FileNode[];
  onOpenFile?: (path: string) => void;
};

const demoFiles: FileNode[] = [
  {
    name: "src",
    path: "src",
    children: [
      { name: "index.tsx", path: "src/index.tsx" },
      { name: "app.tsx", path: "src/app.tsx" },
      { name: "styles.css", path: "src/styles.css" },
    ],
  },
  { name: "package.json", path: "package.json" },
  { name: "README.md", path: "README.md" },
];

function TreeNode({
  node,
  depth = 0,
  onOpenFile,
}: {
  node: FileNode;
  depth?: number;
  onOpenFile?: (p: string) => void;
}) {
  const hasChildren = node.children && node.children.length > 0;
  const handleClick = () => {
    if (!hasChildren) onOpenFile?.(node.path);
  };

  return (
    <div className="pl-2" style={{ paddingLeft: depth * 8 }}>
      <div
        onClick={handleClick}
        className="flex cursor-pointer items-center gap-2 py-1 text-xs text-white/70 hover:text-white"
      >
        {hasChildren ? (
          <Folder className="h-3 w-3" />
        ) : (
          <File className="h-3 w-3" />
        )}
        <span className="truncate">{node.name}</span>
      </div>
      {hasChildren && (
        <div className="pl-3">
          {node.children!.map((c) => (
            <TreeNode
              key={c.path}
              onOpenFile={onOpenFile}
              node={c}
              depth={depth + 1}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export default function FileExplorer({
  files = demoFiles,
  onOpenFile,
}: FileExplorerProps) {
  return (
    <div className="h-full border-r border-white/5 bg-neutral-900/60 text-sm text-white">
      <div className="mb-1.5 border-b border-white/10 px-3 pt-2 pb-1.5 text-xs font-medium text-white/60">
        Explorer
      </div>
      <div className="overflow-auto px-2 [&>*:not(:last-child)]:space-y-0.5">
        {files.map((f) => (
          <TreeNode key={f.path} onOpenFile={onOpenFile} node={f} />
        ))}
      </div>
    </div>
  );
}
