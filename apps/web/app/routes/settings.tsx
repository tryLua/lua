import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { authClient } from "../utils/auth-client";
import { User, LogOut } from "lucide-react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import Navbar from "../components/navbar";
import Footer from "../components/footer";

export function meta() {
  return [
    { title: "Settings - Lua" },
    { name: "description", content: "Manage your account settings" },
  ];
}

export default function Settings() {
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  // Auth Session
  const { data: session, isPending } = authClient.useSession();

  useEffect(() => {
    // Wait for session to load before making decisions
    if (isPending) return;

    if (!session?.user) {
      navigate("/login");
      return;
    }

    setUser(session.user);
    setLoading(false);
  }, [session, isPending, navigate]);

  const handleLogout = async () => {
    await authClient.signOut({
      fetchOptions: {
        onSuccess: () => {
          navigate("/login");
        },
      },
    });
  };

  if (loading) {
    return (
      <div
        className={cn(
          "flex min-h-screen items-center justify-center",
          tokens.colors.background.root,
        )}
      >
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-black">
      <Navbar />

      <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-16">
        <div className="mb-12">
          <h1 className="mb-2 text-4xl font-light text-white">
            Account Settings
          </h1>
          <p className="font-light text-neutral-500">
            Manage your profile and preferences.
          </p>
        </div>

        <div className="space-y-8">
          {/* Profile Section */}
          <div className="border border-neutral-800 bg-neutral-900/50 p-8">
            <h2 className="mb-6 text-lg font-light tracking-wide text-white uppercase">
              Profile
            </h2>

            <div className="flex items-center gap-6">
              <div className="relative">
                {user.image ? (
                  <img
                    src={user.image}
                    alt={user.name || "User"}
                    className="h-20 w-20 border-2 border-neutral-800 bg-neutral-900 object-cover"
                  />
                ) : (
                  <div className="flex h-20 w-20 items-center justify-center border-2 border-neutral-800 bg-neutral-900">
                    <User className="h-8 w-8 text-neutral-500" />
                  </div>
                )}
              </div>

              <div className="space-y-1">
                <h3 className="text-xl font-medium text-white">
                  {user.name || "User"}
                </h3>
                <p className="text-sm font-light text-neutral-500">
                  {user.email}
                </p>
              </div>
            </div>
          </div>

          {/* Account Actions */}
          <div className="border border-neutral-800 bg-neutral-900/50 p-8">
            <h2 className="mb-6 text-lg font-light tracking-wide text-white uppercase">
              Account
            </h2>

            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-neutral-800 py-3">
                <div>
                  <div className="text-sm font-light text-white">
                    Sign out of this device
                  </div>
                  <div className="mt-1 text-xs font-light text-neutral-500">
                    You can sign back in anytime
                  </div>
                </div>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-2 border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-400 transition hover:border-red-500/30 hover:text-red-400"
                >
                  <LogOut className="h-4 w-4" />
                  Sign Out
                </button>
              </div>
            </div>
          </div>
        </div>
      </main>

      <Footer />
    </div>
  );
}
