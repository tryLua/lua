import { Link, useNavigate } from "react-router";
import { authClient } from "~/utils/auth-client";
import { tokens } from "~/styles/tokens";
import { cn } from "~/lib/utils";
import UserProfile from "./user-profile";

export default function Navbar() {
  const { data: session } = authClient.useSession();
  const navigate = useNavigate();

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
    <nav className="sticky top-0 z-50 flex h-14 w-full items-center justify-between border-b border-neutral-800 bg-black/50 backdrop-blur-md">
      {/* Logo Section */}
      <div className="mt-px flex w-72 items-center gap-1 border-r border-neutral-800 px-4 py-2.5">
        <img src="/icon.svg" className="h-9 w-9" alt="" />
        <Link to="/" className="text-lg tracking-wide text-white uppercase">
          Lua.
        </Link>
      </div>

      {/* Links Section */}
      <div className="flex h-full items-center divide-x divide-neutral-800 text-white lowercase">
        {session?.user ? (
          <>
            <Link
              className={cn(
                "flex h-full items-center justify-center px-6 transition-colors",
                "hover:bg-neutral-900",
              )}
              to="/#create"
            >
              <span>Create</span>
            </Link>
            <Link
              className={cn(
                "flex h-full items-center justify-center px-6 transition-colors",
                "hover:bg-neutral-900",
              )}
              to="/#your-projects"
            >
              <span>Your Projects</span>
            </Link>
          </>
        ) : (
          <>
            <Link
              className={cn(
                "flex h-full items-center justify-center px-6 transition-colors",
                "hover:bg-neutral-900",
              )}
              to="/#create"
            >
              <span>Create</span>
            </Link>
            <Link
              className={cn(
                "flex h-full items-center justify-center px-6 transition-colors",
                "hover:bg-neutral-900",
              )}
              to="/#pricing"
            >
              <span>Pricing</span>
            </Link>
          </>
        )}

        {session?.user ? (
          <div className="flex h-full items-center justify-center">
            <UserProfile user={session.user} onLogout={handleLogout} />
          </div>
        ) : (
          <Link
            to="/login"
            className="flex h-full items-center justify-center bg-blue-600 px-6 font-medium text-white lowercase hover:bg-blue-700"
          >
            Log in
          </Link>
        )}
      </div>
    </nav>
  );
}
