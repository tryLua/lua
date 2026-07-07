-- AlterTable
ALTER TABLE "message" ADD COLUMN     "imageUrls" TEXT[] DEFAULT ARRAY[]::TEXT[];
