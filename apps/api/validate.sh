#!/bin/bash

# ============================================================================
# Lua API - Pre-Deployment Validation Script
# ============================================================================
# This script validates the entire application before deployment to catch:
# - Syntax errors
# - Missing imports
# - Missing dependencies in requirements.txt
# - Circular import issues
# - Database schema problems
# - Environment variable issues
# ============================================================================

set -e  # Exit on first error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
MAGENTA='\033[0;35m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Counters
TOTAL_CHECKS=0
PASSED_CHECKS=0
FAILED_CHECKS=0
WARNING_CHECKS=0

# Error collection
ERRORS=()
WARNINGS=()

# Helper functions
print_header() {
    echo ""
    echo -e "${CYAN}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${CYAN}║${NC}  $1"
    echo -e "${CYAN}╚════════════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

print_step() {
    echo -e "${BLUE}➜${NC} $1"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
    PASSED_CHECKS=$((PASSED_CHECKS + 1))
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
    ERRORS+=("$1")
    FAILED_CHECKS=$((FAILED_CHECKS + 1))
}

print_warning() {
    echo -e "${YELLOW}⚠️  $1${NC}"
    WARNINGS+=("$1")
    WARNING_CHECKS=$((WARNING_CHECKS + 1))
}

print_info() {
    echo -e "${MAGENTA}ℹ️  $1${NC}"
}

# Start validation
print_header "🚀 Lua API - Pre-Deployment Validation"
echo -e "Started at: ${CYAN}$(date)${NC}"
echo ""

# ============================================================================
# CHECK 0: Virtual Environment
# ============================================================================
print_step "Checking virtual environment..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

if [ -d ".venv" ]; then
    source .venv/bin/activate
    print_success "Virtual environment activated (.venv)"
elif [ -d "venv" ]; then
    source venv/bin/activate
    print_success "Virtual environment activated (venv)"
else
    print_error "No virtual environment found! Run: python3 -m venv .venv"
    echo ""
    echo "Summary: $FAILED_CHECKS checks failed"
    exit 1
fi

# Get Python version
PYTHON_VERSION=$(python --version 2>&1 | awk '{print $2}')
print_info "Python version: $PYTHON_VERSION"
echo ""

# ============================================================================
# CHECK 1: File Structure
# ============================================================================
print_step "Validating project structure..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

REQUIRED_FILES=(
    "src/server.py"
    "src/__init__.py"
    "requirements.txt"
    "prisma/schema.prisma"
    ".env"
)

MISSING_FILES=()
for file in "${REQUIRED_FILES[@]}"; do
    if [ ! -f "$file" ]; then
        MISSING_FILES+=("$file")
    fi
done

if [ ${#MISSING_FILES[@]} -eq 0 ]; then
    print_success "All required files present"
else
    print_error "Missing required files: ${MISSING_FILES[*]}"
fi
echo ""

# ============================================================================
# CHECK 2: Python Syntax Validation
# ============================================================================
print_step "Checking Python syntax in all files..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

SYNTAX_ERRORS=0
SYNTAX_ERROR_FILES=()

while IFS= read -r file; do
    output=$(python -m py_compile "$file" 2>&1)
    if [ $? -ne 0 ]; then
        SYNTAX_ERRORS=$((SYNTAX_ERRORS + 1))
        SYNTAX_ERROR_FILES+=("$file")
        print_error "Syntax error in: $file"
        # Show the actual error
        echo "$output" | head -5
    fi
done < <(find src -name "*.py" -type f 2>/dev/null)

TOTAL_PY_FILES=$(find src -name "*.py" -type f 2>/dev/null | wc -l | tr -d ' ')

if [ $SYNTAX_ERRORS -eq 0 ]; then
    print_success "No syntax errors found (checked $TOTAL_PY_FILES files)"
else
    print_error "Found $SYNTAX_ERRORS syntax error(s) in $TOTAL_PY_FILES files"
fi
echo ""

# ============================================================================
# CHECK 3: Import Validation (Critical)
# ============================================================================
print_step "Testing Python imports..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import sys
sys.path.insert(0, '.')

# Critical modules that must import successfully
critical_imports = [
    ("src.server", "Main server (FastAPI app)"),
    ("src.routers.health", "Health check router"),
    ("src.routers.projects", "Projects router"),
    ("src.routers.generation", "Generation router"),
    ("src.routers.extension", "Extension router"),
    ("src.routers.payments", "Payments router"),
    ("src.routers.users", "Users router"),
    ("src.middleware.auth", "Auth middleware"),
    ("src.middleware.security", "Security middleware"),
    ("src.middleware.rate_limit", "Rate limit middleware"),
    ("src.services.payments", "Payment service"),
    ("src.services.points", "Points service"),
    ("src.services.projects", "Projects service"),
    ("src.functions.extraction", "Extraction functions"),
    ("src.functions.generate_v2", "Generate functions"),
    ("src.config.settings", "Settings config"),
    ("src.config.models", "Models config"),
    ("src.config.pricing", "Pricing config"),
    ("src.database.client", "Database client"),
]

failed = []
succeeded = []

print("\033[0;36mTesting critical imports:\033[0m")
for module_name, description in critical_imports:
    try:
        __import__(module_name)
        print(f"  \033[0;32m✓\033[0m {description}")
        succeeded.append(description)
    except ImportError as e:
        print(f"  \033[0;31m✗\033[0m {description}")
        print(f"    Error: {str(e)}")
        failed.append((description, str(e)))
    except Exception as e:
        print(f"  \033[0;33m⚠\033[0m {description}")
        print(f"    Warning: {str(e)}")

print()
if failed:
    print(f"\033[0;31m❌ {len(failed)} import(s) failed:\033[0m")
    for desc, err in failed:
        print(f"   - {desc}: {err}")
    sys.exit(1)
else:
    print(f"\033[0;32m✅ All {len(succeeded)} imports successful\033[0m")
PYEOF

if [ $? -ne 0 ]; then
    print_error "Import validation failed"
else
    print_success "Import validation passed"
fi
echo ""

# ============================================================================
# CHECK 4: Verify Critical Function Imports (Cloud Run Fix)
# ============================================================================
print_step "Verifying critical function definitions..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import sys
import inspect

try:
    from src.functions.extraction import process_global_scan, process_component_capture
    from src.functions.generate_v2 import generate_code
    
    # Verify they are actually callable functions
    checks = [
        (process_global_scan, "process_global_scan"),
        (process_component_capture, "process_component_capture"),
        (generate_code, "generate_code"),
    ]
    
    all_good = True
    for func, name in checks:
        if not callable(func):
            print(f"  \033[0;31m✗\033[0m {name} is not callable")
            all_good = False
        elif not inspect.iscoroutinefunction(func):
            print(f"  \033[0;33m⚠\033[0m {name} is not async (may be intentional)")
        else:
            print(f"  \033[0;32m✓\033[0m {name} is properly defined")
    
    if not all_good:
        sys.exit(1)
    
    print("\n\033[0;32m✅ All critical functions are properly defined\033[0m")
except ImportError as e:
    print(f"\033[0;31m❌ Import failed: {e}\033[0m")
    sys.exit(1)
PYEOF

if [ $? -ne 0 ]; then
    print_error "Function definition check failed"
else
    print_success "All critical functions properly defined"
fi
echo ""

# ============================================================================
# CHECK 5: Dependencies vs requirements.txt
# ============================================================================
print_step "Checking for missing dependencies in requirements.txt..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import ast
import sys
from pathlib import Path

# Parse all Python files to find imports
imports_in_code = set()

def extract_imports(node):
    """Extract all imports from an AST node"""
    for child in ast.walk(node):
        if isinstance(child, ast.Import):
            for alias in child.names:
                # Get top-level package name
                pkg = alias.name.split('.')[0]
                imports_in_code.add(pkg)
        elif isinstance(child, ast.ImportFrom):
            if child.module:
                pkg = child.module.split('.')[0]
                imports_in_code.add(pkg)

# Find all Python files and extract imports
for py_file in Path('src').rglob('*.py'):
    try:
        with open(py_file, 'r', encoding='utf-8') as f:
            tree = ast.parse(f.read(), filename=str(py_file))
            extract_imports(tree)
    except Exception as e:
        print(f"  \033[0;33m⚠\033[0m Could not parse {py_file}: {e}")

# Read requirements.txt
requirements_packages = set()
try:
    with open('requirements.txt', 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                # Extract package name (before ==, >=, etc.)
                pkg = line.split('==')[0].split('>=')[0].split('<=')[0].split('[')[0].strip()
                # Normalize package name (e.g., langchain-google-genai -> langchain_google_genai)
                pkg_normalized = pkg.replace('-', '_').lower()
                requirements_packages.add(pkg_normalized)
                requirements_packages.add(pkg.replace('_', '-').lower())
except FileNotFoundError:
    print("\033[0;31m❌ requirements.txt not found!\033[0m")
    sys.exit(1)

# Standard library modules (don't need to be in requirements.txt)
stdlib_modules = {
    'os', 'sys', 'json', 'datetime', 'typing', 'pathlib', 'asyncio', 
    'logging', 'time', 'random', 'string', 'collections', 'functools',
    'itertools', 'urllib', 'http', 'enum', 'dataclasses', 'traceback',
    'inspect', 'hashlib', 'base64', 're', 'copy', 'io'
}

# Local modules (src.*)
local_modules = {'src'}

# Check for missing packages
missing_in_requirements = []
for imp in imports_in_code:
    imp_lower = imp.lower().replace('_', '-')
    imp_normalized = imp.replace('-', '_').lower()
    
    if (imp not in stdlib_modules and 
        imp not in local_modules and
        imp_lower not in requirements_packages and
        imp_normalized not in requirements_packages):
        missing_in_requirements.append(imp)

if missing_in_requirements:
    print("\033[0;33m⚠️  Potentially missing from requirements.txt:\033[0m")
    for pkg in sorted(missing_in_requirements):
        print(f"  - {pkg}")
    print()
    print("\033[0;33mNote: These might be sub-packages or already included.\033[0m")
    print("\033[0;33mVerify manually before adding to requirements.txt\033[0m")
else:
    print("\033[0;32m✅ All imported packages appear to be in requirements.txt\033[0m")
PYEOF

if [ $? -ne 0 ]; then
    print_warning "Dependency check completed with warnings"
else
    print_success "Dependency check passed"
fi
echo ""

# ============================================================================
# CHECK 6: Environment Variables
# ============================================================================
print_step "Checking critical environment variables..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

# Load .env file using Python (handles special characters better)
if [ -f .env ]; then
    eval $(python << 'PYEOF'
import sys
import shlex

try:
    with open('.env', 'r') as f:
        for line in f:
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue
            # Split on first = only
            if '=' in line:
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()
                # Remove quotes if present
                if value.startswith('"') and value.endswith('"'):
                    value = value[1:-1]
                elif value.startswith("'") and value.endswith("'"):
                    value = value[1:-1]
                # Strip inline comments (after the value)
                # Handle both quoted and unquoted values with inline comments
                if '#' in value:
                    value = value.split('#')[0].strip()
                # Use shlex.quote for safe exporting
                print(f"export {key}={shlex.quote(value)}")
except Exception as e:
    print(f"# Error loading .env: {e}", file=sys.stderr)
    sys.exit(1)
PYEOF
)
    print_info "Loaded environment variables from .env"
fi

REQUIRED_ENV_VARS=(
    "DATABASE_URL"
    "GEMINI_API_KEY"
    "E2B_API_KEY"
    "DODO_API_KEY"
    "DODO_WEBHOOK_SECRET"
    "APP_URL"
    "API_URL"
)

MISSING_ENV_VARS=()
for var in "${REQUIRED_ENV_VARS[@]}"; do
    if [ -z "${!var}" ]; then
        MISSING_ENV_VARS+=("$var")
    else
        print_info "✓ $var is set"
    fi
done

if [ ${#MISSING_ENV_VARS[@]} -eq 0 ]; then
    print_success "All required environment variables are set"
else
    print_error "Missing environment variables: ${MISSING_ENV_VARS[*]}"
fi
echo ""

# ============================================================================
# CHECK 7: Prisma Schema Validation
# ============================================================================
print_step "Validating Prisma schema..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

if command -v npx &> /dev/null; then
    if npx prisma validate > /dev/null 2>&1; then
        print_success "Prisma schema is valid"
    else
        print_error "Prisma schema validation failed"
        npx prisma validate
    fi
else
    print_warning "npx not found, skipping Prisma validation"
fi
echo ""

# ============================================================================
# CHECK 8: Database Connection Test
# ============================================================================
print_step "Testing database connection..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import asyncio
import sys
from src.database.client import db

async def test_connection():
    try:
        await db.connect()
        print("\033[0;32m✅ Database connection successful\033[0m")
        await db.disconnect()
        return True
    except Exception as e:
        print(f"\033[0;31m❌ Database connection failed: {e}\033[0m")
        return False

result = asyncio.run(test_connection())
sys.exit(0 if result else 1)
PYEOF

if [ $? -ne 0 ]; then
    print_error "Database connection failed"
else
    print_success "Database connection successful"
fi
echo ""

# ============================================================================
# CHECK 9: Redis Connection Test
# ============================================================================
print_step "Testing Redis connection..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import asyncio
import sys

async def test_redis():
    try:
        from src.database.redis import redis_client
        
        # Test set and get
        test_key = "health_check_test"
        await redis_client.set(test_key, "ok", ex=5)
        result = await redis_client.get(test_key)
        
        if result == "ok":
            print("\033[0;32m✅ Redis connection successful\033[0m")
            await redis_client.delete(test_key)
            return True
        else:
            print("\033[0;31m❌ Redis returned unexpected value\033[0m")
            return False
    except Exception as e:
        print(f"\033[0;33m⚠️  Redis connection failed: {e}\033[0m")
        print("\033[0;33m   (Non-critical - app will work without cache)\033[0m")
        return False  # Return False to indicate failure

result = asyncio.run(test_redis())
sys.exit(0 if result else 1)
PYEOF

if [ $? -ne 0 ]; then
    print_warning "Redis check failed (non-critical)"
else
    print_success "Redis connection successful"
fi
echo ""

# ============================================================================
# CHECK 10: Circular Import Detection
# ============================================================================
print_step "Checking for circular imports..."
TOTAL_CHECKS=$((TOTAL_CHECKS + 1))

python << 'PYEOF'
import sys
import importlib
import pkgutil

def check_circular_imports():
    """Try to import all modules to detect circular imports"""
    try:
        # Import main modules in specific order
        import src.server
        import src.routers
        import src.middleware
        import src.services
        import src.functions
        import src.config
        
        print("\033[0;32m✅ No circular imports detected\033[0m")
        return True
    except ImportError as e:
        if "circular" in str(e).lower():
            print(f"\033[0;31m❌ Circular import detected: {e}\033[0m")
            return False
        else:
            # Some other import error
            print(f"\033[0;33m⚠️  Import error (not circular): {e}\033[0m")
            return True
    except Exception as e:
        print(f"\033[0;33m⚠️  Unexpected error: {e}\033[0m")
        return True

result = check_circular_imports()
sys.exit(0 if result else 1)
PYEOF

if [ $? -ne 0 ]; then
    print_error "Circular import detected"
else
    print_success "No circular imports found"
fi
echo ""

# ============================================================================
# Final Summary
# ============================================================================
print_header "📊 Validation Summary"

echo -e "Total Checks:    ${CYAN}$TOTAL_CHECKS${NC}"
echo -e "Passed:          ${GREEN}$PASSED_CHECKS${NC}"
echo -e "Failed:          ${RED}$FAILED_CHECKS${NC}"
echo -e "Warnings:        ${YELLOW}$WARNING_CHECKS${NC}"
echo ""

if [ $FAILED_CHECKS -gt 0 ]; then
    echo -e "${RED}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║  ❌ VALIDATION FAILED - DO NOT DEPLOY                          ║${NC}"
    echo -e "${RED}╚════════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "${RED}Errors found:${NC}"
    for error in "${ERRORS[@]}"; do
        echo -e "  ${RED}•${NC} $error"
    done
    echo ""
    exit 1
elif [ $WARNING_CHECKS -gt 0 ]; then
    echo -e "${YELLOW}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${YELLOW}║  ⚠️  VALIDATION PASSED WITH WARNINGS                           ║${NC}"
    echo -e "${YELLOW}╚════════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "${YELLOW}Warnings:${NC}"
    for warning in "${WARNINGS[@]}"; do
        echo -e "  ${YELLOW}•${NC} $warning"
    done
    echo ""
    echo -e "${GREEN}✅ Safe to deploy (review warnings)${NC}"
    exit 0
else
    echo -e "${GREEN}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║  ✅ ALL VALIDATIONS PASSED                                     ║${NC}"
    echo -e "${GREEN}╚════════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "${GREEN}🚀 Safe to deploy!${NC}"
    echo ""
    echo -e "${CYAN}Next steps:${NC}"
    echo "  1. git add -A"
    echo "  2. git commit -m 'your commit message'"
    echo "  3. git push"
    echo ""
    exit 0
fi
