import { useBilling } from "../hooks/use-billing";

interface PointsDisplayProps {
  userId: string;
  compact?: boolean;
}

/**
 * Displays user's current points balance
 * Use compact mode for navbar, full mode for settings page
 */
export function PointsDisplay({ userId, compact = false }: PointsDisplayProps) {
  const { billing, loading } = useBilling(userId);

  if (loading) {
    return (
      <div className="animate-pulse">
        <div className="h-4 w-16 rounded bg-white/10" />
      </div>
    );
  }

  if (!billing) return null;

  if (compact) {
    return (
      <div className="flex items-center gap-1.5 rounded-full bg-white/5 px-3 py-1 text-sm">
        <span className="text-yellow-400">⚡</span>
        <span className="font-medium text-white">{billing.points}</span>
        <span className="text-white/50">pts</span>
      </div>
    );
  }

  // Full display
  const percentUsed = billing.plan_points > 0 
    ? Math.round((billing.points / billing.plan_points) * 100) 
    : 0;

  return (
    <div className="rounded-xl border border-white/10 bg-white/5 p-6">
      <div className="mb-4 flex items-center justify-between">
        <h3 className="text-lg font-medium text-white">Points Balance</h3>
        <span className={`rounded-full px-3 py-1 text-xs font-medium ${
          billing.plan === "PRO" 
            ? "bg-yellow-500/20 text-yellow-400" 
            : "bg-white/10 text-white/70"
        }`}>
          {billing.plan}
        </span>
      </div>

      <div className="mb-4">
        <div className="mb-2 flex items-end gap-2">
          <span className="text-4xl font-bold text-white">{billing.points}</span>
          <span className="mb-1 text-white/50">/ {billing.plan_points} pts</span>
        </div>
        
        {/* Progress bar */}
        <div className="h-2 overflow-hidden rounded-full bg-white/10">
          <div 
            className="h-full rounded-full bg-gradient-to-r from-yellow-500 to-yellow-400 transition-all"
            style={{ width: `${Math.min(percentUsed, 100)}%` }}
          />
        </div>
      </div>

      <div className="text-sm text-white/50">
        Total used: {billing.total_points_used.toLocaleString()} pts lifetime
      </div>
    </div>
  );
}
