import { Brain, FilePlus, FileText, Loader2 } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import type { FileNode, Message } from "./types";

interface ChatBubbleProps {
  message: Message;
  onFileClick: (file: FileNode) => void;
  fileTree: FileNode[];
}

export function ChatBubble({ message, onFileClick, fileTree }: ChatBubbleProps) {
  const isAssistant = message.role === "assistant";
  
  // Get file activities from this message
  const fileActivities = message.activities?.filter(a => 
    a.type === "tool_call" && 
    (a.content?.tool === "createOrUpdateFiles" || a.content?.tool === "readFiles")
  ) || [];

  return (
    <div className={cn("flex flex-col gap-1.5", !isAssistant && "items-end")}>
      <div className="flex items-center gap-2 px-1">
        <span className={cn("text-[10px] font-bold uppercase tracking-wider", tokens.colors.text.tertiary)}>
          {isAssistant ? "Lua" : "You"}
        </span>
        {message.status === "generating" && (
          <Loader2 className={cn("h-3 w-3 animate-spin", tokens.colors.text.tertiary)} />
        )}
      </div>

      <div
        className={cn(
          "max-w-[95%] rounded-lg p-3 text-xs leading-relaxed border",
          isAssistant
            ? cn(tokens.colors.border.subtle, tokens.colors.background.input, tokens.colors.text.secondary)
            : cn(tokens.colors.border.subtle, "bg-neutral-800", tokens.colors.text.primary)
        )}
      >
        {/* Thinking/Reasoning block - only show for assistant */}
        {isAssistant && message.activities?.some(a => a.type === "task_summary") && (
          <div className={cn(
            "mb-2 rounded-md p-2 border",
            tokens.colors.background.surface,
            tokens.colors.border.subtle
          )}>
            <div className={cn("flex items-center gap-1.5 mb-1.5 text-[9px] font-bold uppercase tracking-wider", tokens.colors.text.tertiary)}>
              <Brain className="h-2.5 w-2.5" />
              Summary
            </div>
            <div className={cn(
              "font-mono text-[10px] leading-normal whitespace-pre-line pl-1 border-l-2",
              tokens.colors.text.tertiary,
              tokens.colors.border.subtle
            )}>
              {message.activities.find(a => a.type === "task_summary")?.content}
            </div>
          </div>
        )}
        
        {/* Message content */}
        <div className="whitespace-pre-wrap">{message.content}</div>

        {/* File changes badges */}
        {fileActivities.length > 0 && (
          <div className={cn("mt-3 pt-2 border-t", tokens.colors.border.subtle)}>
            <div className={cn("flex items-center gap-1.5 mb-2 text-[9px] font-bold uppercase tracking-wider", tokens.colors.text.tertiary)}>
              <FileText className="h-2.5 w-2.5" />
              File Operations
            </div>
            <div className="flex flex-wrap gap-1.5">
              {fileActivities.flatMap(activity => {
                const isRead = activity.content?.tool === "readFiles";
                const files = isRead ? activity.content.files : (activity.content.files || []);
                
                return files
                  .filter((f: any) => f)
                  .map((f: any) => {
                    // Handle both formats: string path or { path: string } object
                    const filePath = typeof f === 'string' ? f : f.path;
                    if (!filePath) return null;
                    
                    return (
                      <button
                        key={filePath}
                        onClick={() => {
                          const file = fileTree.find(n => n.path === filePath) || { 
                            id: filePath, 
                            name: filePath.split("/").pop() || filePath, 
                            path: filePath, 
                            type: "file" as const 
                          };
                          onFileClick(file as FileNode);
                        }}
                        className={cn(
                          "flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] transition-colors border cursor-pointer",
                          tokens.colors.background.surface,
                          tokens.colors.text.secondary,
                          tokens.colors.border.subtle,
                          "hover:bg-neutral-800 hover:text-neutral-200"
                        )}
                      >
                        {isRead ? (
                          <FileText className="h-3 w-3 text-blue-500" />
                        ) : (
                          <FilePlus className="h-3 w-3 text-green-500" />
                        )}
                        {filePath.split("/").pop()}
                      </button>
                    );
                  }).filter(Boolean);
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
