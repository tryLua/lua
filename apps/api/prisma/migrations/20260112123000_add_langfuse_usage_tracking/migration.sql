-- AlterTable
ALTER TABLE "job" ADD COLUMN     "langfuseTraceId" TEXT,
ADD COLUMN     "langfuseInputTokens" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "langfuseOutputTokens" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "langfuseCostUsd" DOUBLE PRECISION NOT NULL DEFAULT 0,
ADD COLUMN     "langfuseSyncedAt" TIMESTAMP(3);

-- AlterTable
ALTER TABLE "website_templates" ADD COLUMN     "cloneLangfuseTraceId" TEXT,
ADD COLUMN     "cloneLangfuseInputTokens" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "cloneLangfuseOutputTokens" INTEGER NOT NULL DEFAULT 0,
ADD COLUMN     "cloneLangfuseCostUsd" DOUBLE PRECISION NOT NULL DEFAULT 0,
ADD COLUMN     "cloneLangfuseSyncedAt" TIMESTAMP(3);
