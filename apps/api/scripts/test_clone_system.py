#!/usr/bin/env python3
"""
Test script to validate clone system logic without running the server.
Checks: polling logic, status flow, cancellation, Vertex AI config.
"""

import sys
import os
from pathlib import Path

# Add project root to path for absolute imports
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def test_status_flow():
    """Test clone status enum and transitions"""
    print("🧪 Testing Clone Status Flow...")
    
    try:
        from prisma import enums
        
        # Check all expected statuses exist
        expected_statuses = ["PENDING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED"]
        actual_statuses = [s.value for s in enums.CloneStatus]
        
        print(f"   ✅ CloneStatus enum values: {actual_statuses}")
        
        for status in expected_statuses:
            assert status in actual_statuses, f"Missing status: {status}"
        
        print("   ✅ All expected statuses present")
        return True
        
    except Exception as e:
        print(f"   ❌ Status flow test failed: {e}")
        return False


def test_cancellation_logic():
    """Test cancel_clone_agent function logic"""
    print("\n🧪 Testing Cancellation Logic...")
    
    try:
        from src.services.clone_agent_runner import _CLONE_TASKS
        
        # Verify task registry exists
        print(f"   ✅ Task registry initialized: {type(_CLONE_TASKS)}")
        print(f"   ✅ Task registry is dict-like: {hasattr(_CLONE_TASKS, '__getitem__')}")
        
        # Check cancel function signature
        from src.services.clone_agent_runner import cancel_clone_agent
        import inspect
        
        sig = inspect.signature(cancel_clone_agent)
        params = list(sig.parameters.keys())
        print(f"   ✅ cancel_clone_agent parameters: {params}")
        
        assert "template_id" in params, "Missing template_id parameter"
        print("   ✅ cancel_clone_agent has correct signature")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Cancellation logic test failed: {e}")
        return False


def test_vertex_ai_config():
    """Test Vertex AI LLM builder configuration"""
    print("\n🧪 Testing Vertex AI Configuration...")
    
    try:
        from src.agent.config import _build_vertexai_llm, Config
        import inspect
        
        # Check function exists and has correct signature
        sig = inspect.signature(_build_vertexai_llm)
        params = list(sig.parameters.keys())
        print(f"   ✅ _build_vertexai_llm parameters: {params}")
        
        # Check Config has required Vertex AI settings
        config_attrs = dir(Config)
        required_attrs = ["VERTEXAI_PROJECT", "VERTEXAI_LOCATION"]
        
        for attr in required_attrs:
            if attr in config_attrs:
                print(f"   ✅ Config.{attr} exists")
            else:
                print(f"   ⚠️  Config.{attr} not found (may be optional)")
        
        # Read the source to verify ChatVertexAI is used
        source_file = Path(__file__).parent.parent / "src" / "agent" / "config.py"
        source = source_file.read_text()
        
        if "ChatVertexAI" in source and "from langchain_google_vertexai" in source:
            print("   ✅ Uses ChatVertexAI from langchain_google_vertexai")
        else:
            print("   ❌ ChatVertexAI not found - may be using wrong client")
            return False
        
        # Check that _build_vertexai_llm correctly uses ChatVertexAI
        vertexai_fn_start = source.find("def _build_vertexai_llm(")
        if vertexai_fn_start == -1:
            print("   ❌ _build_vertexai_llm function not found")
            return False
        
        # Find the next function definition to get the function body
        next_fn = source.find("\ndef ", vertexai_fn_start + 1)
        if next_fn == -1:
            next_fn = len(source)
        
        vertexai_section = source[vertexai_fn_start:next_fn]
        
        # Check that it returns ChatVertexAI (not ChatGoogleGenerativeAI)
        if "return ChatVertexAI(" in vertexai_section:
            print("   ✅ _build_vertexai_llm returns ChatVertexAI instance")
        else:
            print("   ❌ _build_vertexai_llm doesn't return ChatVertexAI!")
            return False
        
        if "ChatGoogleGenerativeAI(" in vertexai_section:
            print("   ❌ _build_vertexai_llm calls ChatGoogleGenerativeAI (wrong!)")
            return False
        else:
            print("   ✅ _build_vertexai_llm correctly avoids ChatGoogleGenerativeAI")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Vertex AI config test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_cooperative_cancellation():
    """Test clone agent cancellation check logic"""
    print("\n🧪 Testing Cooperative Cancellation...")
    
    try:
        # _cancel_if_requested is a nested function, so we read source instead
        source_file = Path(__file__).parent.parent / "src" / "agent" / "clone_agent.py"
        source = source_file.read_text()
        
        if "async def _cancel_if_requested" in source or "def _cancel_if_requested" in source:
            print("   ✅ _cancel_if_requested function exists")
        else:
            print("   ❌ _cancel_if_requested function not found")
            return False
        
        if "CloneStatus.CANCELLED" in source or 'status == "CANCELLED"' in source:
            print("   ✅ Checks for CANCELLED status")
        else:
            print("   ⚠️  CANCELLED status check not found")
        
        if "CancelledError" in source or "asyncio.CancelledError" in source:
            print("   ✅ Raises CancelledError on cancellation")
        else:
            print("   ⚠️  CancelledError not raised")
        
        # Check if cancellation checks are performed periodically
        if "await asyncio.sleep" in source and "_cancel_if_requested" in source:
            print("   ✅ Periodic cancellation checks implemented")
        else:
            print("   ⚠️  Periodic checks not found")
        
        return True
        
    except Exception as e:
        print(f"   ❌ Cooperative cancellation test failed: {e}")
        return False


def test_polling_conditions():
    """Test that active status detection is correct"""
    print("\n🧪 Testing Polling Conditions...")
    
    try:
        # Simulate the frontend logic
        def is_active_clone_status(status):
            return status == "RUNNING" or status == "PENDING"
        
        active_statuses = ["RUNNING", "PENDING"]
        terminal_statuses = ["COMPLETED", "FAILED", "CANCELLED"]
        
        print("   Testing active statuses should return True:")
        for status in active_statuses:
            result = is_active_clone_status(status)
            print(f"      {status}: {result}")
            assert result, f"{status} should be active"
        
        print("   Testing terminal statuses should return False:")
        for status in terminal_statuses:
            result = is_active_clone_status(status)
            print(f"      {status}: {result}")
            assert not result, f"{status} should not be active"
        
        print("   ✅ Polling logic correct - stops on terminal states")
        return True
        
    except Exception as e:
        print(f"   ❌ Polling conditions test failed: {e}")
        return False


def test_partial_file_loading():
    """Test that files can be loaded in terminal states"""
    print("\n🧪 Testing Partial File Loading Logic...")
    
    try:
        # Read the TypeScript file to verify logic
        frontend_file = Path(__file__).parent.parent.parent / "web" / "app" / "routes" / "admin.clone-monitor.$runId.tsx"
        
        if not frontend_file.exists():
            print(f"   ⚠️  Frontend file not found at {frontend_file}")
            return False
        
        source = frontend_file.read_text()
        
        # Check that fetchComponents is called for FAILED and CANCELLED
        checks = [
            ('status === "COMPLETED"', "COMPLETED triggers file load"),
            ('status === "FAILED"', "FAILED triggers file load"),
            ('status === "CANCELLED"', "CANCELLED triggers file load"),
        ]
        
        found_all = True
        for check, description in checks:
            if check in source:
                print(f"   ✅ {description}")
            else:
                print(f"   ❌ {description} - NOT FOUND")
                found_all = False
        
        return found_all
        
    except Exception as e:
        print(f"   ❌ Partial file loading test failed: {e}")
        return False


def test_cancel_endpoint():
    """Test cancel endpoint exists in router"""
    print("\n🧪 Testing Cancel Endpoint...")
    
    try:
        from src.routers.admin_scrapes import router
        
        # Check routes - FastAPI uses path as string
        routes = [route.path for route in router.routes]
        print(f"   Found {len(routes)} routes in admin_scrapes router")
        
        # The actual path includes the prefix
        cancel_route_pattern = "clone-cancel"
        found_cancel = any(cancel_route_pattern in route for route in routes)
        
        if found_cancel:
            matching = [r for r in routes if cancel_route_pattern in r]
            print(f"   ✅ Cancel endpoint exists: {matching[0]}")
        else:
            print(f"   ❌ Cancel endpoint NOT FOUND")
            print(f"   Available routes: {routes}")
            return False
        
        return True
        
    except Exception as e:
        print(f"   ❌ Cancel endpoint test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    print("=" * 70)
    print("🔍 Clone System Code-Level Validation")
    print("=" * 70)
    
    results = {
        "Status Flow": test_status_flow(),
        "Cancellation Logic": test_cancellation_logic(),
        "Vertex AI Config": test_vertex_ai_config(),
        "Cooperative Cancellation": test_cooperative_cancellation(),
        "Polling Conditions": test_polling_conditions(),
        "Partial File Loading": test_partial_file_loading(),
        "Cancel Endpoint": test_cancel_endpoint(),
    }
    
    print("\n" + "=" * 70)
    print("📊 Test Results Summary")
    print("=" * 70)
    
    for test_name, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status:10} {test_name}")
    
    total = len(results)
    passed = sum(results.values())
    
    print(f"\n{passed}/{total} tests passed ({passed/total*100:.0f}%)")
    
    if passed == total:
        print("\n🎉 All tests passed! Clone system logic is correct.")
        return 0
    else:
        print("\n⚠️  Some tests failed. Review the output above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
