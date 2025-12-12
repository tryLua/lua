import { apiClient } from "../client";
import type { ComponentsResponse } from "../types";

export const componentsApi = {
  /**
   * Get user's saved components from their library
   */
  getUserComponents: (
    userId: string,
    params?: {
      limit?: number;
      offset?: number;
      category?: string;
    },
  ) => {
    return apiClient.get<ComponentsResponse>(`/api/components/${userId}`, {
      params: params as Record<string, string | number | boolean | undefined>,
    });
  },
};
