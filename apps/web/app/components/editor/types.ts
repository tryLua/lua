export type ViewMode = "code" | "preview";

export type ActivityType =
  | "todo"
  | "tool_call"
  | "task_summary"
  | "thinking"
  | "file_create"
  | "file_read"
  | "text";

export type Activity = {
  type: ActivityType;
  content: any;
  timestamp?: string;
};

export interface ThinkingBlock {
  content: string;
  timestamp: string;
  signature?: string;
}

export type AttachedComponent = {
  id: string;
  variantName?: string;
  category?: string;
};

export type AttachedReferenceImage = {
  dataUrl: string;
  name?: string;
};

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  selectedComponents?: AttachedComponent[];
  referenceImages?: AttachedReferenceImage[];
  imageUrls?: string[];  // GCS URLs of reference images (persisted across sessions)
  activities?: Activity[];
  thinkingBlocks?: ThinkingBlock[];
  status?: "generating" | "completed" | "stopped" | "error";
}

export interface TodoItem {
  id: string;
  label: string;
  status: "done" | "pending";
}

export interface FileNode {
  id: string;
  name: string;
  path: string;
  type: "file" | "folder";
  content?: string;
  isOpen?: boolean;
  children?: FileNode[];
}

