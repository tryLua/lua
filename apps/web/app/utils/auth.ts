import { betterAuth } from "better-auth";
import { prismaAdapter } from "better-auth/adapters/prisma";
import { PrismaClient } from "@prisma/client";

export const prisma = new PrismaClient();

function normalizeOrigin(origin: string): string {
  // Origins never include a path; ensure we don't accidentally keep trailing slashes.
  return origin.trim().replace(/\/+$/, "");
}

function inferCookieDomainFromUrl(url: string | undefined): string | undefined {
  if (!url) return undefined;
  try {
    const hostname = new URL(url).hostname;
    if (!hostname) return undefined;
    return `.${hostname.replace(/^\.+/, "")}`;
  } catch {
    return undefined;
  }
}

// NOTE: env vars should be set per-environment (dev vs prod) so the same codebase works
// for nexus.alwinsunil.in and trylua.com.
const TRUSTED_ORIGINS = (
  process.env.TRUSTED_ORIGINS || "http://localhost:5173,http://localhost:3000"
)
  .split(",")
  .map(normalizeOrigin)
  .filter(Boolean);

// Better Auth uses production-mode cookie behavior when NODE_ENV=production.
const isProduction = process.env.NODE_ENV === "production";

// Cookie domain must cover both the web and API hostnames.
// Example (dev):  BETTER_AUTH_URL=https://nexus.alwinsunil.in  => .nexus.alwinsunil.in
// Example (prod): BETTER_AUTH_URL=https://trylua.com           => .trylua.com
const COOKIE_DOMAIN =
  process.env.COOKIE_DOMAIN ||
  inferCookieDomainFromUrl(process.env.BETTER_AUTH_URL);

const extraTrustedOrigins = [process.env.BETTER_AUTH_URL, process.env.APP_URL]
  .map((v) => (v ? normalizeOrigin(v) : ""))
  .filter(Boolean);

export const auth = betterAuth({
  database: prismaAdapter(prisma, {
    provider: "postgresql",
  }),
  trustedOrigins: [...TRUSTED_ORIGINS, ...extraTrustedOrigins],
  advanced: {
    // Cross-subdomain cookies for sharing session between web and API
    crossSubDomainCookies: {
      enabled: Boolean(COOKIE_DOMAIN),
      domain: COOKIE_DOMAIN,
    },
    // Force secure cookies in production (required for cross-subdomain)
    useSecureCookies: isProduction,
    // Cookie settings for cross-origin support
    cookies: {
      session_token: {
        name: "better-auth.session_token",
        attributes: {
          // SameSite=None is required for cross-subdomain cookies with credentials
          sameSite: isProduction ? "none" : "lax",
          secure: isProduction,
          httpOnly: true,
          path: "/",
        },
      },
    },
  },
  socialProviders: {
    google: {
      clientId: process.env.GOOGLE_CLIENT_ID as string,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET as string,
    },
  },
});
