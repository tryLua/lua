import { useBilling } from "../hooks/use-billing";
import { useState } from "react";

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
      <div className="animate-pulse border border-neutral-800 bg-neutral-900/50 p-6">
        <div className="mb-4 h-6 w-32 bg-neutral-800" />
        <div className="h-4 w-48 bg-neutral-800" />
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
                <div className="flex h-14 w-14 items-center justify-center border border-yellow-500/30 bg-gradient-to-br from-yellow-500 to-orange-500">
                  <span className="text-2xl">⚡</span>
                </div>
                <div>
                  <div className="text-xl font-medium text-white">Pro Plan</div>
                  <div className="text-sm font-light text-neutral-500">
                    ${billing.plan_price} per month
                  </div>
                </div>
              </div>
              <button
                onClick={handleCancel}
                disabled={cancelling}
                className="border border-neutral-800 bg-neutral-900 px-4 py-2 text-sm font-light text-neutral-400 transition hover:border-red-500/30 hover:text-red-400 disabled:opacity-50"
              >
                {cancelling ? "Cancelling..." : "Cancel Plan"}
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 border-t border-neutral-800 pt-6 text-sm font-light text-neutral-400">
              <div>✓ {formatCredits(billing.plan_credits)} credits/month</div>
              <div>✓ Premium AI model</div>
              <div>✓ Unlimited projects</div>
              <div>✓ Priority support</div>
            </div>
          </div>
        ) : (
          <div>
            <div className="mb-6 flex items-center gap-4">
              <div className="flex h-14 w-14 items-center justify-center border border-neutral-800 bg-neutral-900">
                <span className="text-2xl">🆓</span>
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
                className="w-full bg-gradient-to-r from-yellow-500 to-orange-500 px-6 py-3 font-medium tracking-wide text-black uppercase transition hover:opacity-90"
              >
                Upgrade to Pro — $40/month
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Buy Additional Credits - Only for Pro users */}
      {isPro && (
        <div className="border border-neutral-800 bg-neutral-900/50 p-8">
          <h3 className="mb-6 text-lg font-light tracking-wide text-white uppercase">
            Buy Additional Credits
          </h3>

          <div className="flex items-center justify-between">
            <div>
              <div className="mb-1 text-base font-light text-white">
                10 Credits
              </div>
              <div className="text-sm font-light text-neutral-500">
                One-time purchase
              </div>
            </div>
            <div className="flex items-center gap-4">
              <div className="text-2xl font-light text-white">$10</div>
              <button
                onClick={() => buyAddon("addon")}
                className="border border-neutral-800 bg-neutral-900 px-6 py-2 text-sm font-medium text-white uppercase transition hover:border-neutral-700 hover:bg-neutral-800"
              >
                Purchase
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
