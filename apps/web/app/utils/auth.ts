import { betterAuth } from "better-auth";
import { prismaAdapter } from "better-auth/adapters/prisma";
import { PrismaClient } from "@prisma/client";

export const prisma = new PrismaClient();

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
  trustedOrigins: [
    ...TRUSTED_ORIGINS,
    "https://nexus.alwinsunil.in",
    "https://api.nexus.alwinsunil.in",
  ],
  crossSubDomainCookies: {
    enabled: true,
    domain: ".nexus.alwinsunil.in",
  },
  socialProviders: {
    google: {
      clientId: process.env.GOOGLE_CLIENT_ID as string,
      clientSecret: process.env.GOOGLE_CLIENT_SECRET as string,
    },
  },
});
