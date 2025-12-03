import { createAuthClient } from "better-auth/react";

// Use environment variable for base URL, with fallback for development
const BASE_URL = typeof window !== 'undefined' 
  ? window.location.origin 
  : (import.meta.env.VITE_APP_URL || "http://localhost:5173");

export const authClient = createAuthClient({
    baseURL: BASE_URL,
});
