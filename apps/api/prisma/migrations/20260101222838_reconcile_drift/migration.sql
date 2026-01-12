-- CreateEnum
CREATE TYPE "ComponentStyle" AS ENUM ('MINIMAL', 'CORPORATE', 'NEOBRUTALISM', 'GLASSMORPHIC', 'WEB3_FUTURISTIC', 'CLASSIC');

-- CreateEnum
CREATE TYPE "ComponentTheme" AS ENUM ('LIGHT', 'DARK', 'BOTH');

-- DropForeignKey
ALTER TABLE "components" DROP CONSTRAINT "components_userId_fkey";

-- AlterTable
ALTER TABLE "activity" ADD COLUMN     "key" TEXT;

-- AlterTable
ALTER TABLE "components" ADD COLUMN     "screenshot" TEXT,
ADD COLUMN     "style" "ComponentStyle" NOT NULL,
ADD COLUMN     "tags" TEXT[],
ADD COLUMN     "theme" "ComponentTheme" NOT NULL,
ADD COLUMN     "updatedAt" TIMESTAMP(3) NOT NULL,
ALTER COLUMN "userId" DROP NOT NULL;

-- AlterTable
ALTER TABLE "job" ADD COLUMN     "selectedComponents" JSONB;

-- AlterTable
ALTER TABLE "websites" ADD COLUMN     "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP;

-- CreateTable
CREATE TABLE "checkpoint_blobs" (
    "thread_id" TEXT NOT NULL,
    "checkpoint_ns" TEXT NOT NULL DEFAULT '',
    "channel" TEXT NOT NULL,
    "version" TEXT NOT NULL,
    "type" TEXT NOT NULL,
    "blob" BYTEA,

    CONSTRAINT "checkpoint_blobs_pkey" PRIMARY KEY ("thread_id","checkpoint_ns","channel","version")
);

-- CreateTable
CREATE TABLE "checkpoint_migrations" (
    "v" INTEGER NOT NULL,

    CONSTRAINT "checkpoint_migrations_pkey" PRIMARY KEY ("v")
);

-- CreateTable
CREATE TABLE "checkpoint_writes" (
    "thread_id" TEXT NOT NULL,
    "checkpoint_ns" TEXT NOT NULL DEFAULT '',
    "checkpoint_id" TEXT NOT NULL,
    "task_id" TEXT NOT NULL,
    "idx" INTEGER NOT NULL,
    "channel" TEXT NOT NULL,
    "type" TEXT,
    "blob" BYTEA NOT NULL,
    "task_path" TEXT NOT NULL DEFAULT '',

    CONSTRAINT "checkpoint_writes_pkey" PRIMARY KEY ("thread_id","checkpoint_ns","checkpoint_id","task_id","idx")
);

-- CreateTable
CREATE TABLE "checkpoints" (
    "thread_id" TEXT NOT NULL,
    "checkpoint_ns" TEXT NOT NULL DEFAULT '',
    "checkpoint_id" TEXT NOT NULL,
    "parent_checkpoint_id" TEXT,
    "type" TEXT,
    "checkpoint" JSONB NOT NULL,
    "metadata" JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT "checkpoints_pkey" PRIMARY KEY ("thread_id","checkpoint_ns","checkpoint_id")
);

-- CreateTable
CREATE TABLE "jwks" (
    "id" TEXT NOT NULL,
    "publicKey" TEXT NOT NULL,
    "privateKey" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "algorithm" TEXT NOT NULL DEFAULT 'RS256',
    "expiresAt" TIMESTAMP(3) NOT NULL DEFAULT (now() + '30 days'::interval),
    "kid" TEXT,
    "use" TEXT NOT NULL DEFAULT 'sig',

    CONSTRAINT "jwks_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "user_components" (
    "id" TEXT NOT NULL,
    "userId" TEXT NOT NULL,
    "componentId" TEXT NOT NULL,
    "savedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "user_components_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "jwks_kid_key" ON "jwks"("kid" ASC);

-- CreateIndex
CREATE INDEX "user_components_componentId_idx" ON "user_components"("componentId" ASC);

-- CreateIndex
CREATE UNIQUE INDEX "user_components_userId_componentId_key" ON "user_components"("userId" ASC, "componentId" ASC);

-- CreateIndex
CREATE INDEX "user_components_userId_savedAt_idx" ON "user_components"("userId" ASC, "savedAt" ASC);

-- CreateIndex
CREATE INDEX "Project_userId_visibility_idx" ON "Project"("userId" ASC, "visibility" ASC);

-- CreateIndex
CREATE INDEX "Project_visibility_createdAt_idx" ON "Project"("visibility" ASC, "createdAt" ASC);

-- CreateIndex
CREATE INDEX "activity_messageId_createdAt_idx" ON "activity"("messageId" ASC, "createdAt" ASC);

-- CreateIndex
CREATE UNIQUE INDEX "activity_messageId_type_key_key" ON "activity"("messageId" ASC, "type" ASC, "key" ASC);

-- CreateIndex
CREATE INDEX "components_createdAt_idx" ON "components"("createdAt" ASC);

-- CreateIndex
CREATE INDEX "components_designSystemId_layout_idx" ON "components"("designSystemId" ASC, "layout" ASC);

-- CreateIndex
CREATE INDEX "conversation_projectId_idx" ON "conversation"("projectId" ASC);

-- CreateIndex
CREATE INDEX "design_systems_websiteId_idx" ON "design_systems"("websiteId" ASC);

-- CreateIndex
CREATE INDEX "message_conversationId_createdAt_idx" ON "message"("conversationId" ASC, "createdAt" ASC);

-- AddForeignKey
ALTER TABLE "user_components" ADD CONSTRAINT "user_components_componentId_fkey" FOREIGN KEY ("componentId") REFERENCES "components"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "user_components" ADD CONSTRAINT "user_components_userId_fkey" FOREIGN KEY ("userId") REFERENCES "user"("id") ON DELETE CASCADE ON UPDATE CASCADE;

