import { useState, useEffect, useRef } from "react";
import { X, Sparkles } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import type { Component } from "~/api/types";

interface LibraryPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  components: Component[];
  onSelectComponent?: (component: Component) => void;
  onSelectAll?: () => void;
  anchorRef?: React.RefObject<HTMLElement | null>;
}

export function LibraryPopover({
  isOpen,
  onClose,
  components,
  onSelectComponent,
  onSelectAll,
  anchorRef,
}: LibraryPopoverProps) {
  const popoverRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ top: 0, left: 0 });

  // Position popover relative to anchor
  useEffect(() => {
    if (isOpen && anchorRef?.current && popoverRef.current) {
      const anchorRect = anchorRef.current.getBoundingClientRect();
      const popoverRect = popoverRef.current.getBoundingClientRect();

      setPosition({
        top: anchorRect.top - popoverRect.height - 10,
        left: anchorRect.left,
      });
    }
  }, [isOpen, anchorRef]);

  // Close on escape
  useEffect(() => {
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    if (isOpen) {
      document.addEventListener("keydown", handleEscape);
      return () => document.removeEventListener("keydown", handleEscape);
    }
  }, [isOpen, onClose]);

  // Close on click outside
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        popoverRef.current &&
        !popoverRef.current.contains(e.target as Node) &&
        anchorRef?.current &&
        !anchorRef.current.contains(e.target as Node)
      ) {
        onClose();
      }
    };
    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
      return () =>
        document.removeEventListener("mousedown", handleClickOutside);
    }
  }, [isOpen, onClose, anchorRef]);

  if (!isOpen) return null;

  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 z-40" onClick={onClose} />

      {/* Popover */}
      <div
        ref={popoverRef}
        style={{
          position: "fixed",
          top: `${position.top}px`,
          left: `${position.left}px`,
        }}
        className={cn(
          "z-50 max-h-[500px] w-[500px] overflow-hidden",
          "border shadow-2xl backdrop-blur-sm",
          tokens.colors.background.surface,
          tokens.colors.border.subtle,
          "animate-in fade-in-0 zoom-in-95 duration-200",
        )}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-neutral-800 px-4 py-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-neutral-100">
              Your Component Library
            </h3>
            <span className="text-xs text-neutral-500">
              ({components.length} {components.length === 1 ? "item" : "items"})
            </span>
          </div>
          <div className="flex items-center gap-2">
            {components.length > 0 && onSelectAll && (
              <button
                onClick={onSelectAll}
                className="text-xs text-blue-400 transition-colors hover:text-blue-300"
              >
                Select All
              </button>
            )}
            <button
              onClick={onClose}
              className="text-neutral-400 transition-colors hover:text-neutral-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="custom-scrollbar max-h-[420px] overflow-y-auto">
          {components.length === 0 ? (
            <div className="flex flex-col items-center justify-center px-4 py-12 text-center">
              <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-neutral-800/50">
                <Sparkles className="h-8 w-8 text-neutral-600" />
              </div>
              <p className="mb-1 text-sm text-neutral-400">
                No components saved yet
              </p>
              <p className="text-xs text-neutral-600">
                Use the Chrome extension to capture components from any website
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2 p-3">
              {components.map((component) => (
                <ComponentCard
                  key={component.id}
                  component={component}
                  onClick={() => {
                    onSelectComponent?.(component);
                    onClose();
                  }}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

interface ComponentCardProps {
  component: Component;
  onClick: () => void;
}

function ComponentCard({ component, onClick }: ComponentCardProps) {
  const getCategoryColor = (category: string) => {
    const colors: Record<string, string> = {
      HERO: "text-purple-400 bg-purple-500/10 border-purple-500/20",
      FEATURE: "text-blue-400 bg-blue-500/10 border-blue-500/20",
      CTA: "text-green-400 bg-green-500/10 border-green-500/20",
      SOCIAL_PROOF: "text-yellow-400 bg-yellow-500/10 border-yellow-500/20",
      NAV: "text-pink-400 bg-pink-500/10 border-pink-500/20",
      FOOTER: "text-indigo-400 bg-indigo-500/10 border-indigo-500/20",
      PRICING: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
      FAQ: "text-orange-400 bg-orange-500/10 border-orange-500/20",
    };
    return (
      colors[category] ||
      "text-neutral-400 bg-neutral-500/10 border-neutral-500/20"
    );
  };

  const getStyleBadge = (style: string) => {
    const badges: Record<string, string> = {
      MINIMAL: "Minimal",
      CORPORATE: "Corporate",
      NEOBRUTALISM: "Neobrutalism",
      GLASSMORPHIC: "Glass",
      WEB3_FUTURISTIC: "Web3",
      CLASSIC: "Classic",
    };
    return badges[style] || style;
  };

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation(); // Prevent closing the popover
    onClick();
  };

  return (
    <button
      onClick={handleClick}
      className={cn(
        "group relative flex items-start gap-3 p-3 text-left transition-all",
        "border border-neutral-800 bg-neutral-900/30",
        "cursor-pointer hover:border-neutral-700 hover:bg-neutral-800/50",
      )}
    >
      {/* Component Preview */}
      <div
        className={cn(
          "flex h-16 w-20 flex-shrink-0 items-center justify-center border font-mono text-xs",
          "bg-gradient-to-br from-neutral-900 to-neutral-800",
          component.theme === "DARK"
            ? "border-neutral-700 text-neutral-500"
            : "border-neutral-600 text-neutral-400",
        )}
      >
        {component.screenshot ? (
          <img
            src={component.screenshot}
            alt={component.variantName}
            className="h-full w-full object-cover object-top"
            loading="lazy"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center font-mono text-xs text-neutral-500">
            {component.theme === "DARK" ? "🌙" : "☀️"}
          </div>
        )}
      </div>

      {/* Component Info */}
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex items-center gap-2">
          <span
            className={cn(
              "inline-flex items-center border px-1.5 py-0.5 text-[10px] font-medium",
              getCategoryColor(component.category),
            )}
          >
            {component.category}
          </span>
          <span className="text-[10px] text-neutral-600">•</span>
          <span className="text-[10px] text-neutral-500">
            {getStyleBadge(component.style)}
          </span>
        </div>

        <h4 className="mb-1 truncate text-xs font-medium text-neutral-200 group-hover:text-white">
          {component.variantName.replace(/_/g, " ")}
        </h4>

        {component.description && (
          <p className="line-clamp-2 text-[10px] leading-relaxed text-neutral-500">
            {component.description}
          </p>
        )}

        {/* Tags */}
        {component.tags && component.tags.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {component.tags.slice(0, 3).map((tag, idx) => (
              <span
                key={idx}
                className="border border-neutral-700/50 bg-neutral-800/50 px-1.5 py-0.5 text-[9px] text-neutral-500"
              >
                {tag}
              </span>
            ))}
            {component.tags.length > 3 && (
              <span className="text-[9px] text-neutral-600">
                +{component.tags.length - 3}
              </span>
            )}
          </div>
        )}

        {/* Feature Flags */}
        <div className="mt-2 flex gap-2 text-[9px] text-neutral-600">
          {component.hasImage && <span>🖼️ Image</span>}
          {component.hasVideo && <span>🎬 Video</span>}
          {component.hasForm && <span>📝 Form</span>}
        </div>
      </div>

      {/* Hover indicator */}
      <div className="absolute top-1/2 right-2 -translate-y-1/2 opacity-0 transition-opacity group-hover:opacity-100">
        <div className="text-neutral-400">→</div>
      </div>
    </button>
  );
}
