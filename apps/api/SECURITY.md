# Security Improvements - Production Readiness

This document outlines the security improvements made to the Lua AI Builder API.

## 1. CORS Configuration ✅

**Before:** Wide-open CORS with `allow_origins=["*"]`  
**After:** Environment-based CORS configuration

```python
ALLOWED_ORIGINS = os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:5173,http://localhost:3000"
).split(",")
```

**Environment Variable:** `CORS_ORIGINS`

---

## 2. Authentication Middleware ✅

New middleware in `src/middleware/auth.py` provides:

### Session Verification

- Validates session tokens against the database
- Checks for token expiration
- Supports both Bearer token and cookie-based auth

### Protected Endpoints

All user-specific endpoints now require authentication:

- `/api/user/{user_id}/billing`
- `/api/user/{user_id}/transactions`
- `/api/user/{user_id}/subscription`
- `/api/payments/checkout/*`
- `/api/projects/*`
- `/api/generate`

### Ownership Verification

Users can only access their own resources:

- `require_ownership()` - Verifies user_id matches authenticated user
- `verify_project_ownership()` - Verifies project belongs to user

---

## 3. Rate Limiting ✅

New middleware in `src/middleware/rate_limit.py`:

| Endpoint Pattern           | Limit       |
| -------------------------- | ----------- |
| `/api/generate`            | 10 req/min  |
| `/api/payments/checkout/*` | 5 req/min   |
| Default                    | 100 req/min |

Note: Current implementation uses in-memory storage. For production with multiple instances, use Redis.

---

## 4. Security Headers ✅

New middleware in `src/middleware/security.py` adds:

- `X-Frame-Options: DENY` - Prevents clickjacking
- `X-Content-Type-Options: nosniff` - Prevents MIME sniffing
- `X-XSS-Protection: 1; mode=block` - XSS filter
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy` - Disables unused browser features
- `Content-Security-Policy` - Restricts resource loading

---

## 5. Input Validation ✅

All request models now use Pydantic Field validation:

```python
MAX_PROMPT_LENGTH = 50000
MAX_PROJECT_NAME_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 500

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=MAX_PROMPT_LENGTH)
    # ...
```

---

## 6. Error Handling ✅

Generic error messages to avoid leaking internal details:

```python
# Before
raise HTTPException(status_code=500, detail=str(e))

# After
logger.error(f"Error getting billing info: {e}")
raise HTTPException(status_code=500, detail="Failed to get billing info")
```

---

## 7. Frontend Security ✅

### Dynamic URLs

No more hardcoded localhost URLs:

```typescript
// auth-client.ts
baseURL: typeof window !== "undefined" ? window.location.origin : "";

// auth.ts
trustedOrigins: process.env.TRUSTED_ORIGINS?.split(",") || [];
```

### Credential Handling

All API calls now include `credentials: 'include'` to send session cookies:

```typescript
// api.ts - all authenticated endpoints
const authFetchOptions: RequestInit = {
  credentials: "include",
};
```

### Protected Routes

Frontend routes that require auth now properly send credentials:

- `home.tsx` - project listing and creation
- `editor.tsx` - file loading and preview
- `chat-panel.tsx` - message history and generation

---

## Environment Variables Required

### Backend (`apps/api/.env`)

```env
# CORS allowed origins (comma-separated)
CORS_ORIGINS=http://localhost:5173,https://yourdomain.com

# Dodo Payments
DODO_API_KEY=your_api_key
DODO_WEBHOOK_SECRET=your_webhook_secret
DODO_TEST_MODE=false  # Set to false for production
```

### Frontend (`apps/web/.env`)

```env
# Trusted origins for Better Auth
TRUSTED_ORIGINS=http://localhost:5173,https://yourdomain.com
```

---

## Production Checklist

- [ ] Set `CORS_ORIGINS` to your production domain(s)
- [ ] Set `TRUSTED_ORIGINS` to your production domain(s)
- [ ] Enable HTTPS and uncomment `Strict-Transport-Security` header
- [ ] Set `DODO_TEST_MODE=false` for live payments
- [ ] Configure a proper webhook URL with Dodo Payments
- [ ] Consider using Redis for rate limiting in multi-instance deployments
- [ ] Set up proper logging/monitoring
- [ ] Review and adjust CSP headers for your specific needs

---

## Security Testing

1. **Authentication:** Try accessing protected endpoints without a session
2. **Authorization:** Try accessing another user's resources
3. **Rate Limiting:** Send multiple rapid requests to `/api/generate`
4. **Input Validation:** Send oversized prompts or invalid data
5. **CORS:** Try requests from non-allowed origins
