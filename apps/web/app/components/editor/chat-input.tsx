import { CornerDownLeft, Library } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

interface ChatInputProps {
  chatInput: string;
  setChatInput: (value: string) => void;
  isLoading: boolean;
  onSend: (text?: string) => void;
}

export function ChatInput({ chatInput, setChatInput, isLoading, onSend }: ChatInputProps) {
  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSend();
    }
  };

  return (
    <div className="p-3">
      <div className={cn(
        "relative flex flex-col gap-2 rounded-xl border p-2 transition-all",
        tokens.colors.border.subtle,
        tokens.colors.background.input,
        "focus-within:border-neutral-700 focus-within:shadow-md"
      )}>
        <textarea
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask Lua to edit or generate code..."
          disabled={isLoading}
          className={cn(
            "w-full resize-none bg-transparent px-2 py-1 text-xs focus:outline-none min-h-10 disabled:opacity-50",
            tokens.colors.text.primary,
            "placeholder:text-neutral-600"
          )}
        />
        <div className="flex items-center justify-between px-1 pt-1">
          <button className={cn(
            "flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] font-medium transition-colors border cursor-pointer",
            tokens.colors.background.surface,
            tokens.colors.border.subtle,
            tokens.colors.text.secondary,
            "hover:bg-neutral-800 hover:text-neutral-200 hover:border-neutral-700"
          )}>
            <Library className="h-3 w-3" />
            Library
          </button>
          <button
            onClick={() => onSend()}
            disabled={!chatInput || isLoading}
            className={cn(
              "flex h-6 w-6 items-center justify-center rounded-md transition-all",
              chatInput && !isLoading
                ? "bg-neutral-200 text-black hover:bg-white shadow-sm cursor-pointer"
                : "bg-neutral-800 text-neutral-500 cursor-not-allowed"
            )}
          >
            <CornerDownLeft className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
