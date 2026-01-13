-- CreateEnum for Visibility
CREATE TYPE "Visibility" AS ENUM ('PRIVATE', 'PUBLIC');

-- AlterTable Project
ALTER TABLE "Project" ADD COLUMN "visibility" "Visibility" NOT NULL DEFAULT 'PRIVATE';
ALTER TABLE "Project" ADD COLUMN "isPaid" BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE "Project" ADD COLUMN "sandboxCreatedAt" TIMESTAMP(3);
