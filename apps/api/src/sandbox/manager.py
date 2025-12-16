from e2b_code_interpreter import Sandbox
from src.config.settings import Config
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import logging

logger = logging.getLogger(__name__)

# Load sandbox timeouts from config
SANDBOX_IDLE_TIMEOUT = Config.SANDBOX_IDLE_TIMEOUT  # Time before killing on idle
SANDBOX_MAX_LIFETIME = Config.SANDBOX_MAX_LIFETIME  # Max lifetime before auto-cleanup

class SandboxManager:
    @staticmethod
    def _now_utc() -> datetime:
        """Get current UTC time as timezone-aware datetime."""
        return datetime.now(timezone.utc)
    
    @staticmethod
    def create_sandbox() -> Tuple[Sandbox, datetime]:
        """Create a new E2B sandbox and return it with expiration time."""
        logger.info("🚀 Starting E2B Sandbox...")
        try:
            sandbox = Sandbox.create(Config.TEMPLATE_NAME)
            logger.info(f"✅ Sandbox created. ID: {sandbox.sandbox_id}")
        except Exception as e:
            logger.warning(f"⚠️ Error creating sandbox with template: {e}")
            logger.info("Trying default sandbox...")
            sandbox = Sandbox.create()
        
        sandbox.set_timeout(SANDBOX_MAX_LIFETIME)
        expires_at = SandboxManager._now_utc() + timedelta(seconds=SANDBOX_MAX_LIFETIME)
        logger.info(f"⏱️ Sandbox will expire at: {expires_at} (max lifetime: {SANDBOX_MAX_LIFETIME}s)")
        return sandbox, expires_at
    
    @staticmethod
    def reconnect(sandbox_id: str) -> Optional[Sandbox]:
        """Reconnect to an existing sandbox by ID."""
        logger.info(f"🔄 Reconnecting to sandbox: {sandbox_id}")
        try:
            sandbox = Sandbox.connect(sandbox_id)
            # Extend timeout on reconnect
            sandbox.set_timeout(SANDBOX_MAX_LIFETIME)
            logger.info(f"✅ Successfully reconnected to sandbox: {sandbox_id}")
            return sandbox
        except Exception as e:
            logger.warning(f"❌ Failed to reconnect to sandbox {sandbox_id}: {e}")
            return None
    
    @staticmethod
    def get_or_create_sandbox(
        sandbox_id: Optional[str] = None,
        sandbox_expires_at: Optional[datetime] = None
    ) -> Tuple[Sandbox, datetime, bool]:
        """
        Get existing sandbox or create new one.
        Implements idle timeout: kills sandbox if user left the page.
        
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
            
            # Check if sandbox might still be alive (not idle timeout expired)
            if sandbox_expires_at and sandbox_expires_at > now:
                logger.info(f"✓ Sandbox not expired yet (expires: {sandbox_expires_at}, now: {now})")
                sandbox = SandboxManager.reconnect(sandbox_id)
                if sandbox:
                    # Extend expiration since we reconnected successfully
                    new_expires = now + timedelta(seconds=SANDBOX_IDLE_TIMEOUT)
                    logger.info(f"⏱️ Sandbox idle timeout reset to: {new_expires} ({SANDBOX_IDLE_TIMEOUT}s from now)")
                    return sandbox, new_expires, False
            else:
                # Idle timeout expired, try reconnect anyway in case E2B extended it
                logger.info(f"⏰ Sandbox idle timeout expired, attempting reconnect...")
                sandbox = SandboxManager.reconnect(sandbox_id)
                if sandbox:
                    # User came back - reset idle timer
                    new_expires = now + timedelta(seconds=SANDBOX_IDLE_TIMEOUT)
                    logger.info(f"✅ Sandbox reconnected! Reset idle timeout to: {new_expires}")
                    return sandbox, new_expires, False
                else:
                    # Sandbox is dead, create new one
                    logger.warning(f"❌ Failed to reconnect - creating new sandbox")
        
        # Create new sandbox
        logger.info("📝 Creating new sandbox (no existing or reconnect failed)")
        sandbox, max_expires = SandboxManager.create_sandbox()
        # Return idle timeout (not max lifetime) for DB storage
        idle_expires = now + timedelta(seconds=SANDBOX_IDLE_TIMEOUT)
        logger.info(f"📦 New sandbox will auto-kill if idle for {SANDBOX_IDLE_TIMEOUT}s")
        return sandbox, idle_expires, True

    @staticmethod
    def get_url(sandbox: Sandbox, port: int = 3000):
        return f"https://{sandbox.get_host(port)}"
    
    @staticmethod
    def list_project_files(sandbox: Sandbox, base_path: str = "/home/user") -> list:
        """
        List all user-created files in the sandbox (app, components, lib, etc.)
        Excludes node_modules, .next, and other generated folders.
        
        Returns:
            List of file paths relative to base_path
        """
        try:
            # Get list of files in the project directories
            result = sandbox.commands.run(
                f"find {base_path} -type f \\( -name '*.tsx' -o -name '*.ts' -o -name '*.jsx' -o -name '*.js' -o -name '*.css' -o -name '*.json' -o -name '*.md' \\) "
                f"! -path '*/node_modules/*' ! -path '*/.next/*' ! -path '*/.git/*' ! -path '*/dist/*' 2>/dev/null"
            )
            
            if result.stdout:
                files = [f.strip() for f in result.stdout.strip().split('\n') if f.strip()]
                # Convert to relative paths
                relative_files = []
                for f in files:
                    if f.startswith(base_path + '/'):
                        relative_files.append(f[len(base_path) + 1:])
                    else:
                        relative_files.append(f)
                return relative_files
            return []
        except Exception as e:
            logger.warning(f"Failed to list files in sandbox: {e}")
            return []
    
    @staticmethod
    def read_file(sandbox: Sandbox, path: str) -> Optional[str]:
        """
        Read a file from the sandbox.
        
        Args:
            sandbox: The sandbox instance
            path: Full path to the file (e.g., /home/user/app/page.tsx)
            
        Returns:
            File content as string, or None if failed
        """
        try:
            content = sandbox.files.read(path)
            return content
        except Exception as e:
            logger.warning(f"Failed to read file {path}: {e}")
            return None