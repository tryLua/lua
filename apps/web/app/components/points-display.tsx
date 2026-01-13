import { useBilling } from "../hooks/use-billing";
import { Zap, TrendingDown, TrendingUp, Loader2 } from "lucide-react";
import { cn } from "~/lib/utils";

interface PointsDisplayProps {
  userId: string;
  compact?: boolean;
}

/**
 * Format credits with 2 decimal places
 */
function formatCredits(credits: number): string {
  return credits.toFixed(2);
}

/**
 * Displays user's current credits balance
 * Use compact mode for navbar, full mode for settings page
 */
export function PointsDisplay({ userId, compact = false }: PointsDisplayProps) {
  const { billing, loading } = useBilling(userId);

  if (loading) {
    return (
      <div className="flex items-center gap-2">
        <Loader2 className="h-4 w-4 animate-spin text-blue-400" />
        <span className="text-sm text-blue-400/70">Loading...</span>
      </div>
    );
  }

  if (!billing) return null;

  if (compact) {
    const isLow = billing.credits < billing.plan_credits * 0.2;
    return (
      <div
        className={cn(
          "flex items-center gap-1.5 border px-3 py-1 text-sm transition-colors",
          isLow
            ? "border-red-500/30 bg-red-500/10"
            : "border-blue-500/30 bg-blue-500/10",
        )}
      >
        <Zap
          className={cn(
            "h-3.5 w-3.5",
            isLow ? "text-red-400" : "text-blue-400",
          )}
        />
        <span
          className={cn("font-medium", isLow ? "text-red-400" : "text-white")}
        >
          {formatCredits(billing.credits)}
        </span>
        <span className="text-neutral-500">credits</span>
      </div>
    );
  }

  // Full display
  const credits = billing.credits;
  const planCredits = billing.plan_credits;
  const percentUsed =
    planCredits > 0 ? Math.round((credits / planCredits) * 100) : 0;

  // Period text based on plan
  const periodText = billing.plan === "PRO" ? "month" : "week";

  // Dynamic color states based on credits level
  const isLow = percentUsed < 20;
  const isMedium = percentUsed >= 20 && percentUsed < 50;
  const isHealthy = percentUsed >= 50;

  const getProgressColor = () => {
    if (isLow) return "from-red-500 to-red-400";
    if (isMedium) return "from-yellow-500 to-orange-400";
    return "from-blue-500 to-cyan-400";
  };

  const getCreditsColor = () => {
    if (isLow) return "text-red-400";
    if (isMedium) return "text-yellow-400";
    return "text-blue-400";
  };

  return (
    <div className="relative overflow-hidden border border-neutral-800 bg-neutral-900/50 p-6">
      {/* Subtle background glow */}
      <div
        className={cn(
          "absolute -top-20 -right-20 h-40 w-40 rounded-full opacity-20 blur-3xl",
          isLow ? "bg-red-500" : isMedium ? "bg-yellow-500" : "bg-blue-500",
        )}
      />

      <div className="relative">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Zap className={cn("h-5 w-5", getCreditsColor())} />
            <h3 className="text-lg font-medium text-white">Credits Balance</h3>
          </div>
          <span
            className={cn(
              "flex items-center gap-1.5 border px-3 py-1 text-xs font-medium",
              billing.plan === "PRO"
                ? "border-blue-500/30 bg-blue-500/10 text-blue-400"
                : "border-neutral-800 bg-neutral-900 text-neutral-400",
            )}
          >
            {billing.plan === "PRO" && (
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
            )}
            {billing.plan}
          </span>
        </div>

        <div className="mb-4">
          <div className="mb-3 flex items-end gap-2">
            <span
              className={cn(
                "text-5xl font-bold transition-colors",
                getCreditsColor(),
              )}
            >
              {formatCredits(credits)}
            </span>
            <span className="mb-2 font-light text-neutral-500">
              / {formatCredits(planCredits)} credits per {periodText}
            </span>
            {isLow && (
              <TrendingDown className="mb-2 h-5 w-5 animate-pulse text-red-400" />
            )}
            {isHealthy && <TrendingUp className="mb-2 h-5 w-5 text-blue-400" />}
          </div>

          {/* Progress bar */}
          <div className="h-2.5 overflow-hidden rounded-full bg-neutral-800">
            <div
              className={cn(
                "h-full rounded-full bg-gradient-to-r transition-all duration-500",
                getProgressColor(),
              )}
              style={{ width: `${Math.min(percentUsed, 100)}%` }}
            />
          </div>

          {/* Status indicator */}
          <div className="mt-3 flex items-center justify-between">
            <span
              className={cn(
                "text-xs font-medium",
                isLow
                  ? "text-red-400"
                  : isMedium
                    ? "text-yellow-400"
                    : "text-blue-400",
              )}
            >
              {isLow && "⚠ Low credits - consider topping up"}
              {isMedium && "Credits running moderate"}
              {isHealthy && "✓ Credits healthy"}
            </span>
            <span className="text-xs text-neutral-500">
              {percentUsed}% remaining
            </span>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-neutral-800 pt-4 text-sm font-light text-neutral-500">
          <span>
            Total used: {formatCredits(billing.total_credits_used ?? 0)} credits
            lifetime
          </span>
        </div>
      </div>
    </div>
  );
}
