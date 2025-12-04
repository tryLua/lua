import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router";
import { authClient } from "../utils/auth-client";
import { PointsDisplay } from "../components/points-display";
import { BillingCard } from "../components/billing-card";
import { TransactionHistory } from "../components/transaction-history";
import { User, Settings as SettingsIcon, ArrowLeft } from "lucide-react";

export function meta() {
  return [
    { title: "Settings - Lua" },
    { name: "description", content: "Manage your account and billing" },
  ];
}

export default function Settings() {
  const [user, setUser] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  // Check for payment success/failure
  const paymentStatus = searchParams.get("payment");
  const topupStatus = searchParams.get("topup");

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
      <div className="flex min-h-screen items-center justify-center bg-black">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-black">
      {/* Header - matches home page style */}
      <nav className="border-b border-white/10">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-8 py-6">
          <div className="flex items-center gap-6">
            <a href="/" className="font-serif text-2xl text-white">
              Lua
            </a>
            <div className="flex items-center gap-2 text-white/50">
              <SettingsIcon className="h-4 w-4" />
              <span className="text-sm">Settings</span>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {user && (
              <div className="flex items-center gap-2 text-white">
                {user.image ? (
                  <img
                    src={user.image}
                    alt={user.name || "User"}
                    className="h-8 w-8 rounded-full"
                  />
                ) : (
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gray-700">
                    <User className="h-4 w-4" />
                  </div>
                )}
                <span className="text-sm font-medium">{user.name}</span>
              </div>
            )}
            <button
              className="cursor-pointer rounded-full bg-white/10 px-4 py-1.5 text-sm font-semibold text-white transition-all hover:bg-white/20"
              onClick={handleLogout}
            >
              Log out
            </button>
          </div>
        </div>
      </nav>

      {/* Content */}
      <main className="mx-auto max-w-4xl px-6 py-8">
        {/* Back button */}
        <button
          onClick={() => navigate("/")}
          className="mb-6 flex items-center gap-2 text-sm text-white/50 transition-colors hover:text-white"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Home
        </button>

        <h1 className="mb-8 text-2xl font-bold text-white">
          Account & Billing
        </h1>

        {/* Success/Error Messages */}
        {paymentStatus === "success" && (
          <div className="mb-6 rounded-lg border border-green-500/30 bg-green-500/10 p-4 text-green-400">
            🎉 Welcome to Pro! Your subscription is now active.
          </div>
        )}
        {topupStatus === "success" && (
          <div className="mb-6 rounded-lg border border-green-500/30 bg-green-500/10 p-4 text-green-400">
            ✅ Top-up successful! Credits have been added to your account.
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          {/* Left column */}
          <div className="space-y-6">
            {/* Profile */}
            <div className="rounded-xl border border-white/10 bg-white/5 p-6">
              <h3 className="mb-4 text-lg font-medium text-white">Profile</h3>
              <div className="flex items-center gap-4">
                {user?.image ? (
                  <img
                    src={user.image}
                    alt={user.name || "User"}
                    className="h-16 w-16 rounded-full"
                  />
                ) : (
                  <div className="flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-purple-500 to-pink-500 text-2xl font-bold text-white">
                    {user?.name?.[0]?.toUpperCase() ||
                      user?.email?.[0]?.toUpperCase() ||
                      "?"}
                  </div>
                )}
                <div>
                  <div className="font-medium text-white">
                    {user?.name || "User"}
                  </div>
                  <div className="text-sm text-white/50">{user?.email}</div>
                </div>
              </div>
            </div>

            {/* Points Display */}
            <PointsDisplay userId={user.id} />

            {/* Billing Card */}
            <BillingCard userId={user.id} />
          </div>

          {/* Right column */}
          <div>
            <TransactionHistory userId={user.id} />
          </div>
        </div>

        {/* Danger Zone */}
        <div className="mt-8 rounded-xl border border-red-500/20 bg-red-500/5 p-6">
          <h3 className="mb-2 text-lg font-medium text-red-400">Danger Zone</h3>
          <p className="mb-4 text-sm text-white/50">
            These actions are irreversible. Please be careful.
          </p>
          <button
            onClick={handleLogout}
            className="rounded-lg border border-red-500/30 px-4 py-2 text-sm text-red-400 transition hover:bg-red-500/10"
          >
            Sign Out
          </button>
        </div>
      </main>
    </div>
  );
}
