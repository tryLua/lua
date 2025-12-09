export type ViewMode = "code" | "preview";

export type Activity = {
  type: "todo" | "tool_call" | "task_summary";
  content: any;
};

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  activities?: Activity[];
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
