import { useState, useRef, useEffect } from "react";
import { CornerDownLeft, Library, Paperclip, X } from "lucide-react";
// TODO: Re-enable library feature - uncomment these imports:
// import { authClient } from "~/utils/auth-client";
// import { componentsApi } from "~/api/endpoints/components";
import { logger } from "~/utils/logger";
import { fileToDataUrl, isImageFile } from "~/utils/image-attachments";
// TODO: Re-enable library feature - uncomment this import:
// import { LibraryPopover } from "../library-popover";
import type { Component } from "~/api/types";

interface ChatInputProps {
  chatInput: string;
  setChatInput: (value: string) => void;
  isLoading: boolean;
  onSend: (text?: string, selectedComponents?: any[], referenceImages?: any[]) => void;
  onStop?: () => void;
}

export function ChatInput({
  chatInput,
  setChatInput,
  isLoading,
  onSend,
  onStop,
}: ChatInputProps) {
  // TODO: Re-enable library feature - uncomment this line:
  // const { data: session } = authClient.useSession();

  // LIBRARY FEATURE: Coming Soon - disabled for MVP
  // To re-enable:
  // 1. Uncomment the imports at the top (authClient, componentsApi, LibraryPopover)
  // 2. Uncomment the session hook above
  // 3. Uncomment the handleLibraryClick function below
  // 4. Uncomment the LibraryPopover component at the bottom
  // 5. Change the library button to use handleLibraryClick instead of showing tooltip
  const [showLibrary, setShowLibrary] = useState(false);
  const [libraryComponents, setLibraryComponents] = useState<Component[]>([]);
  const [selectedComponents, setSelectedComponents] = useState<Component[]>([]);
  const [isLoadingLibrary, setIsLoadingLibrary] = useState(false);
  const libraryButtonRef = useRef<HTMLButtonElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [referenceImages, setReferenceImages] = useState<{ dataUrl: string; name?: string }[]>([]);

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 120)}px`;
    }
  }, [chatInput]);

  const handleSend = () => {
    onSend(undefined, selectedComponents, referenceImages);
    setSelectedComponents([]);
    setReferenceImages([]);
  };

  const handlePickImages = () => {
    fileInputRef.current?.click();
  };

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files || files.length === 0) return;

    const incoming = Array.from(files).filter(isImageFile);
    if (incoming.length === 0) return;

    const remaining = Math.max(0, 2 - referenceImages.length);
    const toAdd = incoming.slice(0, remaining);

    const next: { dataUrl: string; name?: string }[] = [];
    for (const f of toAdd) {
      const dataUrl = await fileToDataUrl(f);
      next.push({ dataUrl, name: f.name });
    }

    if (next.length) {
      setReferenceImages((prev) => [...prev, ...next].slice(0, 2));
    }
  };

  const removeReferenceImage = (idx: number) => {
    setReferenceImages((prev) => prev.filter((_, i) => i !== idx));
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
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
    return (
      colors[category] || { bg: "bg-neutral-500/20", text: "text-neutral-400" }
    );
  };

  const handleLibraryClick = async () => {
    // LIBRARY FEATURE: Coming Soon (MVP)
    // Intentionally no network calls here.
    logger.debug("Library feature coming soon (MVP) - no network call made");

    /* TODO: Re-enable library feature - uncomment this code:
    if (!session?.user?.id) {
      logger.warn("No user session found. Please log in.");
      return;
    }

    if (showLibrary) {
      setShowLibrary(false);
      return;
    }

    setIsLoadingLibrary(true);
    try {
      logger.debug("Fetching library components for user", {
        userId: session.user.id,
      });
      const response = await componentsApi.getUserComponents(session.user.id, {
        limit: 20,
      });
      setLibraryComponents(response.components);
      setShowLibrary(true);
      logger.debug("Fetched library components", {
        count: response.components?.length,
      });
    } catch (error) {
      logger.error("Failed to fetch library components", { error });
    } finally {
      setIsLoadingLibrary(false);
    }
    */
  };

  const handleSelectComponent = (component: Component) => {
    if (!selectedComponents.find((c) => c.id === component.id)) {
      setSelectedComponents((prev) => [...prev, component]);
    }
  };

  const handleSelectAll = () => {
    setSelectedComponents(libraryComponents);
  };

  const removeComponent = (componentId: string) => {
    setSelectedComponents((prev) => prev.filter((c) => c.id !== componentId));
  };

  return (
    <div className="border-t border-neutral-800 p-3">
      <div className="relative flex flex-col gap-2 border border-neutral-800 bg-neutral-900/50 p-2 transition-all focus-within:border-neutral-700">
        {/* Selected Components Tags */}
        {referenceImages.length > 0 && (
          <div className="flex flex-wrap gap-2 px-2 pt-1 pb-0.5">
            {referenceImages.map((img, idx) => (
              <div
                key={idx}
                className="group relative overflow-hidden border border-neutral-700 bg-black"
                title={img.name || "Reference image"}
              >
                <img
                  src={img.dataUrl}
                  alt={img.name || `Reference image ${idx + 1}`}
                  className="h-16 w-16 object-cover"
                />
                <button
                  type="button"
                  onClick={() => removeReferenceImage(idx)}
                  className="absolute top-1 right-1 rounded bg-black/60 p-0.5 text-neutral-200 opacity-0 transition-opacity group-hover:opacity-100"
                  aria-label="Remove image"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        {selectedComponents.length > 0 && (
          <div className="flex flex-wrap gap-1.5 px-2 pt-1 pb-0.5">
            {selectedComponents.map((component) => {
              const colors = getCategoryBadgeColor(component.category);
              return (
                <div
                  key={component.id}
                  className={`inline-flex items-center gap-1 border px-2 py-0.5 text-xs font-medium ${colors.bg} ${colors.text} border-current/20`}
                >
                  <span>@{component.variantName.replace(/_/g, "-")}</span>
                  <button
                    onClick={() => removeComponent(component.id)}
                    className="transition-opacity hover:opacity-80"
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
          ref={textareaRef}
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask Lua to edit or generate code..."
          disabled={isLoading}
          rows={1}
          className="min-h-10 w-full resize-none bg-transparent px-2 py-1 text-xs font-light text-white placeholder:text-neutral-600 focus:outline-none disabled:opacity-50"
        />
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          multiple
          className="hidden"
          onChange={(e) => {
            void handleFilesSelected(e.target.files);
            e.currentTarget.value = "";
          }}
        />

        <div className="flex items-center justify-between px-1 pt-1">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handlePickImages}
              className="flex h-6 w-6 items-center justify-center border border-neutral-800 bg-neutral-900/50 text-neutral-300 transition-colors hover:border-neutral-700 hover:bg-neutral-800"
              title="Attach images (max 2)"
              aria-label="Attach images"
            >
              <Paperclip className="h-3.5 w-3.5" />
            </button>

            <div className="group relative">
            <button
              ref={libraryButtonRef}
              onClick={handleLibraryClick}
              className="flex cursor-not-allowed items-center gap-1.5 border border-neutral-800 bg-neutral-900/50 px-2 py-1 text-[10px] font-medium text-neutral-500 transition-colors hover:border-neutral-700 hover:bg-neutral-800"
              title="Coming Soon"
            >
              <Library className="h-3 w-3" />
              Library
            </button>
            {/* Coming Soon Tooltip (hover) */}
            <div className="pointer-events-none absolute bottom-full left-0 mb-2 rounded bg-neutral-800 px-2 py-1 text-[10px] whitespace-nowrap text-neutral-300 opacity-0 shadow-lg transition-opacity group-hover:opacity-100">
              Coming Soon
            </div>
          </div>
          </div>
          {isLoading ? (
            <button
              onClick={onStop}
              className="flex h-6 w-6 items-center justify-center bg-red-500/20 text-red-400 transition-all hover:bg-red-500/30 hover:text-red-300"
              title="Stop generation"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button
              onClick={handleSend}
              disabled={!chatInput && referenceImages.length === 0}
              className={`flex h-6 w-6 items-center justify-center transition-all ${
                chatInput
                  ? "bg-neutral-200 text-black hover:bg-white"
                  : "cursor-not-allowed bg-neutral-800 text-neutral-500"
              }`}
            >
              <CornerDownLeft className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* TODO: Re-enable library feature - uncomment this component:
      <LibraryPopover
        isOpen={showLibrary}
        onClose={() => setShowLibrary(false)}
        components={libraryComponents}
        onSelectComponent={handleSelectComponent}
        onSelectAll={handleSelectAll}
        anchorRef={libraryButtonRef}
      />
      */}
    </div>
  );
}
