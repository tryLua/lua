-- Reconcile enum drift: ensure ComponentCategory has OTHER
-- Idempotent on Postgres 12+
ALTER TYPE "ComponentCategory" ADD VALUE IF NOT EXISTS 'OTHER';
