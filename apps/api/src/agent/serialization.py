"""
Serialization Helpers

Utilities for converting LangChain/Pydantic objects to JSON-safe formats.
Used during streaming to ensure all data can be sent over SSE.
"""

from typing import Any, Dict, List, Union


def json_safe(obj: Any) -> Any:
    """
    Best-effort conversion to JSON-serializable structures.
    
    Handles:
    - Primitives (str, int, float, bool, None)
    - Collections (dict, list, tuple)
    - LangChain messages (model_dump, dict methods)
    - Pydantic models
    
    Args:
        obj: Object to serialize
        
    Returns:
        JSON-serializable version of obj
    """
    if obj is None:
        return None
    
    if isinstance(obj, (str, int, float, bool)):
        return obj
    
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    
    # LangChain / Pydantic objects
    if hasattr(obj, 'model_dump'):
        return json_safe(obj.model_dump())
    
    if hasattr(obj, 'dict'):
        return json_safe(obj.dict())
    
    # Fallback: convert to string
    return str(obj)


def serialize_tool_calls(tool_calls: Any) -> List[Dict[str, Any]]:
    """
    Serialize tool call objects to JSON-safe dicts.
    
    Normalizes various tool call formats into consistent structure:
    {
        "name": str,
        "args": dict,
        "id": str,
        "type": str
    }
    
    Args:
        tool_calls: List of tool call objects or None
        
    Returns:
        List of serialized tool call dicts
    """
    if not tool_calls:
        return []
    
    safe_calls = []
    for tc in tool_calls:
        safe_tc = json_safe(tc)
        
        # Normalize common shapes
        if isinstance(safe_tc, dict):
            safe_calls.append({
                "name": safe_tc.get("name"),
                "args": safe_tc.get("args"),
                "id": safe_tc.get("id"),
                "type": safe_tc.get("type"),
            })
        else:
            # Unknown format - keep raw
            safe_calls.append({
                "name": None,
                "args": None,
                "id": None,
                "type": None,
                "raw": safe_tc
            })
    
    return safe_calls


def serialize_message(msg: Any) -> Dict[str, Any]:
    """
    Serialize a single LangChain message to JSON-safe dict.
    
    Preserves important metadata:
    - content
    - role
    - tool_calls
    - additional_kwargs
    
    Args:
        msg: LangChain message object
        
    Returns:
        JSON-safe dict representation
    """
    # Try model_dump first (Pydantic v2)
    if hasattr(msg, 'model_dump'):
        dumped = json_safe(msg.model_dump())
        
        # Ensure tool call metadata is preserved
        try:
            dumped["tool_calls"] = serialize_tool_calls(getattr(msg, "tool_calls", None))
        except Exception:
            dumped["tool_calls"] = []
        
        try:
            dumped["additional_kwargs"] = json_safe(getattr(msg, "additional_kwargs", {}) or {})
        except Exception:
            dumped["additional_kwargs"] = {}
        
        return dumped
    
    # Try dict method (Pydantic v1)
    elif hasattr(msg, 'dict'):
        return json_safe(msg.dict())
    
    # Already a dict
    elif isinstance(msg, dict):
        return json_safe(msg)
    
    # Fallback: convert to string
    else:
        return {"content": str(msg)}


def serialize_messages(messages: List[Any]) -> List[Dict[str, Any]]:
    """
    Serialize a list of LangChain messages.
    
    Args:
        messages: List of message objects
        
    Returns:
        List of JSON-safe message dicts
    """
    return [serialize_message(msg) for msg in messages]
