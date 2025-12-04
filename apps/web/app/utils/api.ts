/**
 * API client for Lua Engine backend
 *
 * All requests include credentials (cookies) for session-based authentication.
 */

import { getEngineUrl } from "./config";

const ENGINE_URL = getEngineUrl();

/**
 * Base fetch options for authenticated requests
 */
const authFetchOptions: RequestInit = {
  credentials: "include", // Send session cookies
};

/**
 * Billing API
 */
export const billingApi = {
  /**
   * Get user's billing info (credits, plan, etc.)
   */
  async getBilling(userId: string) {
    const res = await fetch(
      `${ENGINE_URL}/api/user/${userId}/billing`,
      authFetchOptions,
    );
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      throw new Error("Failed to fetch billing info");
    }
    return res.json();
  },

  /**
   * Get user's transaction history
   */
  async getTransactions(userId: string, limit = 20, offset = 0) {
    const res = await fetch(
      `${ENGINE_URL}/api/user/${userId}/transactions?limit=${limit}&offset=${offset}`,
      authFetchOptions,
    );
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      throw new Error("Failed to fetch transactions");
    }
    return res.json();
  },

  /**
   * Get subscription status
   */
  async getSubscription(userId: string) {
    const res = await fetch(
      `${ENGINE_URL}/api/user/${userId}/subscription`,
      authFetchOptions,
    );
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      throw new Error("Failed to fetch subscription");
    }
    return res.json();
  },

  /**
   * Create Pro subscription checkout
   */
  async createProCheckout(userId: string) {
    const res = await fetch(`${ENGINE_URL}/api/payments/checkout/pro`, {
      ...authFetchOptions,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId }),
    });
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      throw new Error("Failed to create checkout");
    }
    return res.json();
  },

  /**
   * Create add-on checkout (Pro users only)
   */
  async createAddonCheckout(userId: string, addonId = "addon") {
    const res = await fetch(`${ENGINE_URL}/api/payments/checkout/addon`, {
      ...authFetchOptions,
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, addon_id: addonId }),
    });
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      if (res.status === 400) {
        const error = await res.json();
        throw new Error(error.detail || "Only Pro users can buy add-ons");
      }
      throw new Error("Failed to create checkout");
    }
    return res.json();
  },

  /**
   * Get available add-on packages (public endpoint)
   */
  async getAddons() {
    const res = await fetch(`${ENGINE_URL}/api/payments/addons`);
    if (!res.ok) throw new Error("Failed to fetch add-ons");
    return res.json();
  },

  /**
   * Cancel subscription
   */
  async cancelSubscription(userId: string) {
    const res = await fetch(
      `${ENGINE_URL}/api/user/${userId}/subscription/cancel`,
      {
        ...authFetchOptions,
        method: "POST",
      },
    );
    if (!res.ok) {
      if (res.status === 401) throw new Error("Not authenticated");
      if (res.status === 403) throw new Error("Access denied");
      throw new Error("Failed to cancel subscription");
    }
    return res.json();
  },
};
