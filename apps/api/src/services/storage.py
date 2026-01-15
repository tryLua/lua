import base64
import json
import logging
import uuid
import os
from pathlib import Path
import hashlib
from typing import Optional, Tuple
from urllib.parse import urlparse, unquote
from datetime import timedelta

from google.cloud import storage
from google.oauth2 import service_account

from src.config.settings import Config

logger = logging.getLogger(__name__)

class StorageService:
    def __init__(self):
        self.bucket_name = Config.GCP_STORAGE_BUCKET
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        try:
            # 1. Get the base64 string from .env
            encoded_creds = os.getenv('GCP_CREDENTIALS_BASE64')
            
            if not encoded_creds:
                # Fallback to Config.GCP_CREDENTIALS_JSON for backward compatibility if needed, 
                # or just return as unconfigured.
                # User asked to REPLACE logic, so we will prioritize this.
                if not Config.GCP_CREDENTIALS_JSON: # Check legacy just in case
                     return 

                # Legacy path fallback (optional, but good for safety)
                logger.info("GCP_CREDENTIALS_BASE64 not found, checking legacy config...")
                creds_value = Config.GCP_CREDENTIALS_JSON.strip()
                if Path(creds_value).is_file():
                     self.client = storage.Client.from_service_account_json(creds_value)
                else:
                     creds_dict = json.loads(creds_value)
                     credentials = service_account.Credentials.from_service_account_info(creds_dict)
                     self.client = storage.Client(credentials=credentials)
                return

            logger.info("🔑 Loading GCP credentials from BASE64 environment variable")
            
            # 2. Decode base64 -> bytes -> string -> json dictionary
            # Fix padding if needed (handling potential copy-paste errors or missing = signs)
            encoded_creds = (encoded_creds or "").strip()

            # .env values are often pasted with quotes and/or line breaks.
            # Normalize by removing surrounding quotes and all whitespace.
            if (encoded_creds.startswith('"') and encoded_creds.endswith('"')) or (
                encoded_creds.startswith("'") and encoded_creds.endswith("'")
            ):
                encoded_creds = encoded_creds[1:-1]
            encoded_creds = "".join(encoded_creds.split())

            # If someone accidentally pasted raw JSON instead of base64, support it.
            if encoded_creds.startswith("{"):
                creds_dict = json.loads(encoded_creds)
                credentials = service_account.Credentials.from_service_account_info(creds_dict)
                self.client = storage.Client(credentials=credentials, project=creds_dict.get('project_id'))
                return

            missing_padding = len(encoded_creds) % 4
            if missing_padding:
                encoded_creds += '=' * (4 - missing_padding)
            
            decoded_bytes = base64.b64decode(encoded_creds)
            
            try:
                decoded_str = decoded_bytes.decode('utf-8')
            except UnicodeDecodeError:
                logger.error("❌ Failed to decode bytes to UTF-8. The Base64 string might be corrupted or truncated.")
                logger.error(f"Base64 length: {len(encoded_creds)}")
                raise ValueError("Invalid Base64 string (not UTF-8)")

            creds_dict = json.loads(decoded_str)
            
            # 3. Create credentials object
            credentials = service_account.Credentials.from_service_account_info(creds_dict)
            
            # 4. Create the authenticated client
            self.client = storage.Client(credentials=credentials, project=creds_dict.get('project_id'))
            
        except Exception as e:
            logger.error(f"Failed to initialize GCP Storage client: {e}")
            self.client = None

    def is_gcp_enabled(self) -> bool:
        return self.client is not None

    def upload_screenshot(self, base64_image: str, folder: str = "captures") -> Tuple[Optional[str], Optional[str]]:
        """
        Uploads a base64 encoded image to GCS.

        Returns (signed_url, blob_name). When storage is disabled or upload fails,
        returns (None, None).
        """
        if not self.is_gcp_enabled():
            logger.warning("GCP Storage not enabled, skipping upload")
            return None, None

        try:
            # Validate input
            if not base64_image or not base64_image.strip():
                logger.warning("Empty base64 image provided, skipping upload")
                return None, None

            # Clean base64 string
            if "base64," in base64_image:
                parts = base64_image.split("base64,")
                if len(parts) < 2 or not parts[1].strip():
                    logger.warning("Malformed base64 image (empty after prefix), skipping upload")
                    return None, None
                base64_image = parts[1]

            # Validate we have actual content
            if not base64_image.strip():
                logger.warning("Empty base64 content after cleaning, skipping upload")
                return None, None

            image_data = base64.b64decode(base64_image)

            # Generate unique filename
            filename = f"{folder}/{uuid.uuid4()}.png"

            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(filename)

            # Debug Identity
            try:
                service_account_email = self.client.get_service_account_email()
                logger.info(f"🔐 Authenticated as GCP Service Account: {service_account_email}")
            except Exception as auth_warning:
                logger.warning(f"Could not verify service account email: {auth_warning}")

            blob.upload_from_string(image_data, content_type="image/png")

            # Generate Signed URL (Authenticated) instead of Public URL
            # Valid for 7 days (max limit for V4 signing)
            url = blob.generate_signed_url(
                version="v4",
                expiration=timedelta(days=7),
                method="GET",
            )

            logger.info(f"Signed URL generated: {url}")
            return url, filename

        except Exception as e:
            logger.error(f"Error uploading screenshot to GCS: {e}")
            return None, None

    def try_extract_storage_key_from_gcs_url(self, url: str) -> Optional[str]:
        """Best-effort extraction of a GCS object name (storage key) from a URL.

        Supports common GCS URL formats:
        - https://storage.googleapis.com/<bucket>/<object>
        - https://<bucket>.storage.googleapis.com/<object>

        Returns None if the URL is not for this service's bucket.
        """
        if not url or not isinstance(url, str):
            return None
        if not self.bucket_name:
            return None

        try:
            parsed = urlparse(url)
        except Exception:
            return None

        host = (parsed.netloc or "").lower()
        path = unquote(parsed.path or "")
        if not host or not path:
            return None

        # https://storage.googleapis.com/<bucket>/<object>
        if host == "storage.googleapis.com":
            prefix = f"/{self.bucket_name}/"
            if path.startswith(prefix):
                storage_key = path[len(prefix):]
                return storage_key or None
            return None

        # https://<bucket>.storage.googleapis.com/<object>
        bucket_host = f"{self.bucket_name}.storage.googleapis.com"
        if host == bucket_host:
            storage_key = path.lstrip("/")
            return storage_key or None

        # Fallback: any host ending with .storage.googleapis.com where bucket matches.
        if host.endswith(".storage.googleapis.com"):
            maybe_bucket = host[: -len(".storage.googleapis.com")]
            if maybe_bucket == self.bucket_name:
                storage_key = path.lstrip("/")
                return storage_key or None

        return None

    def generate_signed_url(
        self,
        storage_key: str,
        *,
        expiration: timedelta = timedelta(days=7),
        method: str = "GET",
    ) -> Optional[str]:
        """Generate a V4 signed URL for a storage key in the configured bucket."""
        if not self.is_gcp_enabled():
            return None
        if not storage_key:
            return None
        if not self.bucket_name:
            return None

        try:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(storage_key)
            return blob.generate_signed_url(
                version="v4",
                expiration=expiration,
                method=method,
            )
        except Exception as e:
            logger.warning(f"Failed to generate signed URL for {storage_key}: {e}")
            return None

    def refresh_gcs_signed_url(
        self,
        url: Optional[str],
        *,
        expiration: timedelta = timedelta(days=7),
    ) -> Optional[str]:
        """If `url` points to an object in our bucket, return a freshly signed URL.

        This fixes DB-stored signed URLs that naturally expire.
        """
        if not url:
            return url
        if not self.is_gcp_enabled():
            return url

        storage_key = self.try_extract_storage_key_from_gcs_url(url)
        if not storage_key:
            return url

        refreshed = self.generate_signed_url(storage_key, expiration=expiration)
        return refreshed or url

    def delete_file(self, blob_name: str) -> bool:
        """
        Deletes a file from GCS bucket.
        """
        if not self.is_gcp_enabled() or not blob_name:
            return False
            
        try:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(blob_name)
            blob.delete()
            logger.info(f"🗑️ Deleted file from GCS: {blob_name}")
            return True
        except Exception as e:
            logger.error(f"❌ Error deleting file {blob_name}: {e}")
            return False

    def upload_bytes(
        self,
        data: bytes,
        *,
        storage_key: str,
        content_type: str,
    ) -> Optional[str]:
        """Upload raw bytes to GCS under the given storage key.

        Returns the storage key on success (not a signed URL).
        """
        if not self.is_gcp_enabled():
            logger.warning("GCP Storage not enabled, skipping upload")
            return None

        try:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(storage_key)
            blob.upload_from_string(data, content_type=content_type)
            return storage_key
        except Exception as e:
            logger.error(f"Error uploading bytes to GCS: {e}")
            return None

    def upload_text(
        self,
        text: str,
        *,
        folder: str,
        extension: str = "html",
        content_type: str = "text/html; charset=utf-8",
    ) -> Tuple[Optional[str], Optional[int], Optional[str]]:
        """Upload text content to GCS.

        Returns (storage_key, size_bytes, sha256_hex).
        """
        if text is None:
            return None, None, None

        data = text.encode("utf-8")
        size_bytes = len(data)
        sha256_hex = hashlib.sha256(data).hexdigest()

        storage_key = f"{folder.rstrip('/')}/{uuid.uuid4()}.{extension.lstrip('.')}"
        uploaded_key = self.upload_bytes(
            data,
            storage_key=storage_key,
            content_type=content_type,
        )
        if not uploaded_key:
            return None, None, None

        return uploaded_key, size_bytes, sha256_hex

    def download_text(self, storage_key: str, *, encoding: str = "utf-8") -> Optional[str]:
        """Download text content from GCS by storage key."""
        if not self.is_gcp_enabled():
            logger.warning("GCP Storage not enabled, cannot download")
            return None

        if not storage_key:
            return None

        try:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(storage_key)
            data = blob.download_as_bytes()
            return data.decode(encoding)
        except Exception as e:
            logger.error(f"Error downloading text from GCS ({storage_key}): {e}")
            return None

# Singleton instance
storage_service = StorageService()
