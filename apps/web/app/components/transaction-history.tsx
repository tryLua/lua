import { useBilling } from "../hooks/use-billing";

interface TransactionHistoryProps {
  userId: string;
}

/**
 * Shows recent point transactions
 */
export function TransactionHistory({ userId }: TransactionHistoryProps) {
  const { transactions, loading } = useBilling(userId);

  if (loading) {
    return (
      <div className="rounded-xl border border-white/10 bg-white/5 p-6">
        <div className="mb-4 h-6 w-40 animate-pulse rounded bg-white/10" />
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-12 animate-pulse rounded bg-white/5" />
          ))}
        </div>
      </div>
    );
  }

  const getTypeIcon = (type: string) => {
    switch (type) {
      case "USAGE": return "🔥";
      case "SUBSCRIPTION": return "⚡";
      case "TOP_UP": return "💰";
      case "REFUND": return "↩️";
      case "FREE_GRANT": return "🎁";
      default: return "📝";
    }
  };

  const getTypeColor = (type: string) => {
    switch (type) {
      case "USAGE": return "text-red-400";
      case "SUBSCRIPTION": return "text-yellow-400";
      case "TOP_UP": return "text-green-400";
      case "REFUND": return "text-blue-400";
      case "FREE_GRANT": return "text-purple-400";
      default: return "text-white/50";
    }
  };

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  return (
    <div className="rounded-xl border border-white/10 bg-white/5 p-6">
      <h3 className="mb-4 text-lg font-medium text-white">Recent Activity</h3>

      {transactions.length === 0 ? (
        <div className="py-8 text-center text-white/50">
          No transactions yet
        </div>
      ) : (
        <div className="space-y-3">
          {transactions.map((tx) => (
            <div
              key={tx.id}
              className="flex items-center justify-between rounded-lg bg-white/5 p-3"
            >
              <div className="flex items-center gap-3">
                <span className="text-xl">{getTypeIcon(tx.type)}</span>
                <div>
                  <div className="text-sm font-medium text-white">
                    {tx.description || tx.type.replace("_", " ").toLowerCase()}
                  </div>
                  <div className="text-xs text-white/50">
                    {formatDate(tx.created_at)}
                    {tx.model && ` • ${tx.model}`}
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className={`font-medium ${tx.amount >= 0 ? "text-green-400" : "text-red-400"}`}>
                  {tx.amount >= 0 ? "+" : ""}{tx.amount} pts
                </div>
                <div className="text-xs text-white/50">
                  Balance: {tx.balance}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
