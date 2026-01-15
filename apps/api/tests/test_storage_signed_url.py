import unittest

import importlib.util
from pathlib import Path


def _load_storage_service_class():
    storage_path = Path(__file__).resolve().parents[1] / "src" / "services" / "storage.py"
    spec = importlib.util.spec_from_file_location("_storage_module", storage_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load module spec for {storage_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.StorageService


_storage_import_error = None
try:
    StorageService = _load_storage_service_class()
except ModuleNotFoundError as e:
    StorageService = None
    _storage_import_error = e


class TestStorageServiceSignedUrlHelpers(unittest.TestCase):
    def setUp(self):
        if StorageService is None:
            self.skipTest(f"StorageService dependencies not installed: {_storage_import_error}")
        # Instantiating StorageService will try to init a client, but it should be safe
        # in tests (it will just be disabled without credentials).
        self.storage = StorageService()
        self.storage.bucket_name = "my-bucket"

    def test_extract_storage_key_storage_googleapis(self):
        url = (
            "https://storage.googleapis.com/my-bucket/captures/abc.png"
            "?X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Signature=deadbeef"
        )
        self.assertEqual(
            self.storage.try_extract_storage_key_from_gcs_url(url),
            "captures/abc.png",
        )

    def test_extract_storage_key_bucket_dot_storage_googleapis(self):
        url = "https://my-bucket.storage.googleapis.com/captures/abc.png?X-Goog-Signature=deadbeef"
        self.assertEqual(
            self.storage.try_extract_storage_key_from_gcs_url(url),
            "captures/abc.png",
        )

    def test_extract_storage_key_url_decoding(self):
        url = "https://storage.googleapis.com/my-bucket/captures/my%20file.png"
        self.assertEqual(
            self.storage.try_extract_storage_key_from_gcs_url(url),
            "captures/my file.png",
        )

    def test_extract_storage_key_wrong_bucket(self):
        url = "https://storage.googleapis.com/other-bucket/captures/abc.png"
        self.assertIsNone(self.storage.try_extract_storage_key_from_gcs_url(url))


if __name__ == "__main__":
    unittest.main()
