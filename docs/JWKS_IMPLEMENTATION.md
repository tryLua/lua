# JWKS Model Implementation - Action Required

## Problem
Better Auth JWT plugin requires a `jwks` (JSON Web Key Set) model in the database to store JWT signing keys. Without this model, the error occurs:
```
Model jwks does not exist in the database
```

## Solution Applied

### 1. Schema Updated ✅
The Prisma schema has been updated with the JWKS model:

**File:** `apps/web/prisma/schema.prisma`

```prisma
model jwks {
  id             String   @id @default(cuid())
  publicKey      String   @db.Text
  privateKey     String   @db.Text
  algorithm      String   @default("RS256")
  use            String   @default("sig")
  kid            String?  @unique
  createdAt      DateTime @default(now())
  expiresAt      DateTime

  @@map("jwks")
}
```

**What this does:**
- Stores JWT key pairs (public/private keys)
- Supports key rotation with expiration dates
- Each key has a unique ID (`kid`) for identification
- Uses RS256 (RSA with SHA-256) algorithm by default

### 2. Prisma Client Generated ✅
```bash
$ npx prisma generate
✔ Generated Prisma Client (v6.19.0)
```

## Action Required: Database Migration

The database needs to be migrated to create the `jwks` table. Two options:

### Option A: Automatic Migration (Recommended)
When database is accessible, run:
```bash
cd apps/web
npx prisma migrate dev --name add_jwks_model
```

### Option B: Manual SQL
If automatic migration fails, run this SQL:
```sql
CREATE TABLE "jwks" (
    "id" TEXT NOT NULL,
    "publicKey" TEXT NOT NULL,
    "privateKey" TEXT NOT NULL,
    "algorithm" TEXT NOT NULL DEFAULT 'RS256',
    "use" TEXT NOT NULL DEFAULT 'sig',
    "kid" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "expiresAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "jwks_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX "jwks_kid_key" ON "jwks"("kid");
```

## Current Status

- [x] Schema updated with jwks model
- [x] Prisma client generated
- [ ] Database migration applied (pending database availability)
- [ ] Frontend can access JWKS from `/api/auth/jwks`
- [ ] Backend can verify JWT tokens

## Why This Matters

The `jwks` table stores the public/private key pairs that Better Auth uses for:
1. **Signing** JWTs (using private key)
2. **Publishing** public keys via JWKS endpoint at `/api/auth/jwks`
3. **Rotation** - old keys can expire while new ones are active
4. **Verification** - backend fetches public keys to validate tokens

## Testing

Once database is migrated, Better Auth will:
1. Auto-generate RSA key pair on first run
2. Store keys in the `jwks` table
3. Expose keys via `/api/auth/jwks` endpoint
4. Sign all JWT tokens with the stored private key

The error `Model jwks does not exist` will be resolved.

## Files Modified

1. **apps/web/prisma/schema.prisma** - Added jwks model
2. **apps/web/prisma/migrations/add_jwks_model.sql** - SQL migration file
3. Prisma client regenerated

## Next Steps

1. When database becomes available, run migration:
   ```bash
   cd apps/web
   npx prisma migrate deploy
   # or
   npx prisma db push
   ```

2. Verify jwks table exists:
   ```bash
   npx prisma studio
   ```

3. Restart frontend to initialize Better Auth

4. Test JWKS endpoint:
   ```bash
   curl http://localhost:5173/api/auth/jwks
   ```

Should return JSON with keys array containing public key information.
