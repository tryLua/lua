import PricingComponent from "../components/pricing";
import { tokens } from "~/styles/tokens";
import { cn } from "~/lib/utils";
import { Link, useNavigate } from "react-router";
import { authClient } from "~/utils/auth-client";
import Footer from "../components/footer";

export function meta() {
  return [
    { title: "Pricing - Lua" },
    {
      name: "description",
      content: "Simple, transparent pricing for everyone.",
    },
  ];
}

export default function PricingPage() {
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
    <div
      className={cn(
        "flex min-h-screen flex-col",
        tokens.colors.background.root,
      )}
    >
      {/* Navbar */}
      <nav
        className={cn(
          "sticky top-0 z-50 flex h-14 w-full items-center justify-between border-b",
          tokens.colors.background.surface,
          tokens.colors.border.subtle,
        )}
      >
        <div
          className={cn(
            "mt-px flex w-72 items-center gap-1 border-r px-4 py-2.5",
            tokens.colors.border.subtle,
          )}
        >
          <img src="/icon.svg" className="h-9 w-9" alt="" />
          <Link
            to="/"
            className={cn("text-lg uppercase", tokens.colors.text.primary)}
          >
            Lua.
          </Link>
        </div>
        <div
          className={cn(
            "flex h-full items-center divide-x lowercase",
            tokens.colors.border.subtle,
            tokens.colors.text.primary,
          )}
        >
          <Link
            className={cn(
              "flex h-full items-center justify-center px-6 transition-colors hover:bg-neutral-800",
              tokens.colors.text.primary,
            )}
            to="/"
          >
            <span>Home</span>
          </Link>
          {session?.user ? (
            <button
              onClick={handleLogout}
              className={cn(
                "flex h-full cursor-pointer items-center justify-center px-6 transition-colors hover:bg-neutral-800",
                tokens.colors.text.primary,
              )}
            >
              Log out
            </button>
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

      <main className="flex-1">
        <PricingComponent />
      </main>

      <Footer />
    </div>
  );
}
