/**
 * Application Configuration
 * 
 * Centralizes all environment-based configuration.
 * In production, set the VITE_* environment variables.
 */

/**
 * Lua Engine API URL
 * Set VITE_LUA_ENGINE_URL in production
 */
export const ENGINE_URL = import.meta.env.VITE_LUA_ENGINE_URL || "";

/**
 * Validate that required environment variables are set
 */
export function validateConfig(): { valid: boolean; errors: string[] } {
  const errors: string[] = [];
  
  if (!ENGINE_URL) {
    errors.push("VITE_LUA_ENGINE_URL is not set");
  }
  
  return {
    valid: errors.length === 0,
    errors,
  };
}

/**
 * Get the engine URL, throwing if not configured
 */
export function getEngineUrl(): string {
  if (!ENGINE_URL) {
    console.error("VITE_LUA_ENGINE_URL environment variable is not set");
    // In development, fall back to localhost
    if (import.meta.env.DEV) {
      return "http://localhost:8000";
    }
    throw new Error("API URL not configured");
  }
  return ENGINE_URL;
}
