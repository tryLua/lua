"""
Database Connection Test Script
Uses only Python built-in libraries (socket, ssl) to test connectivity.
"""

import os
import socket
import ssl
from urllib.parse import urlparse

# Try to load .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✓ Loaded .env file")
except ImportError:
    print("⚠ python-dotenv not installed, reading from environment only")

# Get DATABASE_URL
DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    print("✗ DATABASE_URL not found in environment variables")
    exit(1)

# Parse the URL
parsed = urlparse(DATABASE_URL)
host = parsed.hostname
port = parsed.port or 5432
database = parsed.path[1:] if parsed.path else "postgres"
user = parsed.username
password = parsed.password

print(f"\n📊 Connection Details:")
print(f"   Host: {host}")
print(f"   Port: {port}")
print(f"   Database: {database}")
print(f"   User: {user}")
print(f"   Password: {'*' * len(password) if password else 'Not set'}")

# Step 1: Test basic TCP connectivity
print(f"\n🔌 Step 1: Testing TCP connectivity to {host}:{port}...")
try:
    sock = socket.create_connection((host, port), timeout=10)
    print(f"   ✓ TCP connection successful!")
    sock.close()
except socket.timeout:
    print(f"   ✗ Connection timed out - host may be unreachable")
    exit(1)
except socket.gaierror as e:
    print(f"   ✗ DNS resolution failed: {e}")
    exit(1)
except Exception as e:
    print(f"   ✗ TCP connection failed: {e}")
    exit(1)

# Step 2: Test SSL/TLS connection
print(f"\n🔒 Step 2: Testing SSL/TLS connection...")
try:
    context = ssl.create_default_context()
    sock = socket.create_connection((host, port), timeout=10)
    ssl_sock = context.wrap_socket(sock, server_hostname=host)
    print(f"   ✓ SSL handshake successful!")
    print(f"   SSL version: {ssl_sock.version()}")
    ssl_sock.close()
except ssl.SSLError as e:
    print(f"   ⚠ SSL error (may still work): {e}")
except Exception as e:
    print(f"   ⚠ SSL test issue: {e}")

# Step 3: Attempt PostgreSQL protocol handshake
print(f"\n🐘 Step 3: Testing PostgreSQL protocol...")
try:
    sock = socket.create_connection((host, port), timeout=10)
    context = ssl.create_default_context()
    ssl_sock = context.wrap_socket(sock, server_hostname=host)
    
    # Build PostgreSQL startup message
    # Format: Length (4 bytes) + Protocol version (4 bytes) + params (null-terminated strings)
    params = f"user\x00{user}\x00database\x00{database}\x00\x00"
    protocol_version = (3 << 16) | 0  # Version 3.0
    msg_len = 4 + 4 + len(params)
    
    startup_msg = msg_len.to_bytes(4, 'big') + protocol_version.to_bytes(4, 'big') + params.encode('utf-8')
    ssl_sock.send(startup_msg)
    
    # Read response
    response = ssl_sock.recv(1024)
    
    if response:
        msg_type = chr(response[0])
        
        if msg_type == 'R':  # Authentication request
            print(f"   ✓ PostgreSQL server responded!")
            print(f"   Server is requesting authentication (expected)")
            print(f"\n✅ Network connectivity to database is WORKING")
            print(f"   If Prisma still fails, check:")
            print(f"   - Password is correct")
            print(f"   - Supabase project is not paused")
            print(f"   - User/tenant exists in the database")
        elif msg_type == 'E':  # Error
            # Parse error message
            error_data = response[5:].decode('utf-8', errors='ignore')
            print(f"   ✗ Server returned error:")
            # Extract readable parts from error
            parts = error_data.split('\x00')
            for part in parts:
                if part.startswith('M'):  # Message
                    print(f"      {part[1:]}")
                elif part.startswith('D'):  # Detail
                    print(f"      Detail: {part[1:]}")
        else:
            print(f"   ? Received unexpected response type: {msg_type}")
            print(f"   Raw (first 50 bytes): {response[:50]}")
    else:
        print(f"   ✗ No response from server")
    
    ssl_sock.close()
    
except Exception as e:
    print(f"   ✗ PostgreSQL protocol test failed: {e}")
    print(f"\n💡 This might indicate:")
    print(f"   - The credentials are incorrect")
    print(f"   - The database/tenant doesn't exist")
    print(f"   - The Supabase project is paused")
