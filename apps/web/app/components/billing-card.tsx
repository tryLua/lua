import { useBilling } from "../hooks/use-billing";
import { useState } from "react";
import { Loader2, Zap, Crown, Sparkles } from "lucide-react";
import { cn } from "~/lib/utils";

interface BillingCardProps {
  userId: string;
}

/**
 * Format credits with 2 decimal places
 */
function formatCredits(credits: number): string {
  return credits.toFixed(2);
}

/**
 * Shows current plan with upgrade/manage options
 */
export function BillingCard({ userId }: BillingCardProps) {
  const { billing, upgradeToPro, buyAddon, cancelSubscription, loading } =
    useBilling(userId);
  const [cancelling, setCancelling] = useState(false);

  if (loading) {
    return (
      <div className="border border-blue-500/20 bg-neutral-900/50 p-8">
        <div className="flex items-center justify-center gap-3">
          <Loader2 className="h-6 w-6 animate-spin text-blue-400" />
          <span className="text-blue-400/70">
            Loading subscription details...
          </span>
        </div>
      </div>
    );
  }

  if (!billing) return null;

  const isPro = billing.plan === "PRO";

  const handleCancel = async () => {
    if (
      !confirm(
        "Are you sure you want to cancel your Pro subscription? You'll keep access until the end of your billing period.",
      )
    ) {
      return;
    }
    setCancelling(true);
    await cancelSubscription();
    setCancelling(false);
  };

  return (
    <div className="space-y-6">
      {/* Current Subscription */}
      <div className="border border-neutral-800 bg-neutral-900/50 p-8">
        <h3 className="mb-6 text-lg font-light tracking-wide text-white uppercase">
          Current Plan
        </h3>

        {isPro ? (
          <div>
            <div className="mb-6 flex items-center justify-between">
              <div className="flex items-center gap-4">
                <div className="relative flex h-14 w-14 items-center justify-center overflow-hidden rounded-lg border border-blue-500/30 bg-gradient-to-br from-blue-600 to-cyan-500">
                  <Crown className="h-7 w-7 text-white" />
                  <div className="absolute inset-0 bg-gradient-to-t from-transparent to-white/20" />
                </div>
                <div>
                  <div className="flex items-center gap-2 text-xl font-medium text-white">
                    Pro Plan
                    <span className="flex h-5 items-center gap-1 rounded-full bg-blue-500/20 px-2 text-[10px] font-semibold text-blue-400">
                      <Sparkles className="h-3 w-3" /> ACTIVE
                    </span>
                  </div>
                  <div className="text-sm font-light text-neutral-500">
                    ${billing.plan_price} per month
                  </div>
                </div>
              </div>
              <button
                onClick={handleCancel}
                disabled={cancelling}
                className="flex items-center gap-2 border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-400 transition hover:border-red-500/30 hover:text-red-400 disabled:opacity-50"
              >
                {cancelling && <Loader2 className="h-3 w-3 animate-spin" />}
                {cancelling ? "Cancelling..." : "Cancel Plan"}
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 border-t border-blue-500/10 pt-6 text-sm font-light">
              <div className="flex items-center gap-2 text-blue-400">
                <Zap className="h-4 w-4" />{" "}
                {formatCredits(billing.plan_credits)} credits/month
              </div>
              <div className="text-neutral-400">✓ Premium AI model</div>
              <div className="text-neutral-400">✓ Unlimited projects</div>
              <div className="text-neutral-400">✓ Priority support</div>
            </div>
          </div>
        ) : (
          <div>
            <div className="mb-6 flex items-center gap-4">
              <div className="flex h-14 w-14 items-center justify-center rounded-lg border border-neutral-700 bg-neutral-800">
                <Zap className="h-7 w-7 text-neutral-500" />
              </div>
              <div>
                <div className="text-xl font-medium text-white">Free Plan</div>
                <div className="text-sm font-light text-neutral-500">
                  {formatCredits(billing.plan_credits)} credits per week
                </div>
              </div>
            </div>

            <div className="border-t border-neutral-800 pt-6">
              <p className="mb-4 text-sm font-light text-neutral-400">
                Upgrade to Pro for {formatCredits(50)} credits per month,
                premium AI model, and unlimited projects.
              </p>
              <button
                onClick={upgradeToPro}
                className="group relative w-full overflow-hidden bg-gradient-to-r from-blue-600 to-cyan-500 px-6 py-3.5 font-medium tracking-wide text-white uppercase transition hover:shadow-lg hover:shadow-blue-500/25"
              >
                <span className="relative z-10 flex items-center justify-center gap-2">
                  <Crown className="h-4 w-4" />
                  Upgrade to Pro — $40/month
                </span>
                <div className="absolute inset-0 bg-gradient-to-r from-blue-500 to-cyan-400 opacity-0 transition-opacity group-hover:opacity-100" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Buy Additional Credits - Only for Pro users */}
      {isPro && (
        <div className="relative overflow-hidden border border-blue-500/20 bg-gradient-to-br from-neutral-900/80 to-neutral-900/50 p-8">
          {/* Background accent */}
          <div className="absolute -top-10 -right-10 h-32 w-32 rounded-full bg-blue-500/10 blur-3xl" />

          <div className="relative">
            <div className="mb-6 flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-blue-400" />
              <h3 className="text-lg font-light tracking-wide text-white uppercase">
                Buy Additional Credits
              </h3>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-blue-500/10 bg-black/30 p-4">
              <div>
                <div className="mb-1 flex items-center gap-2 text-base font-medium text-white">
                  <Zap className="h-4 w-4 text-blue-400" />2 Credits
                </div>
                <div className="text-sm font-light text-neutral-500">
                  One-time purchase
                </div>
              </div>
              <div className="flex items-center gap-4">
                <div className="text-2xl font-semibold text-blue-400">$10</div>
                <button
                  onClick={() => buyAddon("addon")}
                  className="flex items-center gap-2 border border-blue-500/30 bg-blue-500/10 px-6 py-2.5 text-sm font-medium text-blue-400 uppercase transition hover:border-blue-500/50 hover:bg-blue-500/20"
                >
                  <Zap className="h-4 w-4" />
                  Purchase
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
