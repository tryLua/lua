import { Brain, ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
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
        className="w-full flex items-center justify-between p-2 hover:bg-neutral-900/50 transition-colors"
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
        <div className="border-t border-neutral-800 p-2 max-h-[200px] overflow-y-auto">
          <div className="space-y-2">
            {blocks.map((block, index) => (
              <div
                key={`${block.timestamp}-${index}`}
                className="border-l-2 border-neutral-800 pl-2"
              >
                {/* Timestamp */}
                {block.timestamp && (
                  <div className="text-[8px] text-neutral-700 mb-1">
                    {new Date(block.timestamp).toLocaleTimeString()}
                  </div>
                )}
                {/* Thinking content */}
                <div className="font-mono text-[10px] leading-relaxed text-neutral-500 whitespace-pre-wrap">
                  {block.content}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
