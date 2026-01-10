#!/usr/bin/env python3
"""
Test script to verify Langfuse integration with DeepAgent.

This script tests that:
1. Langfuse client initializes correctly
2. The CallbackHandler works with LangChain
3. Traces are being sent to Langfuse

Usage:
    cd apps/api
    python scripts/test_langfuse_deepagent.py
"""

import os
import sys
from pathlib import Path

# Add the src directory to the path so we can import modules
api_dir = Path(__file__).parent.parent
src_dir = api_dir / "src"
sys.path.insert(0, str(api_dir))
sys.path.insert(0, str(src_dir))

from dotenv import load_dotenv
load_dotenv()


def test_langfuse_credentials():
    """Test that Langfuse credentials are set."""
    print("\n" + "=" * 60)
    print("🔑 Testing Langfuse Credentials")
    print("=" * 60)
    
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY")
    base_url = os.getenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")
    
    if not public_key:
        print("❌ LANGFUSE_PUBLIC_KEY is not set")
        return False
    if not secret_key:
        print("❌ LANGFUSE_SECRET_KEY is not set")
        return False
    
    print(f"✅ LANGFUSE_PUBLIC_KEY: {public_key[:10]}...")
    print(f"✅ LANGFUSE_SECRET_KEY: {secret_key[:10]}...")
    print(f"✅ LANGFUSE_BASE_URL: {base_url}")
    return True


def test_langfuse_client():
    """Test Langfuse client initialization and auth."""
    print("\n" + "=" * 60)
    print("🔌 Testing Langfuse Client Connection")
    print("=" * 60)
    
    try:
        from langfuse import Langfuse, get_client
        
        # Initialize Langfuse client
        langfuse = Langfuse()
        
        # Check authentication
        if langfuse.auth_check():
            print("✅ Langfuse client authenticated successfully!")
            return True
        else:
            print("❌ Langfuse authentication failed")
            return False
            
    except Exception as e:
        print(f"❌ Langfuse client error: {e}")
        return False


def test_langfuse_callback_handler():
    """Test the LangChain CallbackHandler."""
    print("\n" + "=" * 60)
    print("📡 Testing Langfuse CallbackHandler")
    print("=" * 60)
    
    try:
        from langfuse.langchain import CallbackHandler
        
        handler = CallbackHandler()
        print(f"✅ CallbackHandler created: {type(handler).__name__}")
        return handler
        
    except Exception as e:
        print(f"❌ CallbackHandler error: {e}")
        return None


def test_simple_langchain_trace(handler):
    """Test a simple LangChain call with Langfuse tracing."""
    print("\n" + "=" * 60)
    print("🧪 Testing Simple LangChain Trace")
    print("=" * 60)
    
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        from langchain_core.messages import HumanMessage
        
        # Check for Gemini API key
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("⚠️ GEMINI_API_KEY not set - skipping LLM test")
            return True
        
        # Create a simple LLM
        llm = ChatGoogleGenerativeAI(
            model="gemini-2.0-flash",
            google_api_key=api_key,
            temperature=0.1,
        )
        
        # Invoke with Langfuse callback
        print("📤 Sending test message to LLM...")
        response = llm.invoke(
            [HumanMessage(content="Say 'Langfuse test successful' and nothing else.")],
            config={"callbacks": [handler]}
        )
        
        print(f"📥 Response: {response.content}")
        print("✅ LangChain trace sent to Langfuse!")
        return True
        
    except Exception as e:
        print(f"❌ LangChain trace error: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_deepagent_setup():
    """Test that the DeepAgent Langfuse setup works."""
    print("\n" + "=" * 60)
    print("🤖 Testing DeepAgent Langfuse Setup")
    print("=" * 60)
    
    try:
        from src.agent.config import setup_langfuse_tracing
        
        handler = setup_langfuse_tracing()
        
        if handler:
            print(f"✅ DeepAgent Langfuse handler created: {type(handler).__name__}")
            return handler
        else:
            print("❌ DeepAgent setup_langfuse_tracing() returned None")
            return None
            
    except Exception as e:
        print(f"❌ DeepAgent setup error: {e}")
        import traceback
        traceback.print_exc()
        return None


def test_flush_traces():
    """Flush all pending traces to Langfuse."""
    print("\n" + "=" * 60)
    print("💾 Flushing Traces to Langfuse")
    print("=" * 60)
    
    try:
        from langfuse import get_client
        
        langfuse = get_client()
        langfuse.flush()
        print("✅ Traces flushed successfully!")
        print("\n🔗 Check your traces at: https://cloud.langfuse.com")
        return True
        
    except Exception as e:
        print(f"❌ Flush error: {e}")
        return False


def main():
    """Run all Langfuse tests."""
    print("\n" + "=" * 60)
    print("🧪 LANGFUSE + DEEPAGENT INTEGRATION TEST")
    print("=" * 60)
    
    results = []
    
    # Test 1: Credentials
    results.append(("Credentials", test_langfuse_credentials()))
    
    if not results[-1][1]:
        print("\n❌ Cannot continue without credentials")
        return 1
    
    # Test 2: Client connection
    results.append(("Client Connection", test_langfuse_client()))
    
    # Test 3: CallbackHandler
    handler = test_langfuse_callback_handler()
    results.append(("CallbackHandler", handler is not None))
    
    # Test 4: DeepAgent setup
    deepagent_handler = test_deepagent_setup()
    results.append(("DeepAgent Setup", deepagent_handler is not None))
    
    # Test 5: Simple trace (uses the handler we prefer)
    test_handler = deepagent_handler or handler
    if test_handler:
        results.append(("LangChain Trace", test_simple_langchain_trace(test_handler)))
    
    # Test 6: Flush
    results.append(("Flush Traces", test_flush_traces()))
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 TEST RESULTS SUMMARY")
    print("=" * 60)
    
    all_passed = True
    for name, passed in results:
        status = "✅" if passed else "❌"
        print(f"  {status} {name}")
        if not passed:
            all_passed = False
    
    print("=" * 60)
    
    if all_passed:
        print("🎉 All tests passed! Langfuse integration is working.")
        return 0
    else:
        print("⚠️ Some tests failed. Check the output above.")
        return 1


if __name__ == "__main__":
    exit(main())
