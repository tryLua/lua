import {
  Bell,
  ChevronDown,
  Code2,
  CreditCard,
  LogOut,
  Monitor,
  Settings,
  Sparkles,
  User,
  Download,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { cn } from "~/lib/utils";
import { authClient } from "~/utils/auth-client";
import { logger } from "~/utils/logger";
import { tokens } from "~/styles/tokens";
import type { ViewMode, FileNode } from "./types";
import { projectsApi } from "~/api/endpoints/projects";

interface WorkspaceHeaderProps {
  mode: ViewMode;
  setMode: (mode: ViewMode) => void;
  session: any;
  fileTree: FileNode[];
  isPro?: boolean;
  projectId?: string;
}

export function WorkspaceHeader({
  mode,
  setMode,
  session,
  fileTree,
  isPro = false,
  projectId,
}: WorkspaceHeaderProps) {
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // --- Close user menu on click outside ---
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        userMenuRef.current &&
        !userMenuRef.current.contains(event.target as Node)
      ) {
        setIsUserMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleDownload = async () => {
    if (!projectId) return;

    setIsDownloading(true);
    try {
      const blob = await projectsApi.download(projectId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `project-${projectId}.tar.gz`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      logger.error("Failed to download project", { error, projectId });
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <header
      className={cn(
        "flex h-12 shrink-0 items-center justify-between border-b px-4",
        tokens.colors.background.surface,
        tokens.colors.border.subtle,
      )}
    >
      {/* Mode Switcher */}
      <div
        className={cn(
          "flex items-center gap-1 rounded-lg border p-0.5",
          tokens.colors.background.input,
          tokens.colors.border.subtle,
        )}
      >
        <button
          onClick={() => setMode("code")}
          className={cn(
            "flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all",
            mode === "code"
              ? cn(
                  "border border-neutral-700/80 bg-neutral-800 text-white shadow-sm",
                )
              : cn(
                  "border border-transparent text-neutral-500 hover:text-neutral-300",
                ),
          )}
        >
          <Code2 className="h-3 w-3" />
          Code
        </button>
        <button
          onClick={() => setMode("preview")}
          className={cn(
            "flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all",
            mode === "preview"
              ? cn(
                  "border border-neutral-700/80 bg-neutral-800 text-white shadow-sm",
                )
              : cn(
                  "border border-transparent text-neutral-500 hover:text-neutral-300",
                ),
          )}
        >
          <Monitor className="h-3 w-3" />
          Preview
        </button>
      </div>

      {/* Right Side Controls */}
      <div className="flex items-center gap-2">
        {isPro && projectId && (
          <button
            onClick={handleDownload}
            disabled={isDownloading}
            className={cn(
              "flex h-8 cursor-pointer items-center gap-1.5 rounded-md border px-2.5 text-[11px] font-medium transition-all",
              tokens.colors.border.subtle,
              tokens.colors.background.input,
              "hover:bg-neutral-800 hover:text-neutral-200 disabled:cursor-not-allowed disabled:opacity-50",
            )}
          >
            <Download className="h-3.5 w-3.5" />
            {isDownloading ? "Zipping..." : "Download"}
          </button>
        )}
        <div
          className={cn(
            "hidden h-8 items-center gap-0.5 rounded-md border p-1 sm:flex",
            tokens.colors.border.subtle,
            tokens.colors.background.input,
          )}
        >
          <button
            className="flex aspect-square h-full cursor-pointer items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200"
            aria-label="Notifications"
          >
            <Bell className="h-3.5 w-3.5" />
          </button>
          <div className="mx-0.5 h-3 w-px bg-neutral-800" />
          <Link
            to="/settings"
            className="flex aspect-square h-full cursor-pointer items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200"
            aria-label="Settings"
          >
            <Settings className="h-3.5 w-3.5" />
          </Link>
        </div>

        {/* User Profile Dropdown */}
        <div className="relative" ref={userMenuRef}>
          <button
            onClick={() => setIsUserMenuOpen(!isUserMenuOpen)}
            className={cn(
              "flex h-8 cursor-pointer items-center gap-2 rounded-md border pr-2.5 pl-1.5 transition-all",
              tokens.colors.border.subtle,
              tokens.colors.background.input,
              isUserMenuOpen
                ? "border-neutral-700 bg-neutral-800"
                : "hover:bg-neutral-900",
            )}
          >
            <div className="flex h-5 w-5 items-center justify-center overflow-hidden rounded-sm border border-neutral-700/50 bg-neutral-800">
              {session?.user?.image ? (
                <img
                  src={session.user.image}
                  alt="User"
                  className="h-full w-full object-cover"
                />
              ) : (
                <User className="h-3 w-3 text-neutral-400" />
              )}
            </div>
            <div className="flex flex-col items-start">
              <span
                className={cn(
                  "text-[11px] leading-none font-medium",
                  tokens.colors.text.secondary,
                )}
              >
                {session?.user?.name || "Guest"}
              </span>
            </div>
            <ChevronDown
              className={cn(
                "ml-0.5 h-3 w-3 text-neutral-500 transition-transform",
                isUserMenuOpen && "rotate-180",
              )}
            />
          </button>

          {isUserMenuOpen && (
            <div className="animate-in fade-in zoom-in-95 absolute top-full right-0 z-50 mt-2 w-56 overflow-hidden rounded-lg border border-neutral-800 bg-neutral-900 shadow-lg shadow-black/50 duration-100">
              <div className="border-b border-neutral-800 p-2">
                <div className="text-xs font-medium text-neutral-200">
                  {session?.user?.name || "Guest"}
                </div>
                <div className="text-[10px] text-neutral-500">
                  {session?.user?.email || ""}
                </div>
              </div>
              <div className="p-1">
                <Link
                  to="/settings"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-neutral-300 transition-colors hover:bg-neutral-800"
                >
                  <User className="h-3.5 w-3.5 text-neutral-500" />
                  Profile
                </Link>
                <Link
                  to="/settings"
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-neutral-300 transition-colors hover:bg-neutral-800"
                >
                  <CreditCard className="h-3.5 w-3.5 text-neutral-500" />
                  Billing & Plans
                </Link>
                <button className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-neutral-300 transition-colors hover:bg-neutral-800">
                  <Sparkles className="h-3.5 w-3.5 text-neutral-500" />
                  Feature Preview
                </button>
              </div>
              <div className="border-t border-neutral-800 p-1">
                <button
                  onClick={() => authClient.signOut()}
                  className="flex w-full cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs text-red-400 transition-colors hover:bg-red-950/30"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Log out
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
