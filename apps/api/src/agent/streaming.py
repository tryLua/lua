"""
Streaming Helpers

Utilities for processing agent streaming chunks and extracting token usage.
"""

from typing import Dict, Any, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


def extract_token_usage(chunk: Dict[str, Any]) -> Tuple[int, int]:
    """
    Extract token usage from agent chunk.
    
    Handles multiple Gemini token reporting formats:
    - usage_metadata (primary)
    - response_metadata.token_usage
    - response_metadata.usage_metadata
    
    Args:
        chunk: Agent stream chunk dict
        
    Returns:
        Tuple of (input_tokens, output_tokens)
    """
    input_tokens = 0
    output_tokens = 0
    
    if 'model' not in chunk:
        return input_tokens, output_tokens
    
    model_data = chunk.get('model', {})
    # Safely handle potential LangGraph/DeepAgents state primitives
    messages = model_data.get('messages', []) if isinstance(model_data, dict) else getattr(model_data, 'messages', [])
    
    for msg in messages:
        # Check for usage_metadata (Gemini's token tracking)
        if hasattr(msg, 'usage_metadata') and msg.usage_metadata:
            usage = msg.usage_metadata
            
            # Extract tokens - handle both dict and object types
            if isinstance(usage, dict):
                input_tokens += usage.get('input_tokens', 0) or usage.get('prompt_token_count', 0) or usage.get('prompt_tokens', 0) or 0
                output_tokens += usage.get('output_tokens', 0) or usage.get('candidates_token_count', 0) or usage.get('completion_tokens', 0) or 0
            else:
                # Try attribute access (for objects like UsageMetadata)
                input_tokens += getattr(usage, 'input_tokens', 0) or getattr(usage, 'prompt_token_count', 0) or 0
                output_tokens += getattr(usage, 'output_tokens', 0) or getattr(usage, 'candidates_token_count', 0) or 0
                
                # If still 0, try dict-like interface
                if input_tokens == 0 and hasattr(usage, '__getitem__'):
                    try:
                        input_tokens += usage['input_tokens'] or 0
                        output_tokens += usage['output_tokens'] or 0
                    except (KeyError, TypeError, AttributeError):
                        pass
        
        # Also check response_metadata for token counts
        if hasattr(msg, 'response_metadata') and msg.response_metadata:
            resp_meta = msg.response_metadata
            
            # Check token_usage
            if 'token_usage' in resp_meta:
                usage = resp_meta['token_usage']
                input_tokens += usage.get('input_tokens', 0) or usage.get('prompt_tokens', 0) or 0
                output_tokens += usage.get('output_tokens', 0) or usage.get('completion_tokens', 0) or 0
            
            # Check usage_metadata inside response_metadata
            if 'usage_metadata' in resp_meta:
                usage = resp_meta['usage_metadata']
                input_tokens += usage.get('input_tokens', 0) or 0
                output_tokens += usage.get('output_tokens', 0) or 0
    
    if input_tokens > 0 or output_tokens > 0:
        logger.debug(f"Extracted tokens: {input_tokens} input, {output_tokens} output")
    
    return input_tokens, output_tokens


def check_for_malformed_function_call(chunk: Dict[str, Any]) -> Optional[str]:
    """
    Check if chunk contains MALFORMED_FUNCTION_CALL error.
    
    Gemini returns this when tool calling fails, usually due to
    complex requests or context overflow.
    
    Args:
        chunk: Agent stream chunk dict
        
    Returns:
        Error message if malformed call detected, None otherwise
    """
    if 'model' not in chunk:
        return None
    
    model_data = chunk.get('model', {})
    # Safely handle potential LangGraph/DeepAgents state primitives
    messages = model_data.get('messages', []) if isinstance(model_data, dict) else getattr(model_data, 'messages', [])
    
    for msg in messages:
        if hasattr(msg, 'response_metadata') and msg.response_metadata:
            finish_reason = msg.response_metadata.get('finish_reason', '')
            if finish_reason == 'MALFORMED_FUNCTION_CALL':
                logger.warning("Gemini returned MALFORMED_FUNCTION_CALL")
                return "The AI encountered an issue with tool calling. Please try breaking your request into smaller steps."
    
    return None


def should_yield_chunk(chunk: Dict[str, Any]) -> bool:
    """
    Determine if chunk should be yielded to client.
    
    Filters out internal LangGraph chunks that aren't useful
    for streaming (e.g., PatchToolCallsMiddleware).
    
    Args:
        chunk: Agent stream chunk dict
        
    Returns:
        True if chunk should be yielded, False otherwise
    """
    # Only yield chunks with actual model output or tool results
    return 'model' in chunk or 'tools' in chunk
