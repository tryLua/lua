import { getEngineUrl } from "~/utils/config";
import { authClient } from "~/utils/auth-client";

const BASE_URL = getEngineUrl();

async function getAuthToken(): Promise<string | null> {
  try {
    const { data } = await authClient.token();
    return data?.token || null;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  status: number;
  data: any;

  constructor(message: string, status: number, data?: any) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

interface RequestOptions extends RequestInit {
  params?: Record<string, string | number | boolean | undefined>;
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestOptions = {},
  ): Promise<T> {
    const { params, ...init } = options;

    let url = `${this.baseUrl}${endpoint}`;

    if (params) {
      const searchParams = new URLSearchParams();
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) {
          searchParams.append(key, String(value));
        }
      });
      url += `?${searchParams.toString()}`;
    }

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
    };

    // Merge additional headers from init
    if (init.headers) {
      if (init.headers instanceof Headers) {
        init.headers.forEach((value, key) => {
          headers[key] = value;
        });
      } else if (typeof init.headers === 'object') {
        Object.assign(headers, init.headers);
      }
    }

    // Add JWT Bearer token for backend API requests
    const token = await getAuthToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const config: RequestInit = {
      ...init,
      headers,
      credentials: "omit", // Don't send cookies cross-origin; use JWT instead
    };

    const response = await fetch(url, config);

    if (!response.ok) {
      // Try to parse error message from JSON
      let errorMessage = "An unexpected error occurred";
      let errorData: any = null;

      try {
        errorData = await response.json();
        // Handle structured detail (e.g. insufficient credits)
        if (errorData.detail && typeof errorData.detail === "object") {
          if (errorData.detail.error === "insufficient_credits") {
            errorMessage = `Insufficient credits: need ${errorData.detail.required?.toFixed(2)}, have ${errorData.detail.available?.toFixed(2)}`;
          } else {
            errorMessage = JSON.stringify(errorData.detail);
          }
        } else {
          errorMessage = errorData.detail || errorData.message || errorMessage;
        }
      } catch {
        // Fallback to status text
        errorMessage = response.statusText;
      }

      throw new ApiError(errorMessage, response.status, errorData);
    }

    // Return null for 204 No Content
    if (response.status === 204) {
      return null as T;
    }

    return response.json();
  }

  get<T>(endpoint: string, options?: RequestOptions) {
    return this.request<T>(endpoint, { ...options, method: "GET" });
  }

  post<T>(endpoint: string, body?: any, options?: RequestOptions) {
    return this.request<T>(endpoint, {
      ...options,
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  put<T>(endpoint: string, body?: any, options?: RequestOptions) {
    return this.request<T>(endpoint, {
      ...options,
      method: "PUT",
      body: JSON.stringify(body),
    });
  }

  patch<T>(endpoint: string, body?: any, options?: RequestOptions) {
    return this.request<T>(endpoint, {
      ...options,
      method: "PATCH",
      body: JSON.stringify(body),
    });
  }

  delete<T>(endpoint: string, options?: RequestOptions) {
    return this.request<T>(endpoint, { ...options, method: "DELETE" });
  }

  async fetch(
    endpoint: string,
    options: RequestOptions = {},
  ): Promise<Response> {
    const { params, ...init } = options;
    let url = `${this.baseUrl}${endpoint}`;
    if (params) {
      const searchParams = new URLSearchParams();
      Object.entries(params).forEach(([key, value]) => {
        if (value !== undefined) {
          searchParams.append(key, String(value));
        }
      });
      url += `?${searchParams.toString()}`;
    }
    const headers: Record<string, string> = {};

    // Merge additional headers from init
    if (init.headers) {
      if (init.headers instanceof Headers) {
        init.headers.forEach((value, key) => {
          headers[key] = value;
        });
      } else if (typeof init.headers === "object") {
        Object.assign(headers, init.headers);
      }
    }

    // Add JWT Bearer token
    const token = await getAuthToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
    const config: RequestInit = {
      ...init,
      headers,
      credentials: "omit",
    };
    return fetch(url, config);
  }
}

export const apiClient = new ApiClient(BASE_URL);
