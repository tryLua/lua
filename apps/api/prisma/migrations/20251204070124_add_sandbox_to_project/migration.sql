-- AlterTable
ALTER TABLE "Project" ADD COLUMN     "sandboxExpiresAt" TIMESTAMP(3),
ADD COLUMN     "sandboxId" TEXT,
ADD COLUMN     "sandboxUrl" TEXT;
