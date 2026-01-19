import { useState, useRef, useEffect } from "react";
import { Paperclip, ArrowUp, Mic, Globe, X } from "lucide-react";
import { useNavigate } from "react-router";
// TODO: Re-enable Library feature - uncomment these imports:
import { authClient } from "../utils/auth-client";
// import { componentsApi } from "../api/endpoints/components";
import { logger } from "../utils/logger";
import { fileToDataUrl, isImageFile } from "../utils/image-attachments";
// TODO: Re-enable Library feature - uncomment this import:
// import { LibraryPopover } from "./library-popover";
import type { Component } from "../api/types";

export default function HomeInput() {
  const [prompt, setPrompt] = useState("");
  const [showLibrary, setShowLibrary] = useState(false);
  const [libraryComponents, setLibraryComponents] = useState<Component[]>([]);
  const [selectedComponents, setSelectedComponents] = useState<Component[]>([]);
  const [isLoadingLibrary, setIsLoadingLibrary] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const libraryButtonRef = useRef<HTMLButtonElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [referenceImages, setReferenceImages] = useState<{ dataUrl: string; name?: string }[]>([]);
  const navigate = useNavigate();
  // TODO: Re-enable Library feature - uncomment this line:
  const { data: session } = authClient.useSession();

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`;
    }
  }, [prompt]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const getCategoryBadgeColor = (category: string) => {
    const colors: Record<string, string> = {
      HERO: "bg-purple-500/20 text-purple-300 border-purple-500/30",
      FEATURE: "bg-blue-500/20 text-blue-300 border-blue-500/30",
      CTA: "bg-green-500/20 text-green-300 border-green-500/30",
      NAV: "bg-pink-500/20 text-pink-300 border-pink-500/30",
    };
    return (
      colors[category] ||
      "bg-neutral-500/20 text-neutral-300 border-neutral-500/30"
    );
  };

  const handleLibraryClick = async () => {
    // LIBRARY FEATURE: Coming Soon (MVP)
    // Intentionally no network calls here.
    logger.debug("Library feature coming soon (MVP) - no network call made");

    /* TODO: Re-enable Library feature - uncomment this code:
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
        total: response.total,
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
    // Add component to selected list (avoid duplicates)
    if (!selectedComponents.find((c) => c.id === component.id)) {
      setSelectedComponents([...selectedComponents, component]);
    }
  };

  const handleSelectAll = () => {
    setSelectedComponents(libraryComponents);
    setShowLibrary(false);
  };

  const removeComponent = (componentId: string) => {
    setSelectedComponents(
      selectedComponents.filter((c) => c.id !== componentId),
    );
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

  const handleSend = () => {
    if (!session) {
      navigate("/login");
      return;
    }

    if (!prompt.trim() && selectedComponents.length === 0 && referenceImages.length === 0) return;

    // Build the final prompt with selected components
    let finalPrompt = prompt;

    if (selectedComponents.length > 0) {
      const componentContext = selectedComponents.map((c) => ({
        id: c.id,
        category: c.category,
        style: c.style,
        theme: c.theme,
        variantName: c.variantName,
        reactCode: c.reactCode,
        description: c.description,
      }));

      // Pass components via navigation state to avoid URL encoding issues
      navigate(`/editor?prompt=${encodeURIComponent(finalPrompt)}`, {
        state: { selectedComponents: componentContext, referenceImages },
      });
    } else {
      navigate(`/editor?prompt=${encodeURIComponent(finalPrompt)}`, {
        state: referenceImages.length ? { referenceImages } : undefined,
      });
      setReferenceImages([]);
    }
  };

  return (
    <section
      id="create"
      className="flex min-h-[60vh] w-full scroll-mt-20 flex-col items-center justify-center px-4 pt-28 pb-20"
    >
      <div className="w-full max-w-2xl space-y-8">
        <h1 className="mb-6 text-center font-serif text-5xl font-light text-white">
          AI-powered sites that finally <br />{" "}
          <span className="bg-linear-to-tl from-blue-300 to-blue-800 bg-clip-text text-transparent">
            look human.
          </span>
        </h1>

        <p className="mb-10 text-center font-light text-gray-300">
          Describe your vision. We’ll turn it into design.
        </p>

        {/* Input Container - Sharp corners, industrial look */}
        <div className="relative flex w-full flex-col gap-2 border border-neutral-800 bg-neutral-900/50 p-3 shadow-2xl transition-all duration-200 focus-within:border-blue-600/50 hover:border-neutral-700">
          {/* Selected Components Tags */}
          {selectedComponents.length > 0 && (
            <div className="flex flex-wrap gap-2 border-b border-neutral-800 pb-2">
              {selectedComponents.map((component) => (
                <div
                  key={component.id}
                  className={`inline-flex items-center gap-1.5 border px-2 py-1 text-xs ${getCategoryBadgeColor(component.category)}`}
                >
                  <span>@{component.variantName.replace(/_/g, "-")}</span>
                  <button
                    onClick={() => removeComponent(component.id)}
                    className="transition-colors hover:text-white"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {referenceImages.length > 0 && (
            <div className="flex flex-wrap gap-2 border-b border-neutral-800 pb-2">
              {referenceImages.map((img, idx) => (
                <div
                  key={idx}
                  className="group relative overflow-hidden border border-neutral-700 bg-black"
                  title={img.name || "Reference image"}
                >
                  <img
                    src={img.dataUrl}
                    alt={img.name || `Reference image ${idx + 1}`}
                    className="h-20 w-20 object-cover"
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

          {/* Textarea Area */}
          <div className="relative flex flex-1 items-center">
            <textarea
              ref={textareaRef}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask Lua to create a prototype..."
              className="flex max-h-[35vh] min-h-[60px] w-full resize-none border-none bg-transparent px-2 py-2 text-base leading-snug text-white outline-none placeholder:text-neutral-500 focus:ring-0"
              rows={1}
            />
          </div>

          {/* Toolbar */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            {/* Left Actions */}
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

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handlePickImages}
                className="inline-flex h-8 w-8 items-center justify-center border border-neutral-800 bg-neutral-900 text-neutral-200 transition-colors hover:border-neutral-700 hover:bg-neutral-800"
                title="Attach images (max 2)"
                aria-label="Attach images"
              >
                <Paperclip className="h-4 w-4" />
              </button>

              <div className="group relative">
                <button
                  ref={libraryButtonRef}
                  type="button"
                  onClick={handleLibraryClick}
                  className="inline-flex h-8 cursor-not-allowed items-center gap-2 border border-neutral-800 bg-neutral-900 px-3 text-sm font-medium text-neutral-500 transition-colors hover:border-neutral-700 hover:bg-neutral-800"
                  title="Coming Soon"
                >
                  <Globe className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Library</span>
                </button>
                <div className="pointer-events-none absolute bottom-full left-0 mb-2 rounded bg-neutral-800 px-2 py-1 text-[10px] whitespace-nowrap text-neutral-300 opacity-0 shadow-lg transition-opacity group-hover:opacity-100">
                  Coming Soon
                </div>
              </div>
            </div>

            {/* Right Actions */}
            <div className="flex items-center gap-2">
              <button
                onClick={handleSend}
                disabled={!prompt.trim()}
                className="inline-flex h-8 w-8 items-center justify-center bg-white text-black transition-all hover:bg-neutral-200 disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-white"
                title="Send"
              >
                <ArrowUp className="h-5 w-5" />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* TODO: Re-enable Library feature - uncomment this component:
      <LibraryPopover
        isOpen={showLibrary}
        onClose={() => setShowLibrary(false)}
        components={libraryComponents}
        onSelectComponent={handleSelectComponent}
        onSelectAll={handleSelectAll}
        anchorRef={libraryButtonRef}
      />
      */}
    </section>
  );
}
