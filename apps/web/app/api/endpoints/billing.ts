import { apiClient } from "../client";
import type { BillingInfo, Transaction } from "../types";

export const billingApi = {
  getBilling: (userId: string) => {
    return apiClient.get<BillingInfo>(`/api/user/${userId}/billing`);
  },

  getTransactions: (userId: string, limit = 20, offset = 0) => {
    return apiClient.get<{ transactions: Transaction[] }>(
      `/api/user/${userId}/transactions`,
      {
        params: { limit, offset },
      },
    );
  },

  getSubscription: (userId: string) => {
    return apiClient.get<any>(`/api/user/${userId}/subscription`);
  },

  cancelSubscription: (userId: string) => {
    return apiClient.post<any>(`/api/user/${userId}/subscription/cancel`);
  },

  createProCheckout: (data: {
    user_id: string;
    success_url?: string;
    cancel_url?: string;
  }) => {
    return apiClient.post<{ checkout_url: string }>(
      "/api/payments/checkout/pro",
      data,
    );
  },

  createAddonCheckout: (data: {
    user_id: string;
    addon_id: string;
    success_url?: string;
    cancel_url?: string;
  }) => {
    return apiClient.post<{ checkout_url: string }>(
      "/api/payments/checkout/addon",
      data,
    );
  },

  listAddons: () => {
    return apiClient.get<{ addons: any[] }>("/api/payments/addons");
  },
};
