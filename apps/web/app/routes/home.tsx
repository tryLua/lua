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
  const { data: session } = authClient.useSession();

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
      console.error("Failed to fetch projects:", error);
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
      console.error("Failed to create project:", error);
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

  const displayedProjects = showAllProjects ? projects : projects.slice(0, 6);

  return (
    <>
      <Navbar />

      <HomeInput />

      {/* Show projects grid for authenticated users */}
      {session?.user && (
        <div className="mx-auto max-w-5xl px-6 py-12" id="your-projects">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-lg font-medium text-neutral-200">Your Projects</h2>
            {projects.length > 6 && (
              <button
                onClick={() => setShowAllProjects(!showAllProjects)}
                className="text-sm text-blue-400 hover:text-blue-300 flex items-center gap-1"
              >
                {showAllProjects ? "Show less" : `View all (${projects.length})`}
                <ChevronRight className={`h-4 w-4 transition-transform ${showAllProjects ? "rotate-90" : ""}`} />
              </button>
            )}
          </div>

          {isLoadingProjects ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="h-6 w-6 animate-spin text-neutral-500" />
            </div>
          ) : projects.length === 0 ? (
            <div className="text-center py-12 text-neutral-500">
              <Folder className="h-12 w-12 mx-auto mb-3 opacity-50" />
              <p>No projects yet. Start by creating one above!</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {displayedProjects.map((project) => (
                <Link
                  key={project.id}
                  to={`/editor?projectId=${project.id}`}
                  className="group p-4 rounded-xl border border-neutral-800 bg-neutral-900/50 hover:bg-neutral-800/50 hover:border-neutral-700 transition-all"
                >
                  <div className="flex items-start justify-between mb-2">
                    <div className="p-2 rounded-lg bg-neutral-800 group-hover:bg-neutral-700 transition-colors">
                      <Folder className="h-4 w-4 text-blue-400" />
                    </div>
                    <span className="text-[10px] text-neutral-500 flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {formatRelativeTime(project.updatedAt)}
                    </span>
                  </div>
                  <h3 className="font-medium text-neutral-200 truncate mb-1">
                    {project.name}
                  </h3>
                  {project.description && (
                    <p className="text-xs text-neutral-500 line-clamp-2">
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
    </>
  );
}
