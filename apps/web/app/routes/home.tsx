import type { Route } from "./+types/home";
import { usePromptStore } from "../stores/prompt-store";
import { Link, useNavigate } from "react-router";
import { useRef, useState, useEffect } from "react";
import {
  Paperclip,
  ArrowUp,
  Zap,
  LogOut,
  User,
  Plus,
  Folder,
  Send,
  Clock,
  ChevronRight,
  Loader2,
} from "lucide-react";
import Pricing from "../components/pricing";
import Manifesto from "../components/manifesto";
import ExtensionBanner from "../components/extension-banner";
import Navbar from "../components/navbar";
import Footer from "../components/footer";
import { authClient } from "~/utils/auth-client";
import HomeInput from "../components/home-input";
import UserProfile from "../components/user-profile";
import { projectsApi } from "~/api/endpoints/projects";
import type { Project } from "~/api/types";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Lua" },
    { name: "description", content: "Welcome to React Router!" },
  ];
}

// Helper to format relative time
function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString);
  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSecs = Math.floor(diffMs / 1000);
  const diffMins = Math.floor(diffSecs / 60);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);

  if (diffSecs < 60) return "Just now";
  if (diffMins < 60) return `${diffMins}m ago`;
  if (diffHours < 24) return `${diffHours}h ago`;
  if (diffDays < 7) return `${diffDays}d ago`;

  return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export default function Home() {
  const { prompt, setPrompt, setImage } = usePromptStore();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [isScrolled, setIsScrolled] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [isLoadingProjects, setIsLoadingProjects] = useState(false);

  const [showAllProjects, setShowAllProjects] = useState(false);

  // Auth Session
  const { data: session, isPending } = authClient.useSession();

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 50);
    };
    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    if (session?.user?.id) {
      fetchProjects();
    }
  }, [session?.user?.id]);

  // Theme is handled by the centralized `ThemeToggle` component

  const fetchProjects = async () => {
    if (!session?.user?.id) return;
    setIsLoadingProjects(true);
    try {
      const data = await projectsApi.list(session.user.id);
      setProjects(data);
    } catch (error) {
      // Non-fatal: keep page usable even if project list fails.
    } finally {
      setIsLoadingProjects(false);
    }
  };

  const createProject = async (name: string, description: string = "") => {
    if (!session?.user?.id) return null;
    try {
      const newProject = await projectsApi.create({
        user_id: session.user.id,
        name,
        description,
      });
      return newProject;
    } catch (error) {
      // Non-fatal: return null and fall back to default navigation.
      return null;
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!session) {
      navigate("/login");
      return;
    }

    if (files.length > 0) {
      setImage(files[0]);
    }

    // Create a new project if we have a prompt
    if (prompt.trim() || files.length > 0) {
      // Generate a project name from the prompt or default
      const projectName = prompt.trim().slice(0, 30) || "New Project";
      const newProject = await createProject(projectName, prompt.trim());

      if (newProject) {
        navigate(`/editor?projectId=${newProject.id}`);
      } else {
        // Fallback if creation fails (shouldn't happen often)
        navigate("/editor");
      }
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFiles = Array.from(e.target.files || []);
    setFiles(selectedFiles);
  };

  const handleAttachClick = () => {
    if (!session) {
      navigate("/login");
      return;
    }
    fileInputRef.current?.click();
  };

  const handleLogout = async () => {
    await authClient.signOut({
      fetchOptions: {
        onSuccess: () => {
          navigate("/login");
        },
      },
    });
  };

  if (isPending) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-black">
        <Loader2 className="h-8 w-8 animate-spin text-neutral-500" />
      </div>
    );
  }

  const displayedProjects = showAllProjects ? projects : projects.slice(0, 6);

  return (
    <div className="flex min-h-screen flex-col bg-black">
      <Navbar />

      <HomeInput />

      {/* Show projects grid for authenticated users */}
      {session?.user && (
        <div className="mx-auto max-w-5xl px-6 py-16" id="your-projects">
          <div className="mb-8 flex items-center justify-between px-2">
            <h2 className="text-2xl font-light text-white">Your Projects</h2>
            {projects.length > 6 && (
              <button
                onClick={() => setShowAllProjects(!showAllProjects)}
                className="inline-flex h-8 items-center gap-2 border border-neutral-800 bg-neutral-900 px-3 text-sm font-medium text-neutral-400 transition-colors hover:border-neutral-700 hover:bg-neutral-800 hover:text-white"
              >
                {showAllProjects
                  ? "Show less"
                  : `View all (${projects.length})`}
                <ChevronRight
                  className={`h-3.5 w-3.5 transition-transform ${showAllProjects ? "rotate-90" : ""}`}
                />
              </button>
            )}
          </div>

          {isLoadingProjects ? (
            <div className="flex items-center justify-center py-20">
              <Loader2 className="h-6 w-6 animate-spin text-neutral-500" />
            </div>
          ) : projects.length === 0 ? (
            <div className="border border-neutral-800 bg-neutral-900/50 p-12 text-center">
              <Folder className="mx-auto mb-4 h-12 w-12 text-neutral-700" />
              <p className="font-light text-neutral-500">
                No projects yet. Start by creating one above!
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {displayedProjects.map((project) => (
                <Link
                  key={project.id}
                  to={`/editor?projectId=${project.id}`}
                  className="group border border-neutral-800 bg-neutral-900/50 p-4 transition-all hover:border-neutral-700 hover:bg-neutral-800/50"
                >
                  <div className="mb-3 flex items-start justify-between">
                    <div className="border border-neutral-800 bg-neutral-900 p-2 transition-colors group-hover:border-neutral-700 group-hover:bg-neutral-800">
                      <Folder className="h-4 w-4 text-blue-400" />
                    </div>
                    <span className="flex items-center gap-1 text-[10px] font-light text-neutral-500">
                      <Clock className="h-3 w-3" />
                      {formatRelativeTime(project.updatedAt)}
                    </span>
                  </div>
                  <h3 className="mb-1.5 truncate text-base font-medium text-white">
                    {project.name}
                  </h3>
                  {project.description && (
                    <p className="line-clamp-2 text-xs leading-relaxed font-light text-neutral-500">
                      {project.description}
                    </p>
                  )}
                </Link>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Show marketing content for non-authenticated users */}
      {!session?.user && (
        <>
          <Manifesto />
          <ExtensionBanner />
          <Pricing />
        </>
      )}

      <Footer />
    </div>
  );
}
