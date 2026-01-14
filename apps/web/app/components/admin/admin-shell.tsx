import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { authClient } from "~/utils/auth-client";
import UserProfile from "~/components/user-profile";
import { AdminSidebar } from "./admin-sidebar";
import { Menu, Loader2 } from "lucide-react";
import { cn } from "~/lib/utils";
import { adminPath } from "~/lib/admin-path";

interface AdminShellProps {
  children: ReactNode;
  isLoading?: boolean;
}

export function AdminShell({ children, isLoading }: AdminShellProps) {
  const { data: session } = authClient.useSession();
  const navigate = useNavigate();
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);

  const handleLogout = async () => {
    await authClient.signOut({
      fetchOptions: {
        onSuccess: () => {
          navigate("/login");
        },
      },
    });
  };

  return (
    <div className="flex min-h-screen flex-col bg-black text-white">
      {/* Top Header */}
      <header className="sticky top-0 z-50 flex h-14 w-full items-center justify-between border-b border-neutral-800 bg-black/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-black/60">
        <div className="flex items-center gap-4">
          <button
            className="-ml-2 p-2 text-neutral-400 hover:text-white lg:hidden"
            onClick={() => setIsSidebarOpen(!isSidebarOpen)}
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="flex items-center gap-2">
            <Link to="/" className="flex items-center gap-2">
              <img src="/icon.svg" className="h-8 w-8" alt="" />
              <span className="hidden text-lg font-light tracking-wide text-white uppercase sm:block">
                Lua.
              </span>
            </Link>
            <div className="mx-2 hidden h-4 w-px bg-neutral-800 sm:block" />
            <Link
              to={adminPath("scrapes")}
              className="text-sm font-medium text-neutral-400 transition-colors hover:text-white"
            >
              Admin
            </Link>
          </div>
        </div>

        <div className="flex items-center gap-4">
          {isLoading && (
            <div className="flex animate-pulse items-center gap-2 rounded-full bg-blue-500/10 px-2 py-1 text-xs text-blue-400">
              <Loader2 className="h-3 w-3 animate-spin" />
              <span className="hidden font-medium sm:inline">
                Processing...
              </span>
            </div>
          )}

          <div className="h-4 w-px bg-neutral-800" />

          {session?.user && (
            <div className="h-9">
              <UserProfile user={session.user} onLogout={handleLogout} />
            </div>
          )}
        </div>
      </header>

      <div className="relative flex flex-1">
        {/* Sidebar (Desktop) - Adjusted top to account for header */}
        <div className="relative hidden w-64 shrink-0 lg:block">
          <div className="fixed top-14 bottom-0 w-64">
            <AdminSidebar />
          </div>
        </div>

        {/* Sidebar (Mobile Overlay) */}
        {isSidebarOpen && (
          <div className="fixed inset-0 z-40 lg:hidden">
            <div
              className="absolute inset-0 bg-black/80 backdrop-blur-sm"
              onClick={() => setIsSidebarOpen(false)}
            />
            <div className="absolute top-14 bottom-0 left-0 w-64 border-r border-neutral-800 bg-black pt-0">
              <AdminSidebar />
            </div>
          </div>
        )}

        {/* Main Content */}
        <main className="min-w-0 flex-1 bg-black">
          {/* Top Loading Bar */}
          {isLoading && (
            <div className="sticky top-14 z-20 h-0.5 w-full overflow-hidden bg-blue-900/20">
              <div
                className="h-full w-1/2 animate-[shimmer_1s_infinite] bg-blue-500 opacity-50"
                style={{
                  animationName: "indeterminate-progress",
                  animationDuration: "1.5s",
                  animationIterationCount: "infinite",
                  animationTimingFunction: "linear",
                }}
              />
            </div>
          )}

          <div className="mx-auto min-h-[calc(100vh-3.5rem)] max-w-[1600px] p-6 lg:p-10">
            {children}
          </div>
        </main>
      </div>

      {/* Inline styles for custom progress animation since we can't edit tailwind config right now */}
      <style>{`
        @keyframes indeterminate-progress {
          0% { margin-left: -50%; width: 50%; }
          100% { margin-left: 100%; width: 50%; }
        }
      `}</style>
    </div>
  );
}
