import { useState, useEffect, useRef } from "react";
import { X, Sparkles, AlertCircle, Loader2 } from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import { componentsApi } from "~/api/endpoints/components";
import { authClient } from "~/utils/auth-client";
import type { Component } from "~/api/types";
interface LibraryPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectComponent?: (component: Component) => void;
  onSelectAll?: () => void;
  onDataLoaded?: (components: Component[]) => void;
}
export function LibraryPopover({
  isOpen,
  onClose,
  onSelectComponent,
  onSelectAll,
  onDataLoaded,
}: LibraryPopoverProps) {
  const { data: session } = authClient.useSession();
  const popoverRef = useRef<HTMLDivElement>(null);
  const [components, setComponents] = useState<Component[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Fetch components when opened
  useEffect(() => {
    if (isOpen && session?.user?.id) {
      const fetchComponents = async () => {
        setIsLoading(true);
        setError(null);
        try {
          const response = await componentsApi.getUserComponents(session.user.id, {
            limit: 50,
          });
          setComponents(response.components);
          onDataLoaded?.(response.components);
        } catch (err) {
          console.error("Failed to fetch library components:", err);
          setError("Connection failed");
        } finally {
          setIsLoading(false);
        }
      };
      fetchComponents();
    }
  }, [isOpen, session?.user?.id]);
  // Close handlers
  useEffect(() => {
    if (!isOpen) return;
    const handleEscape = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    const handleClickOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        onClose();
      }
    };
    document.addEventListener("keydown", handleEscape);
    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("keydown", handleEscape);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isOpen, onClose]);
  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          ref={popoverRef}
          initial={{ opacity: 0, scaleY: 0, originY: 0 }}
          animate={{ opacity: 1, scaleY: 1 }}
          exit={{ opacity: 0, scaleY: 0 }}
          transition={{ duration: 0.15, ease: "easeOut" }}
          className={cn(
            "absolute left-0 top-full z-50 overflow-hidden",
            "w-[300px] max-h-[350px] border shadow-2xl",
            "rounded-none", // Sharp corners
            tokens.colors.background.surface,
            tokens.colors.border.subtle,
          )}
        >
          {/* Loading Bar */}
          <div className="relative h-[1px] w-full overflow-hidden bg-neutral-900">
            {isLoading && (
              <motion.div
                initial={{ x: "-100%" }}
                animate={{ x: "100%" }}
                transition={{ repeat: Infinity, duration: 1, ease: "linear" }}
                className="absolute inset-0 bg-blue-500"
              />
            )}
          </div>
          {/* Minimal Header */}
          <div className="flex items-center justify-between px-3 py-2 border-b border-neutral-800/50">
            <span className="text-[10px] font-bold uppercase tracking-widest text-neutral-500">
              {isLoading ? "Fetching..." : "Library"}
            </span>
            <div className="flex items-center gap-2">
              {components.length > 0 && onSelectAll && (
                <button
                  onClick={onSelectAll}
                  className="text-[9px] font-bold text-blue-500 hover:text-blue-400 uppercase tracking-tighter"
                >
                  All
                </button>
              )}
              <button onClick={onClose} className="text-neutral-500 hover:text-neutral-200 transition-colors">
                <X className="h-3 w-3" />
              </button>
            </div>
          </div>
          {/* Compact Content */}
          <div className="custom-scrollbar max-h-[290px] overflow-y-auto bg-black/20">
            {isLoading && components.length === 0 ? (
              <div className="flex items-center justify-center py-10">
                <Loader2 className="h-4 w-4 text-neutral-800 animate-spin" />
              </div>
            ) : error ? (
              <div className="flex flex-col items-center justify-center py-10 text-center px-4">
                <AlertCircle className="h-4 w-4 text-red-900 mb-2" />
                <p className="text-[9px] text-neutral-600 uppercase font-bold">{error}</p>
              </div>
            ) : components.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-12 text-center px-6">
                <p className="text-[10px] text-neutral-600 font-medium">Empty library</p>
              </div>
            ) : (
              <div className="flex flex-col divide-y divide-neutral-900">
                {components.map((component) => (
                  <button
                    key={component.id}
                    onClick={() => {
                      onSelectComponent?.(component);
                      onClose();
                    }}
                    className="group flex items-center gap-3 p-2 hover:bg-neutral-900 transition-colors w-full text-left rounded-none border-l-2 border-transparent hover:border-blue-500"
                  >
                    <div className="h-8 w-12 flex-shrink-0 bg-neutral-900 border border-neutral-800 overflow-hidden rounded-none">
                      {component.screenshot ? (
                        <img
                          src={component.screenshot}
                          alt=""
                          className="h-full w-full object-cover object-top opacity-60 group-hover:opacity-100"
                        />
                      ) : (
                        <div className="flex h-full w-full items-center justify-center">
                          <Sparkles className="h-2 w-2 text-neutral-800" />
                        </div>
                      )}
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between">
                        <span className="truncate text-[10px] font-medium text-neutral-400 group-hover:text-neutral-100 uppercase tracking-tight">
                          {component.variantName.replace(/_/g, " ")}
                        </span>
                        <span className="text-[8px] font-mono text-neutral-700 group-hover:text-blue-900 transition-colors">
                          {component.category.slice(0, 3)}
                        </span>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
