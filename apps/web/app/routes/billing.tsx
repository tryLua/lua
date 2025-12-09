import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router";
import { authClient } from "../utils/auth-client";
import { PointsDisplay } from "../components/points-display";
import { BillingCard } from "../components/billing-card";
import { TransactionHistory } from "../components/transaction-history";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";
import Navbar from "../components/navbar";
import Footer from "../components/footer";

export function meta() {
  return [
    { title: "Billing - Lua" },
    { name: "description", content: "Manage your billing and credits" },
  ];
}

export default function Billing() {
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

      <main className="flex-1 w-full max-w-5xl mx-auto px-6 py-12">
        <div className="mb-10">
          <h1 className={cn("font-serif text-4xl font-light mb-2", tokens.colors.text.primary)}>
            Billing & Credits
          </h1>
          <p className={cn("font-light", tokens.colors.text.tertiary)}>
            Manage your subscription and credit balance.
          </p>
        </div>

        {/* Payment Status Messages */}
        {paymentStatus === "success" && (
          <div className="mb-8 rounded-lg border border-green-500/20 bg-green-500/10 p-4 text-green-400">
            Subscription updated successfully!
          </div>
        )}
        {topupStatus === "success" && (
          <div className="mb-8 rounded-lg border border-green-500/20 bg-green-500/10 p-4 text-green-400">
            Credits added successfully!
          </div>
        )}

        <div className="grid gap-8 lg:grid-cols-3">
          {/* Left Column: Credits & Subscription */}
          <div className="space-y-8 lg:col-span-2">
            <PointsDisplay userId={user.id} />
            <BillingCard userId={user.id} />
          </div>

          {/* Right Column: History */}
          <div className="lg:col-span-1">
            <TransactionHistory userId={user.id} />
          </div>
        </div>
      </main>

      <Footer />
    </div>
  );
}
