-- Add a persisted copy of the embedding input document for debugging/repro.
ALTER TABLE "website_templates"
ADD COLUMN IF NOT EXISTS "embeddingDocument" TEXT;
