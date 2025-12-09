import type { FileNode } from "./types";

export function buildFileTree(files: { path: string; content: string }[]): FileNode[] {
  const root: FileNode[] = [];
  
  for (const file of files) {
    const parts = file.path.split("/").filter(Boolean);
    let currentLevel = root;
    let currentPath = "";
    
    for (let i = 0; i < parts.length; i++) {
      const part = parts[i];
      currentPath = currentPath ? `${currentPath}/${part}` : part;
      const isFile = i === parts.length - 1;
      
      let existing = currentLevel.find(n => n.name === part);
      
      if (!existing) {
        existing = {
          id: currentPath,
          name: part,
          path: currentPath,
          type: isFile ? "file" : "folder",
          content: isFile ? file.content : undefined,
          isOpen: true,
          children: isFile ? undefined : [],
        };
        currentLevel.push(existing);
      } else if (isFile) {
        existing.content = file.content;
      }
      
      if (!isFile && existing.children) {
        currentLevel = existing.children;
      }
    }
  }
  
  return root;
}

export const getFileById = (nodes: FileNode[], id: string): FileNode | undefined => {
  for (const node of nodes) {
    if (node.id === id || node.path === id) return node;
    if (node.children) {
      const found = getFileById(node.children, id);
      if (found) return found;
    }
  }
  return undefined;
};

export const getFilePath = (nodes: FileNode[], id: string, breadcrumbs: string[] = []): string | null => {
  for (const node of nodes) {
    const currentTrail = [...breadcrumbs, node.name];
    if (node.id === id || node.path === id) {
      return currentTrail.join(" / ");
    }
    if (node.children) {
      const found = getFilePath(node.children, id, currentTrail);
      if (found) return found;
    }
  }
  return null;
};
