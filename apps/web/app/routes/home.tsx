import type { Route } from "./+types/home";
import { usePromptStore } from "../stores/prompt-store";
import { useNavigate } from "react-router";
import { useRef, useState, useEffect } from "react";
import { Paperclip, ArrowUp, Zap, LogOut, User, Plus, Folder, Settings } from "lucide-react";
import Pricing from "../components/pricing";
import ExtensionBanner from "../components/extension-banner";
import Footer from "../components/footer";
import { authClient } from "~/utils/auth-client";

export function meta({ }: Route.MetaArgs) {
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

  const fetchProjects = async () => {
    if (!session?.user?.id) return;
    setIsLoadingProjects(true);
    try {
      const engineUrl = import.meta.env.VITE_LUA_ENGINE_URL || (import.meta.env.DEV ? "http://localhost:8000" : "");
      const response = await fetch(`${engineUrl}/api/projects?user_id=${session.user.id}`, {
        credentials: 'include', // Send session cookies for auth
      });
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
      const engineUrl = import.meta.env.VITE_LUA_ENGINE_URL || (import.meta.env.DEV ? "http://localhost:8000" : "");
      const response = await fetch(`${engineUrl}/api/projects`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: 'include', // Send session cookies for auth
        body: JSON.stringify({
          user_id: session.user.id,
          name,
          description
        })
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
      <section className="relative flex w-full flex-col items-center overflow-hidden bg-black">
        {/* Static navbar in hero section */}
        <nav className="absolute top-0 right-0 left-0 z-40">
          <div className="mx-auto flex max-w-7xl items-center justify-between px-8 py-6">
            <div className="font-serif text-2xl text-white">Lua</div>
            <div>
              {session ? (
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-2 text-white">
                    {session.user.image ? (
                      <img src={session.user.image} alt={session.user.name || "User"} className="h-8 w-8 rounded-full" />
                    ) : (
                      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gray-700">
                        <User className="h-4 w-4" />
                      </div>
                    )}
                    <span className="text-sm font-medium">{session.user.name}</span>
                  </div>
                  <button
                    className="cursor-pointer rounded-full bg-white/10 p-2 text-white transition-all hover:bg-white/20"
                    onClick={() => navigate("/settings")}
                    title="Settings"
                  >
                    <Settings className="h-4 w-4" />
                  </button>
                  <button
                    className="cursor-pointer rounded-full bg-white/10 px-4 py-1.5 text-sm font-semibold text-white transition-all hover:bg-white/20"
                    onClick={handleLogout}
                  >
                    Log out
                  </button>
                </div>
              ) : (
                <button
                  className="cursor-pointer rounded-full bg-white px-4 py-1.5 text-sm font-semibold text-black transition-all hover:bg-white/90"
                  onClick={() => navigate("/login")}
                >
                  Log in
                </button>
              )}
            </div>
          </div>
        </nav>

        {/* Background */}
        <div className="absolute inset-0 z-0">
          <img
            src="/hero.png"
            alt="Background"
            className="h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-linear-to-b from-transparent via-black/10 to-black" />
        </div>

        {/* Hero Section (Title + Input) - Takes 90vh */}
        <div className="relative z-10 flex min-h-[90vh] w-full flex-col items-center justify-center px-4">
          <div className="mb-4 flex flex-col items-center text-center md:mb-6">
            <h1 className="flex items-center text-3xl leading-none font-medium text-white sm:text-3xl md:mb-2.5 md:gap-0 md:text-5xl">
              <span className="pt-0.5 tracking-tight md:pt-0">
                Build something tasteful
              </span>
            </h1>
            <p className="mb-6 max-w-[25ch] text-center text-lg leading-tight text-white/70 md:max-w-full md:text-lg">
              Create landing page that converts and delights users.
            </p>
          </div>

          <div className="w-full max-w-3xl">
            <form
              id="chat-input"
              className="group flex w-full flex-col gap-2 rounded-3xl border border-neutral-700/90 bg-neutral-900/90 p-3 text-white transition-all duration-150 ease-in-out focus-within:border-white/10 hover:border-white/10"
              onSubmit={handleSubmit}
            >
              <textarea
                className="flex max-h-[max(35svh,5rem)] w-full flex-1 resize-none rounded-md border border-none border-neutral-800 bg-transparent px-2 py-2 text-[16px] leading-snug transition-colors duration-150 ease-in-out placeholder:text-neutral-400 placeholder-shown:text-ellipsis placeholder-shown:whitespace-nowrap hover:border-white/10 focus:bg-transparent focus-visible:border-none focus-visible:border-white/20 focus-visible:ring-0 focus-visible:ring-offset-0 focus-visible:outline-none disabled:cursor-not-allowed disabled:border-neutral-800 disabled:opacity-50 md:text-base"
                id="chatinput"
                autoFocus
                style={{ height: "80px" }}
                placeholder="Ask to create an app..."
                maxLength={50000}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    // Manually trigger submit if prompt exists
                    if (e.currentTarget.value.trim() || files.length > 0) {
                      handleSubmit(e);
                    }
                  }
                }}
              />
              <div className="flex items-center gap-1.5">
                <button
                  className="inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-full border border-neutral-700/40 bg-neutral-800/80 px-2 py-1 text-sm font-medium whitespace-nowrap text-white shadow-lg transition-all duration-150 ease-in-out hover:bg-neutral-600/40 hover:brightness-95 focus-visible:ring-2 focus-visible:ring-white/20 focus-visible:outline-none md:px-3 md:py-2"
                  type="button"
                  onClick={() => alert("Open Library")}
                >
                  <Zap className="h-4 w-4 shrink-0 text-white md:h-4 md:w-4" />
                  <span className="hidden md:flex">From Library</span>
                </button>
                <input
                  id="file-upload"
                  className="hidden"
                  multiple
                  type="file"
                  accept="image/*"
                  ref={fileInputRef}
                  onChange={handleFileChange}
                />
                <div className="ml-auto">
                  <button
                    id="chatinput-send-message-button"
                    type="submit"
                    className="flex h-8 w-8 cursor-pointer items-center justify-center rounded-full bg-white text-black transition-all duration-150 ease-in-out hover:brightness-95 focus-visible:ring-2 focus-visible:ring-white/25 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
                    disabled={!prompt.trim() && files.length === 0}
                  >
                    <ArrowUp className="h-4 w-4 shrink-0 text-black md:h-5 md:w-5" />
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>

        {/* Projects List - Appears below the fold */}
        {session && (
          <div className="relative z-10 w-full max-w-7xl px-4 pb-20">
            <h2 className="mb-6 text-xl font-medium text-white/80">Your Projects</h2>
            {isLoadingProjects ? (
              <div className="text-center text-white/50">Loading projects...</div>
            ) : projects.length > 0 ? (
              <>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {displayedProjects.map((project) => (
                    <div
                      key={project.id}
                      onClick={() => navigate(`/editor?projectId=${project.id}`)}
                      className="group cursor-pointer rounded-xl border border-white/10 bg-white/5 p-4 transition-all hover:border-white/20 hover:bg-white/10"
                    >
                      <div className="mb-2 flex items-center gap-2">
                        <Folder className="h-5 w-5 text-blue-400" />
                        <h3 className="truncate font-medium text-white">{project.name}</h3>
                      </div>
                      <p className="line-clamp-2 text-sm text-white/50">
                        {project.description || "No description"}
                      </p>
                      <div className="mt-4 text-xs text-white/30">
                        Updated {new Date(project.updatedAt).toLocaleDateString()}
                      </div>
                    </div>
                  ))}
                </div>
                {projects.length > 6 && (
                  <div className="mt-8 flex justify-center">
                    <button
                      onClick={() => setShowAllProjects(!showAllProjects)}
                      className="rounded-full border border-white/10 bg-white/5 px-6 py-2 text-sm font-medium text-white transition-all hover:bg-white/10"
                    >
                      {showAllProjects ? "Show Less" : "See More"}
                    </button>
                  </div>
                )}
              </>
            ) : (
              <div className="rounded-xl border border-dashed border-white/10 p-8 text-center text-white/50">
                No projects yet. Start creating above!
              </div>
            )}
          </div>
        )}
      </section>

      {/* Dynamic Island navbar - appears after hero scroll */}
      <nav
        className={`fixed top-4 left-1/2 z-50 -translate-x-1/2 transition-all duration-500 ease-out ${isScrolled
          ? "translate-y-0 opacity-100"
          : "pointer-events-none -translate-y-12 opacity-0"
          }`}
      >
        <div className="flex w-md items-center justify-between gap-4 rounded-full border border-white/5 bg-black/50 px-3 py-2.5 shadow-[0_0_30px_rgba(255,255,255,0.08),0_8px_32px_rgba(0,0,0,0.4)] backdrop-blur-xl">
          <div className="ml-4 font-serif text-2xl text-white">Lua</div>
          <div className="flex items-center gap-4 text-sm font-normal">
            <button
              className="cursor-pointer text-white/75 transition-colors hover:text-white"
              onClick={() => navigate("/")}
            >
              Create
            </button>
            <button
              className="cursor-pointer text-white/75 transition-colors hover:text-white"
              onClick={() => {
                const element = document.getElementById("pricing");
                if (element) {
                  element.scrollIntoView({ behavior: "smooth" });
                } else {
                  window.scrollTo({
                    top: document.body.scrollHeight,
                    behavior: "smooth",
                  });
                }
              }}
            >
              Pricing
            </button>
          </div>
          {session ? (
            <div className="flex items-center gap-2">
              <button
                className="cursor-pointer rounded-full bg-white/10 p-2 text-white transition-all hover:bg-white/20"
                onClick={() => navigate("/settings")}
                title="Settings"
              >
                <Settings className="h-4 w-4" />
              </button>
              <button
                className="cursor-pointer rounded-full bg-white px-4 py-1.5 text-sm font-semibold text-black transition-all hover:bg-white/90"
                onClick={handleLogout}
              >
                Log out
              </button>
            </div>
          ) : (
            <button
              className="cursor-pointer rounded-full bg-white px-4 py-1.5 text-sm font-semibold text-black transition-all hover:bg-white/90"
              onClick={() => navigate("/login")}
            >
              Log in
            </button>
          )}
        </div>
      </nav>

      {/* Only show Pricing, ExtensionBanner, Footer if NOT logged in */}
      {!session && (
        <>
          <div id="pricing">
            <Pricing />
          </div>
          <ExtensionBanner />
          <Footer />
        </>
      )}
    </>
  );
}
