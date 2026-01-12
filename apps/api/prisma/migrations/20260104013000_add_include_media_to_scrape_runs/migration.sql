-- Add includeMedia flag to control whether media is kept in captured HTML.
-- Base64 data: URIs are stripped server-side regardless.

ALTER TABLE "website_template_scrape_runs"
ADD COLUMN "includeMedia" BOOLEAN NOT NULL DEFAULT false;
