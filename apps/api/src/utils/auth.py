import jwt
from jwt import PyJWKClient
from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from src.config.settings import Config
import logging
import os

logger = logging.getLogger(__name__)

# Initialize security scheme
security = HTTPBearer()

def get_jwks_url() -> str:
    """
    Construct JWKS URL based on APP_URL.
    Fetches the JSON Web Key Set from the frontend's /api/auth/jwks endpoint.
    """
    app_url = Config.APP_URL.rstrip("/")
    return f"{app_url}/api/auth/jwks"

# Initialize JWK Client with automatic key refresh
# PyJWKClient handles caching of keys internally with automatic refresh
jwks_client = PyJWKClient(
    get_jwks_url(),
    cache_keys=True,
    max_cached_keys=16
)

async def verify_token(credentials: HTTPAuthorizationCredentials = Security(security)) -> dict:
    """
    Verify the Bearer token using JWKS from better-auth.
    
    Returns the decoded token payload (dict) including user info.
    Raises HTTPException 401 if invalid.
    
    The token should be obtained from the frontend's /api/auth/token endpoint.
    """
    token = credentials.credentials
    
    try:
        # Get the signing key from the JWKS endpoint
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        
        # Get expected issuer and audience from environment
        jwt_issuer = os.getenv("JWT_ISSUER", Config.APP_URL.rstrip("/"))
        jwt_audience = os.getenv("JWT_AUDIENCE", Config.APP_URL.rstrip("/"))
        
        # Support both EdDSA (Ed25519) and RS256 algorithms
        algorithms = ["EdDSA", "RS256"]
        
        # Decode and verify the token with full validation
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=algorithms,
            issuer=jwt_issuer,
            audience=jwt_audience,
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_aud": True,
                "verify_iss": True,
            }
        )
        
        logger.debug(f"Token verified for user: {payload.get('sub')}")
        return payload
        
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid token: {e}")
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.DecodeError as e:
        logger.warning(f"Token decode error: {e}")
        raise HTTPException(
            status_code=401,
            detail="Failed to decode token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise HTTPException(
            status_code=401,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        logger.error(f"Token verification failed: {e}")
        raise HTTPException(
            status_code=401,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

def decode_token_from_string(token: str) -> dict:
    """
    Decode and validate a JWT string using the configured JWKS, issuer and audience.
    Raises HTTPException(401) on any validation failure.
    """
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        jwt_issuer = os.getenv("JWT_ISSUER", Config.APP_URL.rstrip("/"))
        jwt_audience = os.getenv("JWT_AUDIENCE", Config.APP_URL.rstrip("/"))
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["EdDSA", "RS256"],
            issuer=jwt_issuer,
            audience=jwt_audience,
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_aud": True,
                "verify_iss": True,
            },
        )
        logger.debug(f"Token verified for user: {payload.get('sub')}")
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("Token has expired")
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid token: {e}")
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    except Exception as e:
        logger.error(f"Token verification failed: {e}")
        raise HTTPException(status_code=401, detail="Could not validate credentials")

def get_token_payload(payload: dict = Depends(verify_token)) -> dict:
    """
    Lightweight helper to inject the verified JWT payload.
    Use in routes with Depends(get_token_payload) when full claims are needed.
    """
    return payload

def get_current_user(payload: dict = Depends(verify_token)) -> dict:
    """
    Helper dependency to return a minimal user object from the token.
    Returns a dict with 'id' and commonly used claims if present.
    """
    user_id = payload.get("sub")
    if not user_id:
        logger.error("Token missing 'sub' claim (user ID)")
        raise HTTPException(status_code=401, detail="Token missing user ID")
    return {
        "id": str(user_id),
        "email": payload.get("email"),
        "name": payload.get("name"),
        "roles": payload.get("roles") or payload.get("role"),
    }

def get_current_user_id(payload: dict = Depends(verify_token)) -> str:
    """
    Helper dependency to extract user ID from the verified token.
    
    Extracts from 'sub' claim which is the standard JWT subject field
    set by better-auth to the user ID.
    """
    user_id = payload.get("sub")
    if not user_id:
        logger.error("Token missing 'sub' claim (user ID)")
        raise HTTPException(status_code=401, detail="Token missing user ID")
    return str(user_id)
