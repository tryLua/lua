import { useBilling } from "../hooks/use-billing";
import { cn } from "~/lib/utils";
import { tokens } from "~/styles/tokens";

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
      <div className={cn("rounded-xl border p-6", tokens.colors.border.subtle, tokens.colors.background.surface)}>
        <div className={cn("mb-4 h-6 w-40 animate-pulse rounded", tokens.colors.background.input)} />
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className={cn("h-12 animate-pulse rounded", tokens.colors.background.surface)} />
          ))}
        </div>
      </div>
    );
  }

  const getTypeIcon = (type: string) => {
    switch (type) {
      case "USAGE":
        return "🔥";
      case "SUBSCRIPTION":
        return "⚡";
      case "TOP_UP":
        return "💰";
      case "REFUND":
        return "↩️";
      case "FREE_GRANT":
        return "🎁";
      default:
        return "📝";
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
    <div className={cn("rounded-xl border p-6", tokens.colors.border.subtle, tokens.colors.background.surface)}>
      <h3 className={cn("mb-4 text-lg font-medium", tokens.colors.text.primary)}>Recent Activity</h3>

      {transactions.length === 0 ? (
        <div className={cn("py-8 text-center", tokens.colors.text.tertiary)}>
          No transactions yet
        </div>
      ) : (
        <div className="space-y-3">
          {transactions.map((tx) => (
            <div
              key={tx.id}
              className={cn("flex items-center justify-between rounded-lg p-3", tokens.colors.background.surface)}
            >
              <div className="flex items-center gap-3">
                <span className="text-xl">{getTypeIcon(tx.type)}</span>
                <div>
                  <div className={cn("text-sm font-medium", tokens.colors.text.primary)}>
                    {tx.description || tx.type.replace("_", " ").toLowerCase()}
                  </div>
                  <div className={cn("text-xs", tokens.colors.text.tertiary)}>
                    {formatDate(tx.createdAt)}
                    {tx.modelUsed && ` • ${tx.modelUsed}`}
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div
                  className={`font-medium ${tx.amount >= 0 ? "text-green-400" : "text-red-400"}`}
                >
                  {tx.amount >= 0 ? "+" : ""}
                  {tx.amount.toFixed(2)} credits
                </div>
                <div className={cn("text-xs", tokens.colors.text.tertiary)}>
                  Balance: {tx.balance.toFixed(2)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
