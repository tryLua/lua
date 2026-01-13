-- CreateTable
CREATE TABLE "website_templates" (
    "id" TEXT NOT NULL,
    "label" TEXT NOT NULL,
    "html" TEXT NOT NULL,
    "description" TEXT,
    "theme" TEXT,
    "design" TEXT,
    "style" TEXT,
    "colorPalette" JSONB,
    "typography" JSONB,
    "vectorHints" JSONB,
    "industries" TEXT[],
    "tags" TEXT[],
    "sourceUrl" TEXT,
    "screenshot" TEXT,
    "embedding" vector,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "website_templates_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "website_templates_theme_idx" ON "website_templates"("theme");

-- CreateIndex
CREATE INDEX "website_templates_style_idx" ON "website_templates"("style");

-- CreateIndex
CREATE INDEX "website_templates_createdAt_idx" ON "website_templates"("createdAt");
