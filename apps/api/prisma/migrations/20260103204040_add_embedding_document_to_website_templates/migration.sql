-- AlterEnum
ALTER TYPE "ComponentLayout" ADD VALUE 'OTHER';

-- AlterEnum
ALTER TYPE "ComponentStyle" ADD VALUE 'OTHER';

-- AlterTable
ALTER TABLE "components" ADD COLUMN     "designTokens" JSONB,
ADD COLUMN     "structureDescription" TEXT,
ADD COLUMN     "visualDescription" TEXT;
