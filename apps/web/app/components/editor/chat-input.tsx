import { useState, useRef } from "react";
import { CornerDownLeft, Library, X } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import { authClient } from "~/utils/auth-client";
import { componentsApi } from "~/api/endpoints/components";
import { LibraryPopover } from "../library-popover";
import type { Component } from "~/api/types";

interface ChatInputProps {
  chatInput: string;
  setChatInput: (value: string) => void;
  isLoading: boolean;
  onSend: (text?: string, selectedComponents?: any[]) => void;
}

export function ChatInput({ chatInput, setChatInput, isLoading, onSend }: ChatInputProps) {
  const { data: session } = authClient.useSession();
  const [showLibrary, setShowLibrary] = useState(false);
  const [libraryComponents, setLibraryComponents] = useState<Component[]>([]);
  const [selectedComponents, setSelectedComponents] = useState<Component[]>([]);
  const [isLoadingLibrary, setIsLoadingLibrary] = useState(false);
  const libraryButtonRef = useRef<HTMLButtonElement>(null);

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      onSend(undefined, selectedComponents);
    }
  };

  const getCategoryBadgeColor = (category: string) => {
    const colors: Record<string, { bg: string; text: string }> = {
      HERO: { bg: "bg-blue-500/20", text: "text-blue-400" },
      FEATURE: { bg: "bg-purple-500/20", text: "text-purple-400" },
      CTA: { bg: "bg-green-500/20", text: "text-green-400" },
      SOCIAL_PROOF: { bg: "bg-orange-500/20", text: "text-orange-400" },
      NAV: { bg: "bg-cyan-500/20", text: "text-cyan-400" },
      FOOTER: { bg: "bg-pink-500/20", text: "text-pink-400" },
      PRICING: { bg: "bg-yellow-500/20", text: "text-yellow-400" },
      FAQ: { bg: "bg-indigo-500/20", text: "text-indigo-400" },
    };
    return colors[category] || { bg: "bg-neutral-500/20", text: "text-neutral-400" };
  };

  const handleLibraryClick = async () => {
    if (!session?.user?.id) {
      console.log("❌ No user session found. Please log in.");
      return;
    }

    if (showLibrary) {
      setShowLibrary(false);
      return;
    }

    setIsLoadingLibrary(true);
    try {
      console.log("📚 Fetching library components for user:", session.user.id);
      const response = await componentsApi.getUserComponents(session.user.id, {
        limit: 20,
      });
      setLibraryComponents(response.components);
      setShowLibrary(true);
      console.log("✅ Library components:", response);
    } catch (error) {
      console.error("❌ Failed to fetch library components:", error);
    } finally {
      setIsLoadingLibrary(false);
    }
  };

  const handleSelectComponent = (component: Component) => {
    if (!selectedComponents.find(c => c.id === component.id)) {
      setSelectedComponents(prev => [...prev, component]);
    }
  };

  const handleSelectAll = () => {
    setSelectedComponents(libraryComponents);
  };

  const removeComponent = (componentId: string) => {
    setSelectedComponents(prev => prev.filter(c => c.id !== componentId));
  };

  return (
    <div className="p-3">
      <div className={cn(
        "relative flex flex-col gap-2 rounded-xl border p-2 transition-all",
        tokens.colors.border.subtle,
        tokens.colors.background.input,
        "focus-within:border-neutral-700 focus-within:shadow-md"
      )}>
        {/* Selected Components Tags */}
        {selectedComponents.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-2 pt-1 pb-0.5">
            {selectedComponents.map((component) => {
              const colors = getCategoryBadgeColor(component.category);
              return (
                <div
                  key={component.id}
                  className={cn(
                    "inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium border",
                    colors.bg,
                    colors.text,
                    "border-current/20"
                  )}
                >
                  <span>@{component.variantName.replace(/_/g, "-")}</span>
                  <button
                    onClick={() => removeComponent(component.id)}
                    className="hover:opacity-80 transition-opacity"
                    aria-label="Remove component"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
          </div>
        )}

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
          <button 
            ref={libraryButtonRef}
            onClick={handleLibraryClick}
            disabled={isLoadingLibrary}
            className={cn(
              "flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] font-medium transition-colors border cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
              tokens.colors.background.surface,
              tokens.colors.border.subtle,
              tokens.colors.text.secondary,
              "hover:bg-neutral-800 hover:text-neutral-200 hover:border-neutral-700"
            )}>
            <Library className="h-3 w-3" />
            {isLoadingLibrary ? "Loading..." : "Library"}
          </button>
          <button
            onClick={() => onSend(undefined, selectedComponents)}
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

      {/* Library Popover */}
      <LibraryPopover
        isOpen={showLibrary}
        onClose={() => setShowLibrary(false)}
        components={libraryComponents}
        onSelectComponent={handleSelectComponent}
        onSelectAll={handleSelectAll}
        anchorRef={libraryButtonRef}
      />
    </div>
  );
}
