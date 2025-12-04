import { useState, useEffect, useCallback } from "react";
import { billingApi } from "../utils/api";

interface BillingInfo {
  plan: string;
  credits: number;          // Float with 2 decimal places
  total_credits_used: number;
  plan_price: number;
  plan_credits: number;
  can_buy_addon: boolean;   // Only Pro users can buy add-ons
}

interface Transaction {
  id: string;
  type: string;
  amount: number;           // Float
  balance: number;          // Float
  description: string | null;
  createdAt: string;
  modelUsed: string | null;
}

interface SubscriptionStatus {
  plan: string;
  subscription_id: string | null;
  is_active: boolean;
  credits: number;          // Float (backend still returns as 'points' for compatibility)
  credits_reset_at: string | null;
}

export function useBilling(userId: string | undefined) {
  const [billing, setBilling] = useState<BillingInfo | null>(null);
  const [subscription, setSubscription] = useState<SubscriptionStatus | null>(
    null,
  );
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchBilling = useCallback(async () => {
    if (!userId) return;

    try {
      setLoading(true);
      const [billingData, subData, txData] = await Promise.all([
        billingApi.getBilling(userId),
        billingApi.getSubscription(userId),
        billingApi.getTransactions(userId),
      ]);

      setBilling(billingData);
      setSubscription(subData);
      setTransactions(txData.transactions || []);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load billing");
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    fetchBilling();
  }, [fetchBilling]);

  const upgradeToPro = async () => {
    if (!userId) return;
    try {
      const { checkout_url } = await billingApi.createProCheckout(userId);
      if (checkout_url) {
        window.location.href = checkout_url;
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create checkout",
      );
    }
  };

  const buyAddon = async (addonId = "addon") => {
    if (!userId) return;
    try {
      const { checkout_url } = await billingApi.createAddonCheckout(userId, addonId);
      if (checkout_url) {
        window.location.href = checkout_url;
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create checkout",
      );
    }
  };

  const cancelSubscription = async () => {
    if (!userId) return;
    try {
      await billingApi.cancelSubscription(userId);
      await fetchBilling(); // Refresh data
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to cancel subscription",
      );
    }
  };

  return {
    billing,
    subscription,
    transactions,
    loading,
    error,
    refresh: fetchBilling,
    upgradeToPro,
    buyAddon,
    cancelSubscription,
  };
}
