import { Brain, ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import type { ThinkingBlock as ThinkingBlockType } from "./types";

interface ThinkingBlockProps {
  blocks: ThinkingBlockType[];
}

export function ThinkingBlock({ blocks }: ThinkingBlockProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  if (blocks.length === 0) return null;

  return (
    <div className="mb-3 border border-neutral-800 bg-black">
      {/* Header - Clickable to expand/collapse */}
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center justify-between p-2 transition-colors hover:bg-neutral-900/50"
        type="button"
      >
        <div className="flex items-center gap-1.5 text-[9px] font-bold tracking-wider text-neutral-600 uppercase">
          <Brain className="h-3 w-3" />
          Thoughts ({blocks.length})
        </div>
        {isExpanded ? (
          <ChevronDown className="h-3 w-3 text-neutral-600" />
        ) : (
          <ChevronRight className="h-3 w-3 text-neutral-600" />
        )}
      </button>

      {/* Content - Collapsible with fixed height scrolling */}
      {isExpanded && (
        <div className="max-h-[200px] overflow-y-auto border-t border-neutral-800 p-2">
          <div className="space-y-2">
            {blocks.map((block, index) => (
              <div
                key={`${block.timestamp}-${index}`}
                className="border-l-2 border-neutral-800 pl-2"
              >
                {/* Timestamp */}
                {block.timestamp && (
                  <div className="mb-1 text-[8px] text-neutral-700">
                    {new Date(block.timestamp).toLocaleTimeString()}
                  </div>
                )}
                {/* Thinking content */}
                <div className="prose prose-invert prose-xs prose-p:my-0.5 prose-p:text-neutral-500 prose-strong:text-neutral-400 prose-headings:text-neutral-400 prose-headings:my-1 max-w-none font-mono text-[10px] leading-relaxed text-neutral-500">
                  <ReactMarkdown>{block.content || ""}</ReactMarkdown>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
