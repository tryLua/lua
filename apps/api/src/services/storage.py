import base64
import json
import logging
import uuid
import os
from pathlib import Path
from typing import Optional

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
            encoded_creds = encoded_creds.strip()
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

    def upload_screenshot(self, base64_image: str, folder: str = "captures") -> Optional[str]:
        """
        Uploads a base64 encoded image to GCS and returns the public URL.
        """
        if not self.is_gcp_enabled():
            logger.warning("GCP Storage not enabled, skipping upload")
            return None

        try:
            # Validate input
            if not base64_image or not base64_image.strip():
                logger.warning("Empty base64 image provided, skipping upload")
                return None
            
            # Clean base64 string
            if "base64," in base64_image:
                parts = base64_image.split("base64,")
                if len(parts) < 2 or not parts[1].strip():
                    logger.warning("Malformed base64 image (empty after prefix), skipping upload")
                    return None
                base64_image = parts[1]
            
            # Validate we have actual content
            if not base64_image.strip():
                logger.warning("Empty base64 content after cleaning, skipping upload")
                return None
            
            image_data = base64.b64decode(base64_image)
            
            # Generate unique filename
            filename = f"{folder}/{uuid.uuid4()}.png"
            
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(filename)
            
            # Debug Identity
            try:
                service_account_email = self.client.get_service_account_email()
                logger.info(f"🔐 Authenticated as GCP Service Account: {service_account_email}")
                
                # Check if we are anonymous (unlikely if get_service_account_email worked, but let's be safe)
                if not service_account_email or service_account_email == "default":
                     # In some envs, it might not return email easily, but if we have client we are good.
                     pass
            except Exception as auth_warning:
                logger.warning(f"Could not verify service account email: {auth_warning}")

            blob.upload_from_string(image_data, content_type="image/png")
            
            # Generate Signed URL (Authenticated) instead of Public URL
            # Valid for 7 days (max limit for V4 signing)
            from datetime import timedelta
            
            url = blob.generate_signed_url(
                version="v4",
                expiration=timedelta(days=7),
                method="GET"
            )
            
            logger.info(f"Signed URL generated: {url}")
            return url, filename

        except Exception as e:
            logger.error(f"Error uploading screenshot to GCS: {e}")
            return None, None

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

# Singleton instance
storage_service = StorageService()
