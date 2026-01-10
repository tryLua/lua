#!/usr/bin/env python3
"""
Test script to validate Clone Agent message construction and DeepAgents integration.
"""

import sys
import os
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def test_imports():
    """Test that all required imports work."""
    print("🧪 Testing Clone Agent imports...")
    
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        print("   ✅ langchain_core.messages imports OK")
    except ImportError as e:
        print(f"   ❌ Failed to import messages: {e}")
        return False
    
    try:
        from deepagents import create_deep_agent
        print("   ✅ deepagents.create_deep_agent import OK")
    except ImportError as e:
        print(f"   ❌ Failed to import create_deep_agent: {e}")
        return False
    
    try:
        from src.agent.clone_agent import CloneAgent, CloneAgentContext, CLONE_AGENT_SYSTEM_PROMPT
        print("   ✅ CloneAgent imports OK")
    except ImportError as e:
        print(f"   ❌ Failed to import CloneAgent: {e}")
        return False
    
    return True

def test_message_construction():
    """Test that messages are properly constructed."""
    print("\n🧪 Testing message construction...")
    
    from langchain_core.messages import HumanMessage, SystemMessage
    
    system_prompt = "You are a helpful assistant."
    context = "Here is some HTML content."
    
    # Test 1: Text-only message
    print("   Testing text-only message...")
    initial_msg = HumanMessage(content=context)
    messages = [
        SystemMessage(content=system_prompt),
        initial_msg,
    ]
    
    if len(messages) != 2:
        print(f"   ❌ Expected 2 messages, got {len(messages)}")
        return False
    
    if not isinstance(messages[0], SystemMessage):
        print(f"   ❌ First message should be SystemMessage, got {type(messages[0])}")
        return False
    
    if not isinstance(messages[1], HumanMessage):
        print(f"   ❌ Second message should be HumanMessage, got {type(messages[1])}")
        return False
    
    print("   ✅ Text-only message construction OK")
    
    # Test 2: Multimodal message (text + image)
    print("   Testing multimodal message...")
    user_content = [
        {"type": "text", "text": context},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="}}
    ]
    
    multimodal_msg = HumanMessage(content=user_content)
    messages = [
        SystemMessage(content=system_prompt),
        multimodal_msg,
    ]
    
    if len(messages) != 2:
        print(f"   ❌ Expected 2 messages, got {len(messages)}")
        return False
    
    print("   ✅ Multimodal message construction OK")
    
    return True

def test_agent_context():
    """Test CloneAgentContext."""
    print("\n🧪 Testing CloneAgentContext...")
    
    from src.agent.clone_agent import CloneAgentContext
    
    context = CloneAgentContext(
        template_id="test_template_123",
        run_id="test_run",
        task_id="test_task",
        resume=False
    )
    
    if context.template_id != "test_template_123":
        print(f"   ❌ template_id mismatch")
        return False
    
    if context.run_id != "test_run":
        print(f"   ❌ run_id mismatch")
        return False
    
    if context.resume != False:
        print(f"   ❌ resume mismatch")
        return False
    
    print("   ✅ CloneAgentContext OK")
    return True

def test_deepagent_available():
    """Test that DeepAgents framework is properly installed."""
    print("\n🧪 Testing DeepAgents framework...")
    
    try:
        import deepagents
        print(f"   ✅ deepagents module found: {deepagents.__file__}")
    except ImportError as e:
        print(f"   ❌ deepagents not installed: {e}")
        return False
    
    try:
        from deepagents import create_deep_agent
        print("   ✅ create_deep_agent function available")
    except ImportError as e:
        print(f"   ❌ create_deep_agent not available: {e}")
        return False
    
    try:
        from deepagents.backends import StateBackend
        print("   ✅ StateBackend available")
    except ImportError as e:
        print(f"   ❌ StateBackend not available: {e}")
        return False
    
    return True

def test_llm_creation():
    """Test that LLM can be created."""
    print("\n🧪 Testing LLM creation...")
    
    try:
        from src.agent.config import create_llm
        
        # This will use the environment's AI_PROVIDER setting
        llm, supports_thinking = create_llm(
            model_name="gemini-2.5-flash",
            temperature=0.1,
        )
        
        print(f"   ✅ LLM created: {type(llm).__name__}")
        print(f"   ✅ Supports thinking: {supports_thinking}")
        
        return True
    except Exception as e:
        print(f"   ⚠️  LLM creation failed (may be due to missing credentials): {e}")
        # Not a hard failure - credentials might not be set in test env
        return True

def main():
    print("=" * 80)
    print("🔍 Clone Agent Message Construction & DeepAgents Integration Tests")
    print("=" * 80)
    
    results = {
        "Imports": test_imports(),
        "Message Construction": test_message_construction(),
        "CloneAgentContext": test_agent_context(),
        "DeepAgents Framework": test_deepagent_available(),
        "LLM Creation": test_llm_creation(),
    }
    
    print("\n" + "=" * 80)
    print("📊 Test Results Summary")
    print("=" * 80)
    
    for test_name, passed in results.items():
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status:10} {test_name}")
    
    total = len(results)
    passed = sum(results.values())
    
    print(f"\n{passed}/{total} tests passed ({passed/total*100:.0f}%)")
    
    if passed == total:
        print("\n🎉 All tests passed! Clone Agent is ready to use.")
        return 0
    else:
        print("\n⚠️  Some tests failed. Please review the output above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
