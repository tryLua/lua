import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router";
import { authClient } from "../utils/auth-client";
import { PointsDisplay } from "../components/points-display";
import { BillingCard } from "../components/billing-card";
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
      <div className="flex min-h-screen items-center justify-center bg-black">
        <div className="h-8 w-8 animate-spin border-2 border-white/20 border-t-white" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-black">
      <Navbar />

      <main className="mx-auto w-full max-w-4xl flex-1 px-6 py-16">
        <div className="mb-12">
          <h1 className="mb-2 text-4xl font-light text-white">
            Billing & Credits
          </h1>
          <p className="font-light text-neutral-500">
            Manage your subscription and purchase credits.
          </p>
        </div>

        {/* Payment Status Messages */}
        {paymentStatus === "success" && (
          <div className="mb-8 border border-green-500/30 bg-green-500/10 p-4 font-light text-green-400">
            ✓ Subscription updated successfully
          </div>
        )}
        {topupStatus === "success" && (
          <div className="mb-8 border border-green-500/30 bg-green-500/10 p-4 font-light text-green-400">
            ✓ Credits added successfully
          </div>
        )}

        <div className="space-y-8">
          {/* Credits Balance */}
          <PointsDisplay userId={user.id} />

          {/* Subscription & Add-ons */}
          <BillingCard userId={user.id} />
        </div>
      </main>

      <Footer />
    </div>
  );
}
