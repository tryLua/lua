-- CreateEnum
CREATE TYPE "WebsiteTemplateScrapeRunStatus" AS ENUM ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED');

-- CreateEnum
CREATE TYPE "WebsiteTemplateScrapeTaskStatus" AS ENUM ('PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED');

-- CreateEnum
CREATE TYPE "WebsiteTemplateScrapeLogLevel" AS ENUM ('DEBUG', 'INFO', 'WARN', 'ERROR');

-- AlterTable
ALTER TABLE "website_templates" ADD COLUMN     "htmlPreview" TEXT,
ADD COLUMN     "htmlSha256" TEXT,
ADD COLUMN     "htmlSizeBytes" INTEGER,
ADD COLUMN     "htmlStorageKey" TEXT,
ALTER COLUMN "html" DROP NOT NULL;

-- CreateTable
CREATE TABLE "website_template_scrape_runs" (
    "id" TEXT NOT NULL,
    "createdByUserId" TEXT NOT NULL,
    "status" "WebsiteTemplateScrapeRunStatus" NOT NULL DEFAULT 'PENDING',
    "concurrency" INTEGER NOT NULL DEFAULT 5,
    "totalTasks" INTEGER NOT NULL DEFAULT 0,
    "succeededTasks" INTEGER NOT NULL DEFAULT 0,
    "failedTasks" INTEGER NOT NULL DEFAULT 0,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "startedAt" TIMESTAMP(3),
    "completedAt" TIMESTAMP(3),

    CONSTRAINT "website_template_scrape_runs_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "website_template_scrape_tasks" (
    "id" TEXT NOT NULL,
    "runId" TEXT NOT NULL,
    "url" TEXT NOT NULL,
    "status" "WebsiteTemplateScrapeTaskStatus" NOT NULL DEFAULT 'PENDING',
    "attemptCount" INTEGER NOT NULL DEFAULT 0,
    "error" TEXT,
    "htmlStorageKey" TEXT,
    "screenshotStorageKey" TEXT,
    "websiteTemplateId" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "startedAt" TIMESTAMP(3),
    "completedAt" TIMESTAMP(3),

    CONSTRAINT "website_template_scrape_tasks_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "website_template_scrape_logs" (
    "id" TEXT NOT NULL,
    "runId" TEXT NOT NULL,
    "taskId" TEXT,
    "level" "WebsiteTemplateScrapeLogLevel" NOT NULL DEFAULT 'INFO',
    "message" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "website_template_scrape_logs_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "website_template_scrape_runs_createdByUserId_createdAt_idx" ON "website_template_scrape_runs"("createdByUserId", "createdAt");

-- CreateIndex
CREATE INDEX "website_template_scrape_runs_status_createdAt_idx" ON "website_template_scrape_runs"("status", "createdAt");

-- CreateIndex
CREATE INDEX "website_template_scrape_tasks_runId_status_idx" ON "website_template_scrape_tasks"("runId", "status");

-- CreateIndex
CREATE INDEX "website_template_scrape_tasks_status_createdAt_idx" ON "website_template_scrape_tasks"("status", "createdAt");

-- CreateIndex
CREATE INDEX "website_template_scrape_logs_runId_createdAt_idx" ON "website_template_scrape_logs"("runId", "createdAt");

-- CreateIndex
CREATE INDEX "website_template_scrape_logs_taskId_createdAt_idx" ON "website_template_scrape_logs"("taskId", "createdAt");

-- AddForeignKey
ALTER TABLE "website_template_scrape_runs" ADD CONSTRAINT "website_template_scrape_runs_createdByUserId_fkey" FOREIGN KEY ("createdByUserId") REFERENCES "user"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "website_template_scrape_tasks" ADD CONSTRAINT "website_template_scrape_tasks_runId_fkey" FOREIGN KEY ("runId") REFERENCES "website_template_scrape_runs"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "website_template_scrape_tasks" ADD CONSTRAINT "website_template_scrape_tasks_websiteTemplateId_fkey" FOREIGN KEY ("websiteTemplateId") REFERENCES "website_templates"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "website_template_scrape_logs" ADD CONSTRAINT "website_template_scrape_logs_runId_fkey" FOREIGN KEY ("runId") REFERENCES "website_template_scrape_runs"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "website_template_scrape_logs" ADD CONSTRAINT "website_template_scrape_logs_taskId_fkey" FOREIGN KEY ("taskId") REFERENCES "website_template_scrape_tasks"("id") ON DELETE SET NULL ON UPDATE CASCADE;
