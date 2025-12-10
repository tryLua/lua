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
    <nav className={cn(
      "sticky top-0 flex h-14 w-full items-center justify-between border-b z-50",
      tokens.colors.background.root,
      tokens.colors.border.subtle
    )}>
      {/* Logo Section */}
      <div className={cn(
        "mt-px flex w-72 items-center gap-1 border-r px-4 py-2.5",
        tokens.colors.border.subtle
      )}>
        <img src="/icon.svg" className="h-9 w-9" alt="" />
        <Link to="/" className={cn("text-lg uppercase tracking-wide", tokens.colors.text.primary)}>
          Lua.
        </Link>
      </div>

      {/* Links Section */}
      <div className={cn(
        "flex h-full items-center divide-x lowercase",
        tokens.colors.border.subtle,
        tokens.colors.text.primary
      )}>
        <Link
          className={cn(
            "flex h-full items-center justify-center px-6 transition-colors",
            "hover:bg-neutral-900"
          )}
          to="/#create"
        >
          <span>Create</span>
        </Link>
        <Link
          className={cn(
            "flex h-full items-center justify-center px-6 transition-colors",
            "hover:bg-neutral-900"
          )}
          to="/pricing"
        >
          <span>Pricing</span>
        </Link>
        
        {session?.user ? (
          <div className="flex h-full items-center justify-center">
            <UserProfile user={session.user} onLogout={handleLogout} />
          </div>
        ) : (
          <Link
            to="/login"
            className="flex h-full items-center justify-center bg-blue-600 px-6 font-medium lowercase hover:bg-blue-700 text-white"
          >
            Log in
          </Link>
        )}
      </div>
    </nav>
  );
}
