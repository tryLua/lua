import { Bell, ChevronDown, Code2, CreditCard, LogOut, Monitor, Settings, Sparkles, User, Download } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { cn } from "~/lib/utils";
import { authClient } from "~/utils/auth-client";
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

export function WorkspaceHeader({ mode, setMode, session, fileTree, isPro = false, projectId }: WorkspaceHeaderProps) {
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  // --- Close user menu on click outside ---
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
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
      console.error("Failed to download project", error);
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <header className={cn(
      "flex h-12 shrink-0 items-center justify-between border-b px-4",
      tokens.colors.background.surface,
      tokens.colors.border.subtle
    )}>
      {/* Mode Switcher */}
      <div className={cn(
        "flex items-center gap-1 p-0.5 rounded-lg border",
        tokens.colors.background.input,
        tokens.colors.border.subtle
      )}>
        <button
          onClick={() => setMode("code")}
          className={cn(
            "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all cursor-pointer",
            mode === "code"
              ? cn("bg-neutral-800 border border-neutral-700/80 text-white shadow-sm")
              : cn("text-neutral-500 hover:text-neutral-300 border border-transparent")
          )}
        >
          <Code2 className="h-3 w-3" />
          Code
        </button>
        <button
          onClick={() => setMode("preview")}
          className={cn(
            "flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all cursor-pointer",
            mode === "preview"
              ? cn("bg-neutral-800 border border-neutral-700/80 text-white shadow-sm")
              : cn("text-neutral-500 hover:text-neutral-300 border border-transparent")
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
              "flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-[11px] font-medium transition-all cursor-pointer",
              tokens.colors.border.subtle,
              tokens.colors.background.input,
              "hover:bg-neutral-800 hover:text-neutral-200 disabled:opacity-50 disabled:cursor-not-allowed"
            )}
          >
            <Download className="h-3.5 w-3.5" />
            {isDownloading ? "Zipping..." : "Download"}
          </button>
        )}
        <div className={cn(
          "hidden sm:flex h-8 items-center gap-0.5 rounded-md border p-1",
          tokens.colors.border.subtle,
          tokens.colors.background.input
        )}>
          <button
            className="flex aspect-square h-full items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200 cursor-pointer"
            aria-label="Notifications"
          >
            <Bell className="h-3.5 w-3.5" />
          </button>
          <div className="h-3 w-px bg-neutral-800 mx-0.5" />
          <Link
            to="/settings"
            className="flex aspect-square h-full items-center justify-center rounded-sm text-neutral-400 transition-colors hover:bg-neutral-800 hover:text-neutral-200 cursor-pointer"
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
              "flex h-8 items-center gap-2 rounded-md border pl-1.5 pr-2.5 transition-all cursor-pointer",
              tokens.colors.border.subtle,
              tokens.colors.background.input,
              isUserMenuOpen ? "bg-neutral-800 border-neutral-700" : "hover:bg-neutral-900"
            )}
          >
            <div className="flex h-5 w-5 items-center justify-center overflow-hidden rounded-sm bg-neutral-800 border border-neutral-700/50">
              {session?.user?.image ? (
                <img src={session.user.image} alt="User" className="h-full w-full object-cover" />
              ) : (
                <User className="h-3 w-3 text-neutral-400" />
              )}
            </div>
            <div className="flex flex-col items-start">
              <span className={cn("text-[11px] font-medium leading-none", tokens.colors.text.secondary)}>
                {session?.user?.name || "Guest"}
              </span>
            </div>
            <ChevronDown
              className={cn(
                "ml-0.5 h-3 w-3 text-neutral-500 transition-transform",
                isUserMenuOpen && "rotate-180"
              )}
            />
          </button>

          {isUserMenuOpen && (
            <div className="absolute right-0 top-full mt-2 w-56 rounded-lg border border-neutral-800 bg-neutral-900 shadow-lg shadow-black/50 z-50 overflow-hidden animate-in fade-in zoom-in-95 duration-100">
              <div className="p-2 border-b border-neutral-800">
                <div className="text-xs font-medium text-neutral-200">{session?.user?.name || "Guest"}</div>
                <div className="text-[10px] text-neutral-500">{session?.user?.email || ""}</div>
              </div>
              <div className="p-1">
                <Link to="/settings" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                  <User className="h-3.5 w-3.5 text-neutral-500" />
                  Profile
                </Link>
                <Link to="/settings" className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                  <CreditCard className="h-3.5 w-3.5 text-neutral-500" />
                  Billing & Plans
                </Link>
                <button className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-neutral-300 hover:bg-neutral-800 transition-colors text-left cursor-pointer">
                  <Sparkles className="h-3.5 w-3.5 text-neutral-500" />
                  Feature Preview
                </button>
              </div>
              <div className="p-1 border-t border-neutral-800">
                <button
                  onClick={() => authClient.signOut()}
                  className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-xs text-red-400 hover:bg-red-950/30 transition-colors text-left cursor-pointer"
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
