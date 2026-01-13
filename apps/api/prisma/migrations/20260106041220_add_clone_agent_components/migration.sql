-- CreateEnum
CREATE TYPE "CloneStatus" AS ENUM ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED');

-- AlterTable
ALTER TABLE "website_templates" ADD COLUMN     "cloneCompletedAt" TIMESTAMP(3),
ADD COLUMN     "cloneError" TEXT,
ADD COLUMN     "cloneStartedAt" TIMESTAMP(3),
ADD COLUMN     "cloneStatus" "CloneStatus",
ADD COLUMN     "cloneThreadId" TEXT;

-- CreateTable
CREATE TABLE "website_template_components" (
    "id" TEXT NOT NULL,
    "websiteTemplateId" TEXT NOT NULL,
    "filePath" TEXT NOT NULL,
    "content" TEXT NOT NULL,
    "fileType" TEXT NOT NULL,
    "order" INTEGER NOT NULL DEFAULT 0,
    "description" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "website_template_components_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "website_template_components_websiteTemplateId_idx" ON "website_template_components"("websiteTemplateId");

-- CreateIndex
CREATE UNIQUE INDEX "website_template_components_websiteTemplateId_filePath_key" ON "website_template_components"("websiteTemplateId", "filePath");

-- CreateIndex
CREATE INDEX "website_templates_cloneStatus_idx" ON "website_templates"("cloneStatus");

-- AddForeignKey
ALTER TABLE "website_template_components" ADD CONSTRAINT "website_template_components_websiteTemplateId_fkey" FOREIGN KEY ("websiteTemplateId") REFERENCES "website_templates"("id") ON DELETE CASCADE ON UPDATE CASCADE;
