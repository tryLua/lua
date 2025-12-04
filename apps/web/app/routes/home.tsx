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
} from "lucide-react";
import Pricing from "../components/pricing";
import Manifesto from "../components/manifesto";
import ExtensionBanner from "../components/extension-banner";
import Footer from "../components/footer";
import { authClient } from "~/utils/auth-client";
import HomeInput from "../components/home-input";
import UserProfile from "../components/user-profile";

export function meta({}: Route.MetaArgs) {
  return [
    { title: "Lua" },
    { name: "description", content: "Welcome to React Router!" },
  ];
}

interface Project {
  id: string;
  name: string;
  description?: string;
  updatedAt: string;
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
      // Use the LUA_ENGINE_URL from env or default to localhost:8000
      const engineUrl =
        import.meta.env.VITE_LUA_ENGINE_URL || "http://localhost:8000";
      const response = await fetch(
        `${engineUrl}/api/projects?user_id=${session.user.id}`,
      );
      if (response.ok) {
        const data = await response.json();
        setProjects(data);
      }
    } catch (error) {
      console.error("Failed to fetch projects:", error);
    } finally {
      setIsLoadingProjects(false);
    }
  };

  const createProject = async (name: string, description: string = "") => {
    if (!session?.user?.id) return null;
    try {
      const engineUrl =
        import.meta.env.VITE_LUA_ENGINE_URL || "http://localhost:8000";
      const response = await fetch(`${engineUrl}/api/projects`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: session.user.id,
          name,
          description,
        }),
      });
      if (response.ok) {
        return await response.json();
      }
    } catch (error) {
      console.error("Failed to create project:", error);
    }
    return null;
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
      <nav className="sticky top-0 flex h-14 w-full items-center justify-between border-b border-neutral-800 bg-white dark:border-neutral-800 dark:bg-black">
        <div className="mt-px flex w-72 items-center gap-1 border-r border-neutral-800 px-4 py-2.5 dark:border-neutral-800">
          <img src="/icon.svg" className="h-9 w-9" alt="" />
          <span className="text-lg text-black uppercase dark:text-white">
            Lua.
          </span>
        </div>
        <div className="flex h-full items-center divide-x divide-neutral-800 text-black lowercase dark:divide-neutral-800 dark:text-white">
          <Link
            className="flex h-full items-center justify-center px-6 hover:bg-neutral-100 dark:hover:bg-neutral-800"
            to="#create"
          >
            <span>Create</span>
          </Link>
          <Link
            className="flex h-full items-center justify-center px-6 hover:bg-neutral-100 dark:hover:bg-neutral-800"
            to="/pricing"
          >
            <span>Pricing</span>
          </Link>
          {session?.user ? (
            <div className="flex h-full items-center justify-center">
              <UserProfile user={session.user} onLogout={handleLogout} />
            </div>
          ) : (
            <button
              onClick={() => navigate("/login")}
              className="h-full cursor-pointer bg-blue-600 px-6 font-medium lowercase hover:bg-blue-700"
            >
              Log in
            </button>
          )}
        </div>
      </nav>

      <HomeInput />
      <Manifesto />
      <ExtensionBanner />
      <Pricing />
      <Footer />
    </>
  );
}
