"""
Native Database Connectivity Test (No external libraries)
Run: python test_db.py
"""
import os
import socket
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

def test_connection():
    print("=" * 50)
    print("NATIVE DATABASE CONNECTIVITY TEST")
    print("=" * 50)

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("❌ DATABASE_URL not found")
        return

    parsed = urlparse(db_url)

    host = parsed.hostname
    port = parsed.port or 5432  # default Postgres

    print(f"Host: {host}")
    print(f"Port: {port}")

    try:
        with socket.create_connection((host, port), timeout=5):
            print("✅ Socket connection successful")
            print("✅ Database server is reachable")

    except Exception as e:
        print("❌ Socket connection failed")
        print(e)

    print("=" * 50)
    print("TEST COMPLETE")
    print("=" * 50)

if __name__ == "__main__":
    test_connection()
