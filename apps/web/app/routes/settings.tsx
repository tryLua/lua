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
      <div className={cn("flex min-h-screen items-center justify-center", tokens.colors.background.root)}>
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  return (
    <div className={cn("min-h-screen flex flex-col", tokens.colors.background.root)}>
      <Navbar />

      <main className="flex-1 w-full max-w-3xl mx-auto px-6 py-12">
        <div className="mb-10">
          <h1 className={cn("font-serif text-4xl font-light mb-2", tokens.colors.text.primary)}>
            Settings
          </h1>
          <p className={cn("font-light", tokens.colors.text.tertiary)}>
            Manage your profile and account preferences.
          </p>
        </div>

        <div className="space-y-6">
          {/* Profile Section */}
          <section className={cn(
            "rounded-xl border p-6",
            tokens.colors.border.subtle,
            tokens.colors.background.surface
          )}>
            <h2 className={cn("text-lg font-medium mb-6", tokens.colors.text.primary)}>Profile</h2>
            
            <div className="flex items-center gap-6">
              <div className="relative">
                {user.image ? (
                  <img
                    src={user.image}
                    alt={user.name || "User"}
                    className="h-20 w-20 rounded-full object-cover border-2 border-neutral-800"
                  />
                ) : (
                  <div className="flex h-20 w-20 items-center justify-center rounded-full bg-neutral-800 border-2 border-neutral-700">
                    <User className="h-8 w-8 text-neutral-400" />
                  </div>
                )}
              </div>
              
              <div className="space-y-1">
                <h3 className={cn("text-xl font-medium", tokens.colors.text.primary)}>
                  {user.name || "User"}
                </h3>
                <p className={cn("text-sm", tokens.colors.text.tertiary)}>
                  {user.email}
                </p>
              </div>
            </div>
          </section>

          {/* Danger Zone */}
          <section className={cn(
            "rounded-xl border border-red-900/30 bg-red-950/10 p-6"
          )}>
            <h2 className="text-lg font-medium text-red-400 mb-2">Danger Zone</h2>
            <p className="text-sm text-red-400/60 mb-6">
              Sign out of your account on this device.
            </p>
            
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-2 rounded-lg border border-red-900/50 bg-red-950/20 px-4 py-2 text-sm font-medium text-red-400 transition-colors hover:bg-red-950/40 hover:text-red-300"
            >
              <LogOut className="h-4 w-4" />
              Sign Out
            </button>
          </section>
        </div>
      </main>

      <Footer />
    </div>
  );
}
