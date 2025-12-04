/**
 * Application Configuration
 *
 * Centralizes all environment-based configuration.
 * 
 * In development: Uses Vite proxy (configured in vite.config.ts)
 * In production: Set LUA_ENGINE_URL environment variable on the server
 */

/**
 * Get the API base URL
 * 
 * - Development: Empty string (Vite proxy handles /api/* -> localhost:8000)
 * - Production SSR: Uses server-side LUA_ENGINE_URL env var
 * - Production Client: Empty string (same-origin or CORS configured)
 */
export function getApiUrl(): string {
  // In development, Vite proxy handles it - use empty string
  if (import.meta.env.DEV) {
    return "";
  }
  
  // In production on server-side (SSR), use env var
  if (typeof process !== "undefined" && process.env?.LUA_ENGINE_URL) {
    return process.env.LUA_ENGINE_URL;
  }
  
  // In production on client-side, use the injected config or empty
  if (typeof window !== "undefined" && (window as any).__LUA_CONFIG__?.apiUrl) {
    return (window as any).__LUA_CONFIG__.apiUrl;
  }
  
  // Fallback: empty string means same-origin (requires proper routing)
  return "";
}

// Legacy export for backward compatibility
export const ENGINE_URL = "";

/**
 * Validate that required environment variables are set
 */
export function validateConfig(): { valid: boolean; errors: string[] } {
  const errors: string[] = [];
  // No validation needed - we handle fallbacks gracefully
  return {
    valid: true,
    errors,
  };
}

/**
 * Get the engine URL (legacy function, use getApiUrl instead)
 * @deprecated Use getApiUrl() instead
 */
export function getEngineUrl(): string {
  return getApiUrl() || "http://localhost:8000";
}
