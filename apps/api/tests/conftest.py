import os
import sys


def pytest_configure() -> None:
    # Ensure `import src...` works when running tests from apps/api
    api_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if api_root not in sys.path:
        sys.path.insert(0, api_root)
