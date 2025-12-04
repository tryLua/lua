from e2b_code_interpreter import Sandbox
from src.config.settings import Config
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

# Sandbox timeout in seconds (30 minutes)
SANDBOX_TIMEOUT = 1800

class SandboxManager:
    @staticmethod
    def _now_utc() -> datetime:
        """Get current UTC time as timezone-aware datetime."""
        return datetime.now(timezone.utc)
    
    @staticmethod
    def create_sandbox() -> Tuple[Sandbox, datetime]:
        """Create a new E2B sandbox and return it with expiration time."""
        print("Starting E2B Sandbox...")
        try:
            sandbox = Sandbox.create(Config.TEMPLATE_NAME)
            print(f"Sandbox created. ID: {sandbox.sandbox_id}")
        except Exception as e:
            print(f"Error creating sandbox: {e}")
            print("Trying default sandbox...")
            sandbox = Sandbox.create()
        
        sandbox.set_timeout(SANDBOX_TIMEOUT)
        expires_at = SandboxManager._now_utc() + timedelta(seconds=SANDBOX_TIMEOUT)
        return sandbox, expires_at
    
    @staticmethod
    def reconnect(sandbox_id: str) -> Optional[Sandbox]:
        """Reconnect to an existing sandbox by ID."""
        print(f"Reconnecting to sandbox: {sandbox_id}")
        try:
            sandbox = Sandbox.connect(sandbox_id)
            # Extend timeout on reconnect
            sandbox.set_timeout(SANDBOX_TIMEOUT)
            print(f"Successfully reconnected to sandbox: {sandbox_id}")
            return sandbox
        except Exception as e:
            print(f"Failed to reconnect to sandbox {sandbox_id}: {e}")
            return None
    
    @staticmethod
    def get_or_create_sandbox(
        sandbox_id: Optional[str] = None,
        sandbox_expires_at: Optional[datetime] = None
    ) -> Tuple[Sandbox, datetime, bool]:
        """
        Get existing sandbox or create new one.
        
        Returns:
            Tuple of (sandbox, expires_at, is_new)
            is_new is True if a new sandbox was created
        """
        now = SandboxManager._now_utc()
        
        # Try to reconnect if we have a sandbox ID
        if sandbox_id:
            # Make expires_at timezone-aware if it's naive
            if sandbox_expires_at:
                if sandbox_expires_at.tzinfo is None:
                    sandbox_expires_at = sandbox_expires_at.replace(tzinfo=timezone.utc)
            
            # Check if sandbox might still be alive
            if sandbox_expires_at and sandbox_expires_at > now:
                print(f"Sandbox not expired yet (expires: {sandbox_expires_at}, now: {now})")
                sandbox = SandboxManager.reconnect(sandbox_id)
                if sandbox:
                    # Extend expiration since we reconnected successfully
                    new_expires = now + timedelta(seconds=SANDBOX_TIMEOUT)
                    return sandbox, new_expires, False
            else:
                # Try anyway in case it's still alive (E2B might extend timeout)
                print(f"Sandbox may have expired, trying reconnect anyway...")
                sandbox = SandboxManager.reconnect(sandbox_id)
                if sandbox:
                    new_expires = now + timedelta(seconds=SANDBOX_TIMEOUT)
                    return sandbox, new_expires, False
        
        # Create new sandbox
        print("Creating new sandbox (no existing or reconnect failed)")
        sandbox, expires_at = SandboxManager.create_sandbox()
        return sandbox, expires_at, True

    @staticmethod
    def get_url(sandbox: Sandbox, port: int = 3000):
        return f"https://{sandbox.get_host(port)}"