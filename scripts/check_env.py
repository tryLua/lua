import os
import sys

def get_env_keys(filepath):
    """Extract keys from a .env or .env.example file."""
    keys = set()
    if not os.path.exists(filepath):
        return keys
    
    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if '=' in line:
                key = line.split('=')[0].strip()
                keys.add(key)
    return keys

def check_directory(directory):
    """Check .env against .env.example in a specific directory."""
    example_path = os.path.join(directory, '.env.example')
    env_path = os.path.join(directory, '.env')
    
    if not os.path.exists(example_path):
        return True, []

    if not os.path.exists(env_path):
        return False, [f"❌ Missing .env file in {directory}"]

    example_keys = get_env_keys(example_path)
    env_keys = get_env_keys(env_path)
    
    missing = example_keys - env_keys
    
    if missing:
        return False, [f"❌ Missing keys in {directory}/.env: {', '.join(sorted(missing))}"]
    
    return True, [f"✅ {directory}/.env is complete"]

def main():
    print("🔐 Auditing Environment Variables...")
    
    all_passed = True
    dirs_to_check = ['apps/api', 'apps/web']
    
    for d in dirs_to_check:
        passed, messages = check_directory(d)
        for msg in messages:
            print(msg)
        if not passed:
            all_passed = False
            
    if not all_passed:
        print("\n⚠️  Environment check failed! Please update your .env files.")
        sys.exit(1)
    else:
        print("✨ Environment check passed.")
        sys.exit(0)

if __name__ == "__main__":
    main()
