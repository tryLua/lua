import { Brain, FilePlus, FileText, Loader2 } from "lucide-react";
import ReactMarkdown from "react-markdown";
import type { FileNode, Message } from "./types";
import { ThinkingBlock } from "./thinking-block";
import { FEATURES } from "../../config/features";

interface ChatBubbleProps {
  message: Message;
  onFileClick: (file: FileNode) => void;
  fileTree: FileNode[];
}

export function ChatBubble({
  message,
  onFileClick,
  fileTree,
}: ChatBubbleProps) {
  const isAssistant = message.role === "assistant";

  const attachedComponents = !isAssistant
    ? (message.selectedComponents || []).slice(0, 5)
    : [];

  const attachedImages = !isAssistant
    ? (message.referenceImages || []).slice(0, 2)
    : [];

  // Get file activities from this message
  const fileActivities =
    message.activities?.filter(
      (a) =>
        a.type === "tool_call" &&
        (a.content?.tool === "createOrUpdateFiles" ||
          a.content?.tool === "readFiles"),
    ) || [];

  return (
    <div className={`flex flex-col gap-1.5 ${!isAssistant && "items-end"}`}>
      <div className="flex items-center gap-2 px-1">
        <span className="text-[10px] font-bold tracking-wider text-neutral-600 uppercase">
          {isAssistant ? "Lua" : "You"}
        </span>
        {message.status === "stopped" && (
          <span className="text-[9px] text-orange-500">Stopped</span>
        )}
        {message.status === "error" && (
          <span className="text-[9px] text-red-500">Failed</span>
        )}
      </div>

      <div
        className={`max-w-[95%] overflow-hidden border p-3 text-xs leading-relaxed font-light ${
          isAssistant
            ? message.status === "error"
              ? "border-red-800/50 bg-red-900/20 text-red-400"
              : "border-neutral-800 bg-neutral-900/50 text-neutral-400"
            : "border-neutral-800 bg-neutral-800 text-white"
        }`}
      >
        {/* Attached components (user prompts only) */}
        {!isAssistant && attachedComponents.length > 0 && (
          <div className="mb-2">
            <div className="mb-1 text-[9px] font-bold tracking-wider text-neutral-400 uppercase">
              Attached components
            </div>
            <div className="flex flex-wrap gap-1.5">
              {attachedComponents.map((c) => (
                <div
                  key={c.id}
                  className="inline-flex items-center gap-1 border border-neutral-700 bg-black px-2 py-0.5 text-[10px] text-neutral-300"
                >
                  <span>
                    @{(c.variantName || c.id).toString().replace(/_/g, "-")}
                  </span>
                </div>
              ))}
              {(message.selectedComponents?.length || 0) >
                attachedComponents.length && (
                <div className="inline-flex items-center border border-neutral-700 bg-black px-2 py-0.5 text-[10px] text-neutral-500">
                  +
                  {(message.selectedComponents?.length || 0) -
                    attachedComponents.length}{" "}
                  more
                </div>
              )}

            </div>
          </div>
        )}

        {/* Attached reference images (user prompts only) */}
        {!isAssistant && attachedImages.length > 0 && (
          <div className="mb-2">
            <div className="mb-1 text-[9px] font-bold tracking-wider text-neutral-400 uppercase">
              Reference images
            </div>
            <div className="flex flex-wrap gap-2">
              {attachedImages.map((img, idx) => (
                <div
                  key={`${idx}-${img.name || "image"}`}
                  className="overflow-hidden border border-neutral-700 bg-black"
                  title={img.name || "Reference image"}
                >
                  <img
                    src={img.dataUrl}
                    alt={img.name || `Reference image ${idx + 1}`}
                    className="h-16 w-16 object-cover"
                  />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Thinking blocks - only show for assistant when feature is enabled */}
        {isAssistant &&
          FEATURES.showThinkingBlocks &&
          message.thinkingBlocks &&
          message.thinkingBlocks.length > 0 && (
            <div className="mb-3">
              <ThinkingBlock blocks={message.thinkingBlocks} />
            </div>
          )}

        {/* Thinking/Reasoning block - only show for assistant */}
        {isAssistant &&
          message.activities?.some((a) => a.type === "task_summary") && (
            <div className="mb-2 border border-neutral-800 bg-black p-2">
              <div className="mb-1.5 flex items-center gap-1.5 text-[9px] font-bold tracking-wider text-neutral-600 uppercase">
                <Brain className="h-2.5 w-2.5" />
                Summary
              </div>
              <div className="border-l-2 border-neutral-800 pl-1 font-mono text-[10px] leading-normal whitespace-pre-line text-neutral-600">
                {
                  message.activities.find((a) => a.type === "task_summary")
                    ?.content
                }
              </div>
            </div>
          )}

        {/* Message content */}
        {message.status === "generating" && !message.content ? (
          <div className="flex items-center gap-2 text-neutral-500">
            <Loader2 className="h-3 w-3 animate-spin" />
            <span className="text-[10px]">Thinking...</span>
          </div>
        ) : (
          <div className="prose prose-invert prose-sm prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0.5 prose-headings:my-2 prose-headings:leading-relaxed prose-strong:text-white prose-code:!text-xs prose-code:bg-neutral-800 prose-code:px-1 prose-code:py-0.5 prose-code:rounded prose-code:text-neutral-300 prose-pre:!text-xs prose-pre:bg-neutral-800 prose-pre:p-2 prose-pre:leading-normal prose-pre:overflow-x-auto prose-pre:whitespace-pre-wrap prose-pre:break-words overflow-wrap-anywhere max-w-none !text-xs !leading-relaxed break-words">
            <ReactMarkdown>{message.content || ""}</ReactMarkdown>
          </div>
        )}

        {/* Show stopped message */}
        {message.status === "stopped" && !message.content && (
          <div className="text-[10px] text-orange-400">
            Generation stopped by user
          </div>
        )}

        {/* File changes badges */}
        {FEATURES.showFileOperations && fileActivities.length > 0 && (
          <div className="mt-3 border-t border-neutral-800 pt-2">
            <div className="mb-2 flex items-center gap-1.5 text-[9px] font-bold tracking-wider text-neutral-600 uppercase">
              <FileText className="h-2.5 w-2.5" />
              File Operations
            </div>
            <div className="flex flex-wrap gap-1.5">
              {fileActivities.flatMap((activity, activityIndex) => {
                const isRead = activity.content?.tool === "readFiles";
                const filesRaw = isRead
                  ? activity.content?.files || []
                  : activity.content?.files || [];
                const files = Array.isArray(filesRaw) ? filesRaw : [filesRaw];

                return files
                  .filter((f: any) => f)
                  .map((f: any, fileIndex: number) => {
                    // Handle both formats: string path or { path: string } object
                    const filePath = typeof f === "string" ? f : f.path;
                    if (!filePath) return null;

                    // Use composite key to ensure uniqueness (Activity has no stable id on the client)
                    const key = `${activityIndex}-${fileIndex}-${filePath}`;

                    return (
                      <button
                        key={key}
                        onClick={() => {
                          const file = fileTree.find(
                            (n) => n.path === filePath,
                          ) || {
                            id: filePath,
                            name: filePath.split("/").pop() || filePath,
                            path: filePath,
                            type: "file" as const,
                          };
                          onFileClick(file as FileNode);
                        }}
                        className="flex items-center gap-1.5 border border-neutral-800 bg-black px-2 py-1 text-[10px] text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200"
                      >
                        {isRead ? (
                          <FileText className="h-3 w-3 text-blue-500" />
                        ) : (
                          <FilePlus className="h-3 w-3 text-green-500" />
                        )}
                        {filePath.split("/").pop()}
                      </button>
                    );
                  })
                  .filter(Boolean);
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
