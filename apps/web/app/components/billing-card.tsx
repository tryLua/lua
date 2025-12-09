import { useBilling } from "../hooks/use-billing";
import { useState } from "react";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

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
  const { billing, upgradeToPro, buyAddon, cancelSubscription, loading } = useBilling(userId);
  const [cancelling, setCancelling] = useState(false);

  if (loading) {
    return (
      <div className={cn("animate-pulse rounded-xl border p-6", tokens.colors.border.subtle, tokens.colors.background.surface)}>
        <div className={cn("mb-4 h-6 w-32 rounded", tokens.colors.background.input)} />
        <div className={cn("h-4 w-48 rounded", tokens.colors.background.input)} />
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
    <div className={cn("rounded-xl border p-6", tokens.colors.border.subtle, tokens.colors.background.surface)}>
      <h3 className={cn("mb-4 text-lg font-medium", tokens.colors.text.primary)}>Subscription</h3>

      {isPro ? (
        // Pro user view
        <div>
          <div className="mb-4 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-yellow-500 to-orange-500">
              <span className="text-2xl">⚡</span>
            </div>
            <div>
              <div className={cn("font-medium", tokens.colors.text.primary)}>Pro Plan</div>
              <div className={cn("text-sm", tokens.colors.text.tertiary)}>
                ${billing.plan_price}/month
              </div>
            </div>
          </div>

          <ul className={cn("mb-6 space-y-2 text-sm", tokens.colors.text.secondary)}>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              {formatCredits(billing.plan_credits)} credits/month
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              Premium AI model
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              Unlimited projects
            </li>
            <li className="flex items-center gap-2">
              <span className="text-green-400">✓</span>
              Priority support
            </li>
          </ul>

          <div className="flex gap-3">
            <button
              onClick={() => buyAddon("addon")}
              className={cn(
                "flex-1 rounded-lg px-4 py-2 text-sm font-medium transition",
                tokens.colors.background.input,
                tokens.colors.text.primary,
                "hover:bg-white/20"
              )}
            >
              Buy 10 credits ($10)
            </button>
            <button
              onClick={handleCancel}
              disabled={cancelling}
              className={cn(
                "rounded-lg px-4 py-2 text-sm transition disabled:opacity-50",
                tokens.colors.text.tertiary,
                "hover:text-red-400"
              )}
            >
              {cancelling ? "Cancelling..." : "Cancel"}
            </button>
          </div>
        </div>
      ) : (
        // Free user view
        <div>
          <div className="mb-4 flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white/10">
              <span className="text-2xl">🆓</span>
            </div>
            <div>
              <div className="font-medium text-white">Free Plan</div>
              <div className="text-sm text-white/50">{formatCredits(billing.plan_credits)} credits/week</div>
            </div>
          </div>

          <div className="mb-6 rounded-lg border border-yellow-500/30 bg-yellow-500/10 p-4">
            <div className="mb-2 font-medium text-yellow-400">
              Upgrade to Pro
            </div>
            <ul className="mb-4 space-y-1 text-sm text-white/70">
              <li>• 50 credits/month (vs 2/week)</li>
              <li>• Premium AI model for better results</li>
              <li>• Unlimited projects</li>
              <li>• Priority support</li>
              <li>• Buy extra credits when you need them</li>
            </ul>
            <button
              onClick={upgradeToPro}
              className="w-full rounded-lg bg-gradient-to-r from-yellow-500 to-orange-500 px-4 py-2 font-medium text-black transition hover:opacity-90"
            >
              Upgrade for $40/month
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
