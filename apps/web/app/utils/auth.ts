import { betterAuth } from "better-auth";
import { prismaAdapter } from "better-auth/adapters/prisma";
import { PrismaClient } from "@prisma/client";
import { jwt } from "better-auth/plugins";

export const prisma = new PrismaClient();

// Dynamic configuration based on environment
const isProd = process.env.NODE_ENV === "production";

// Get trusted origins from environment, with fallbacks for development
const TRUSTED_ORIGINS = (
  process.env.TRUSTED_ORIGINS || "http://localhost:5173,http://localhost:3000"
)
  .split(",")
  .map((origin) => origin.trim());

export const auth = betterAuth({
  database: prismaAdapter(prisma, {
    provider: "postgresql",
  }),
  plugins: [
    jwt({
      jwt: {
        issuer: process.env.JWT_ISSUER || process.env.APP_URL || "http://localhost:5173",
        audience: process.env.JWT_AUDIENCE || process.env.APP_URL || "http://localhost:5173",
        expirationTime: process.env.JWT_EXPIRATION || "1h",
      },
      jwks: {
        keyPairConfig: {
          alg: "RS256",
        },
      },
    }),
  ],
  trustedOrigins: [
    ...TRUSTED_ORIGINS,
    // Dev / Staging
    "https://nexus.alwinsunil.in",
    "https://api.nexus.alwinsunil.in",
    // Production
    "https://trylua.com",
    "https://api.trylua.com",
  ],
  crossSubDomainCookies: {
    enabled: true,
    domain:
      process.env.COOKIE_DOMAIN || (isProd ? ".trylua.com" : ".localhost"),
  },
  socialProviders: {
    google: {
      clientId: process.env.GOOGLE_CLIENT_ID as string,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET as string,
    },
  },
});
