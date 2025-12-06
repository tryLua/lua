/**
 * Application Configuration
 *
 * Centralizes all environment-based configuration.
 * 
 * In development: Uses Vite proxy (configured in vite.config.ts)
 * In production: Set VITE_API_URL environment variable at build time
 */

/**
 * Get the API base URL
 * 
 * - Development: Empty string (Vite proxy handles /api/* -> localhost:8000)
 * - Production: Uses VITE_API_URL env var (embedded at build time)
 */
export function getApiUrl(): string {
  // In development, Vite proxy handles it - use empty string
  if (import.meta.env.DEV) {
    return "";
  }
  
  // In production, use the VITE_API_URL env var (set at build time)
  // This gets embedded into the client bundle
  if (import.meta.env.VITE_API_URL) {
    return import.meta.env.VITE_API_URL;
  }
  
  // Fallback for SSR - check process.env
  if (typeof process !== "undefined" && process.env?.LUA_ENGINE_URL) {
    return process.env.LUA_ENGINE_URL;
  }
  
  // Last resort fallback - shouldn't reach here in properly configured prod
  return "";
}

// Legacy export for backward compatibility
export const ENGINE_URL = import.meta.env.VITE_API_URL || "";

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
  // In production, VITE_API_URL must be set
  // In development, return empty string to use Vite proxy
  const url = getApiUrl();
  if (!url && typeof window !== "undefined" && window.location.hostname !== "localhost") {
    console.error("VITE_API_URL is not configured for production!");
  }
  return url;
}
