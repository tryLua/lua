import { useState, useEffect } from "react";
import { buildFileTree, getFileById, getFilePath } from "../utils";
import type { FileNode } from "../types";

export function useFileSystem(
  initialFiles: { path: string; content: string }[] = [],
) {
  const [fileTree, setFileTree] = useState<FileNode[]>([]);
  const [openFiles, setOpenFiles] = useState<string[]>([]);
  const [activeFileId, setActiveFileId] = useState<string>("");

  // Initialize files
  useEffect(() => {
    if (initialFiles.length > 0) {
      const tree = buildFileTree(initialFiles);
      setFileTree(tree);

      if (initialFiles[0]) {
        const firstPath = initialFiles[0].path;
        setOpenFiles([firstPath]);
        setActiveFileId(firstPath);
      }
    }
  }, [initialFiles]);

  const activeFileNode = getFileById(fileTree, activeFileId);
  const activeFilePath = activeFileId
    ? getFilePath(fileTree, activeFileId)
    : null;
  const activeFileLanguage = activeFileNode?.name
    .split(".")
    .pop()
    ?.toUpperCase();

  const handleFileClick = (file: FileNode) => {
    if (file.type === "folder") return;
    if (!openFiles.includes(file.path)) {
      setOpenFiles([...openFiles, file.path]);
    }
    setActiveFileId(file.path);
  };

  const closeFile = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    const newOpen = openFiles.filter((fid) => fid !== id);
    setOpenFiles(newOpen);
    if (activeFileId === id && newOpen.length > 0) {
      setActiveFileId(newOpen[newOpen.length - 1]);
    } else if (newOpen.length === 0) {
      setActiveFileId("");
    }
  };

  const updateFileInTree = (path: string, content: string) => {
    const updateNode = (nodes: FileNode[]): FileNode[] => {
      return nodes.map((node) => {
        if (node.path === path) {
          return { ...node, content };
        }
        if (node.children) {
          return { ...node, children: updateNode(node.children) };
        }
        return node;
      });
    };
    setFileTree((prev) => updateNode(prev));
  };

  const addFileToTree = (file: { path: string; content: string }) => {
    const existingFile = getFileById(fileTree, file.path);
    if (existingFile) {
      updateFileInTree(file.path, file.content);
    } else {
      const allFiles: { path: string; content: string }[] = [];
      const collectFiles = (nodes: FileNode[]) => {
        for (const node of nodes) {
          if (node.type === "file" && node.content !== undefined) {
            allFiles.push({ path: node.path, content: node.content });
          }
          if (node.children) {
            collectFiles(node.children);
          }
        }
      };
      collectFiles(fileTree);
      allFiles.push(file);
      setFileTree(buildFileTree(allFiles));
    }

    if (!openFiles.includes(file.path)) {
      setOpenFiles((prev) => [...prev, file.path]);
    }
    setActiveFileId(file.path);
  };

  const reloadFiles = (newFiles: { path: string; content: string }[]) => {
    if (newFiles.length > 0) {
      const tree = buildFileTree(newFiles);
      setFileTree(tree);
      
      // Keep currently open files if they still exist
      const newPaths = newFiles.map(f => f.path);
      const stillOpenFiles = openFiles.filter(path => newPaths.includes(path));
      
      // If active file was closed, switch to first file
      if (stillOpenFiles.length === 0 && newFiles[0]) {
        const firstPath = newFiles[0].path;
        setOpenFiles([firstPath]);
        setActiveFileId(firstPath);
      } else if (!stillOpenFiles.includes(activeFileId) && stillOpenFiles[0]) {
        setActiveFileId(stillOpenFiles[0]);
        setOpenFiles(stillOpenFiles);
      } else {
        setOpenFiles(stillOpenFiles);
      }
    }
  };

  return {
    fileTree,
    openFiles,
    activeFileId,
    setActiveFileId,
    reloadFiles,
    activeFileNode,
    activeFilePath,
    activeFileLanguage,
    handleFileClick,
    closeFile,
    updateFileInTree,
    addFileToTree,
    setFileTree,
  };
}
