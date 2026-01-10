import { useState, useRef, useEffect } from "react";
import { Link, useNavigate } from "react-router";
import {
  Download,
  Settings,
  ChevronDown,
  Loader2,
  Lock,
  FolderOpen,
  LogOut,
  CreditCard,
  Globe,
  EyeOff,
  Share2,
  Users,
  Trash2,
} from "lucide-react";
import { authClient } from "~/utils/auth-client";
import { projectsApi } from "~/api/endpoints/projects";
import { logger } from "~/utils/logger";
import { useToast } from "~/components/ui/toast";
import type { ViewMode } from "./types";

interface EditorNavbarProps {
  mode: ViewMode;
  setMode: (mode: ViewMode) => void;
  onDownload?: () => void;
  projectId?: string;
  isPro: boolean;
}

export function EditorNavbar({
  mode,
  setMode,
  onDownload,
  projectId,
  isPro,
}: EditorNavbarProps) {
  const { data: session } = authClient.useSession();
  const navigate = useNavigate();
  const { toast } = useToast();
  const [showSettingsDropdown, setShowSettingsDropdown] = useState(false);
  const [showUserDropdown, setShowUserDropdown] = useState(false);
  const [showDownloadTooltip, setShowDownloadTooltip] = useState(false);
  const [showVisibilityTooltip, setShowVisibilityTooltip] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [isPublic, setIsPublic] = useState(false);
  const [isUpdatingVisibility, setIsUpdatingVisibility] = useState(false);
  const [isLoadingVisibility, setIsLoadingVisibility] = useState(true);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [projectName, setProjectName] = useState("");

  const settingsRef = useRef<HTMLDivElement>(null);
  const userRef = useRef<HTMLDivElement>(null);
  const downloadRef = useRef<HTMLButtonElement>(null);

  // Fetch project visibility and name
  useEffect(() => {
    if (!projectId) return;

    const fetchProjectVisibility = async () => {
      setIsLoadingVisibility(true);
      try {
        const project = await projectsApi.get(projectId);
        setIsPublic(project.visibility === "PUBLIC");
        setProjectName(project.name || "");
      } catch (error) {
        logger.error("Failed to fetch project data", { error, projectId });
      } finally {
        setIsLoadingVisibility(false);
      }
    };

    fetchProjectVisibility();
  }, [projectId]);

  // Close dropdowns when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        settingsRef.current &&
        !settingsRef.current.contains(event.target as Node)
      ) {
        setShowSettingsDropdown(false);
      }
      if (userRef.current && !userRef.current.contains(event.target as Node)) {
        setShowUserDropdown(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleDownloadClick = async () => {
    if (!isPro || !projectId || isDownloading) return;

    setIsDownloading(true);
    try {
      if (onDownload) await onDownload();
      setTimeout(() => {
        setIsDownloading(false);
      }, 500);
    } catch (error) {
      logger.error("Download failed", { error, projectId });
      setIsDownloading(false);
    }
  };

  const handleVisibilityClick = async (makePublic: boolean) => {
    if (!isPro) {
      navigate("/billing");
      setShowSettingsDropdown(false);
      return;
    }

    if (!projectId || isUpdatingVisibility) return;

    setIsUpdatingVisibility(true);
    try {
      await projectsApi.updateVisibility(projectId, makePublic);
      setIsPublic(makePublic);
    } catch (error) {
      logger.error("Failed to update visibility", {
        error,
        projectId,
        makePublic,
      });
      // Revert the UI state if the API call fails
    } finally {
      setIsUpdatingVisibility(false);
    }
  };

  const handleDeleteProject = async () => {
    if (!projectId || isDeleting) return;

    setIsDeleting(true);
    try {
      await projectsApi.delete(projectId);
      // Redirect to home page after successful deletion
      navigate("/");
    } catch (error) {
      logger.error("Failed to delete project", { error, projectId });
      toast({
        title: "Error",
        message: "Failed to delete project. Please try again.",
        variant: "error",
      });
      setIsDeleting(false);
    }
  };

  const handleSignOut = async () => {
    await authClient.signOut({
      fetchOptions: {
        onSuccess: () => {
          window.location.href = "/login";
        },
      },
    });
  };

  const avatarUrl = `https://api.dicebear.com/9.x/lorelei/svg?seed=${session?.user?.name || "User"}`;

  return (
    <nav className="flex h-14 w-full border-b border-neutral-800 bg-black">
      {/* Left Section - Logo (w-96 to match chat sidebar) */}
      <div className="flex w-96 items-center border-r border-neutral-800 px-6">
        <Link to="/" className="flex items-center gap-1">
          <img src="/icon.svg" className="h-7 w-7" alt="" />
          <span className="text-lg font-light tracking-wide text-white uppercase">
            Lua.
          </span>
        </Link>
      </div>

      {/* Right Section - Mode Switcher + Actions */}
      <div className="flex flex-1 items-center justify-between px-6">
        {/* Mode Switcher */}
        <div className="flex items-center gap-1 border border-neutral-800 bg-neutral-900 p-0.5">
          <button
            onClick={() => setMode("code")}
            className={`px-4 py-1.5 text-sm font-medium transition-colors ${
              mode === "code"
                ? "bg-neutral-800 text-white"
                : "text-neutral-500 hover:text-neutral-300"
            }`}
          >
            Code
          </button>
          <button
            onClick={() => setMode("preview")}
            className={`px-4 py-1.5 text-sm font-medium transition-colors ${
              mode === "preview"
                ? "bg-neutral-800 text-white"
                : "text-neutral-500 hover:text-neutral-300"
            }`}
          >
            Preview
          </button>
        </div>

        {/* Right Actions */}
        <div className="flex h-full items-center divide-x divide-neutral-800">
          {/* Download Button */}
          <div className="relative h-full">
            <button
              ref={downloadRef}
              onClick={handleDownloadClick}
              onMouseEnter={() => !isPro && setShowDownloadTooltip(true)}
              onMouseLeave={() => setShowDownloadTooltip(false)}
              disabled={!projectId || isDownloading}
              className={`flex h-full items-center gap-2 border-l border-neutral-800 px-4 text-sm font-light transition-colors ${
                isPro && projectId && !isDownloading
                  ? "text-neutral-400 hover:bg-neutral-900 hover:text-white"
                  : "cursor-not-allowed text-neutral-600"
              }`}
            >
              {isDownloading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              <span className="hidden md:block">
                {isDownloading ? "Downloading..." : "Download"}
              </span>
            </button>

            {/* Download Tooltip */}
            {showDownloadTooltip && !isPro && (
              <div className="absolute top-full left-1/2 z-50 mt-2 -translate-x-1/2 border border-neutral-800 bg-black px-3 py-2 text-xs font-light whitespace-nowrap text-neutral-400">
                Pro users can download
              </div>
            )}
          </div>

          {/* Settings Dropdown */}
          <div className="relative h-full" ref={settingsRef}>
            <button
              onClick={() => setShowSettingsDropdown(!showSettingsDropdown)}
              className="flex h-full items-center gap-2 px-4 text-sm font-light text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-white"
            >
              <FolderOpen className="h-4 w-4" />
              <span className="hidden md:block">Project</span>
              <ChevronDown
                className={`h-4 w-4 transition-transform ${showSettingsDropdown ? "rotate-180" : ""}`}
              />
            </button>

            {/* Settings Dropdown Menu */}
            {showSettingsDropdown && (
              <div className="absolute top-full right-0 z-50 w-56 border border-neutral-800 bg-black shadow-lg">
                <div className="py-1">
                  {/* Visibility Setting */}
                  <div className="border-b border-neutral-800 px-4 py-3">
                    <div className="mb-2 flex items-center justify-between">
                      <label className="block text-xs font-light tracking-wide text-neutral-500 uppercase">
                        Visibility
                      </label>
                      {!isPro && <Lock className="h-3 w-3 text-neutral-600" />}
                    </div>
                    <div
                      className="relative"
                      onMouseEnter={() =>
                        !isPro && setShowVisibilityTooltip(true)
                      }
                      onMouseLeave={() => setShowVisibilityTooltip(false)}
                    >
                      {isLoadingVisibility ? (
                        <div className="flex items-center justify-center py-1.5">
                          <Loader2 className="h-4 w-4 animate-spin text-neutral-500" />
                        </div>
                      ) : (
                        <div className="flex gap-2">
                          <button
                            onClick={() => handleVisibilityClick(false)}
                            disabled={isUpdatingVisibility}
                            className={`flex flex-1 items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-light transition-colors ${
                              isUpdatingVisibility
                                ? "cursor-not-allowed opacity-50"
                                : !isPublic && isPro
                                  ? "bg-white text-black"
                                  : isPro
                                    ? "border border-neutral-800 bg-neutral-900 text-neutral-400 hover:text-white"
                                    : "cursor-pointer border border-neutral-800 bg-neutral-900 text-neutral-600"
                            }`}
                          >
                            {isUpdatingVisibility && !isPublic ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <EyeOff className="h-3 w-3" />
                            )}
                            Private
                          </button>
                          <button
                            onClick={() => handleVisibilityClick(true)}
                            disabled={isUpdatingVisibility}
                            className={`flex flex-1 items-center justify-center gap-1.5 px-3 py-1.5 text-xs font-light transition-colors ${
                              isUpdatingVisibility
                                ? "cursor-not-allowed opacity-50"
                                : isPublic && isPro
                                  ? "bg-white text-black"
                                  : isPro
                                    ? "border border-neutral-800 bg-neutral-900 text-neutral-400 hover:text-white"
                                    : "cursor-pointer border border-neutral-800 bg-neutral-900 text-neutral-600"
                            }`}
                          >
                            {isUpdatingVisibility && isPublic ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <Globe className="h-3 w-3" />
                            )}
                            Public
                          </button>
                        </div>
                      )}

                      {/* Visibility Tooltip */}
                      {showVisibilityTooltip && !isPro && (
                        <div className="absolute top-full left-1/2 z-50 mt-2 -translate-x-1/2 border border-neutral-800 bg-black px-3 py-2 text-xs font-light whitespace-nowrap text-neutral-400">
                          Pro users can change visibility
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Delete Project - Top Position */}
                  <button
                    onClick={() => setShowDeleteConfirm(true)}
                    disabled={!projectId}
                    className="flex w-full items-center gap-3 border-b border-neutral-800 px-4 py-3 text-sm font-light text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-red-400 disabled:cursor-not-allowed disabled:text-neutral-600"
                  >
                    <Trash2 className="h-4 w-4" />
                    <span>Delete Project</span>
                  </button>

                  {/* Coming Soon Options */}
                  <div className="px-4 py-2">
                    <p className="text-xs font-light tracking-wide text-neutral-600 uppercase">
                      Coming Soon
                    </p>
                  </div>
                  <button
                    disabled
                    className="flex w-full cursor-not-allowed items-center gap-3 px-4 py-2 text-sm font-light text-neutral-600 opacity-50"
                  >
                    <Share2 className="h-4 w-4" />
                    <span>Share Link</span>
                  </button>
                  <button
                    disabled
                    className="flex w-full cursor-not-allowed items-center gap-3 px-4 py-2 text-sm font-light text-neutral-600 opacity-50"
                  >
                    <Users className="h-4 w-4" />
                    <span>Collaborators</span>
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* User Profile Dropdown */}
          <div className="relative h-full" ref={userRef}>
            <button
              onClick={() => setShowUserDropdown(!showUserDropdown)}
              className="flex h-full items-center gap-2 px-4 transition-colors hover:bg-neutral-900"
            >
              <div className="flex h-8 w-8 items-center justify-center rounded-full border border-neutral-700 bg-neutral-800">
                <img
                  src={avatarUrl}
                  alt={session?.user?.name || "User"}
                  className="h-full w-full rounded-full object-cover"
                />
              </div>
              <span className="hidden text-sm font-medium text-neutral-200 uppercase sm:block">
                {session?.user?.name || "User"}
              </span>
              <ChevronDown
                className={`h-4 w-4 text-neutral-500 transition-transform ${
                  showUserDropdown ? "rotate-180" : ""
                }`}
              />
            </button>

            {/* User Dropdown Menu */}
            {showUserDropdown && (
              <div className="ring-opacity-5 absolute top-full right-0 z-50 w-64 border border-neutral-700 bg-black shadow-lg ring-1 ring-black focus:outline-none">
                <div className="flex items-center gap-3 border-b border-neutral-700 px-4 py-3">
                  <div className="h-10 w-10 rounded-full border border-neutral-700 bg-neutral-800">
                    <img
                      src={avatarUrl}
                      alt={session?.user?.name || "User"}
                      className="h-full w-full rounded-full object-cover"
                    />
                  </div>
                  <div className="overflow-hidden">
                    <p className="truncate text-sm font-medium text-white uppercase">
                      {session?.user?.name || "User"}
                    </p>
                    <p className="truncate text-xs text-neutral-400">
                      {session?.user?.email}
                    </p>
                  </div>
                </div>
                <div className="flex flex-col">
                  <Link
                    to="/billing"
                    className="flex items-center gap-3 border-b border-neutral-700 px-4 py-3 text-sm font-light text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-white"
                    onClick={() => setShowUserDropdown(false)}
                  >
                    <CreditCard className="h-4 w-4" />
                    Billing
                  </Link>
                  <Link
                    to="/settings"
                    className="flex items-center gap-3 border-b border-neutral-700 px-4 py-3 text-sm font-light text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-white"
                    onClick={() => setShowUserDropdown(false)}
                  >
                    <Settings className="h-4 w-4" />
                    Settings
                  </Link>
                  <button
                    onClick={handleSignOut}
                    className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm font-light text-neutral-400 transition-colors hover:bg-neutral-900 hover:text-white"
                  >
                    <LogOut className="h-4 w-4" />
                    Sign Out
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Delete Confirmation Modal */}
      {showDeleteConfirm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80">
          <div className="w-full max-w-md border border-neutral-800 bg-neutral-950 p-6 shadow-xl">
            <h3 className="mb-2 text-lg font-medium text-white">
              Delete Project?
            </h3>
            <p className="mb-6 text-sm text-neutral-400">
              This will permanently delete{" "}
              <span className="font-medium text-white">
                &quot;{projectName}&quot;
              </span>{" "}
              and all its files, chat history, and previews. This action cannot
              be undone.
            </p>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => setShowDeleteConfirm(false)}
                disabled={isDeleting}
                className="px-4 py-2 text-sm font-light text-neutral-400 transition-colors hover:text-white disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleDeleteProject}
                disabled={isDeleting}
                className="flex items-center gap-2 bg-red-500/20 px-4 py-2 text-sm font-medium text-red-400 transition-colors hover:bg-red-500/30 disabled:opacity-50"
              >
                {isDeleting && <Loader2 className="h-4 w-4 animate-spin" />}
                {isDeleting ? "Deleting..." : "Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </nav>
  );
}
