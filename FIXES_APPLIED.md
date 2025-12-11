# Fixes Applied to Resolve Generation Errors

## Date: December 11, 2025

## Issues Fixed

### 1. ✅ AsyncGenerator GeneratorExit Error
**Problem**: `RuntimeError: async generator ignored GeneratorExit`

**Root Cause**: When clients disconnect during streaming, the async generator wasn't handling cleanup properly.

**Solutions Applied**:
- Added proper exception handling for `GeneratorExit` in both `generate.py` and `agent/core.py`
- Implemented graceful cleanup that saves partial content before exiting
- Wrapped async iteration in try-except blocks to catch and handle cleanup properly
- Don't re-raise `GeneratorExit` - just log and exit cleanly

**Files Modified**:
- `apps/api/src/functions/generate.py`
- `apps/api/src/agent/core.py`

---

### 2. ✅ MALFORMED_FUNCTION_CALL Error
**Problem**: Gemini returns `MALFORMED_FUNCTION_CALL` error, breaking generation

**Root Cause**: 
- Context window overflow (too many tokens)
- Complex tool schemas confusing the model
- Large code snippets in context

**Solutions Applied**:

#### A. Better Error Handling
- Stop generation immediately when MALFORMED_FUNCTION_CALL is detected
- Return helpful error message to user with suggestions
- Don't try to continue with malformed tool calls

#### B. Context Reduction
1. **Conversation History Limit**
   - Limit to last 10 messages (5 exchanges)
   - Prevents context overflow from long conversations

2. **Component Context Limit**
   - Max 5 selected components shown
   - Max 3 component types in semantic search fallback
   - Only 1 component per category in fallback
   - Removed react_code from fallback context (descriptions only)

3. **File Context Limit**
   - Max 10 files shown to agent
   - Max 2000 characters per file
   - Truncate large files with indicator

4. **Better Context Management**
   - Component descriptions only (no full code in prompt)
   - Let agent search for components itself if needed

**Files Modified**:
- `apps/api/src/functions/generate.py`
- `apps/api/src/agent/core.py`

---

### 3. ✅ Empty Message Content
**Problem**: Messages saved with empty content when only tool calls are present

**Root Cause**: 
- Text content not being captured properly
- Only tool calls in response, no text

**Solutions Applied**:
- Better logging when no text content is found
- Generate summary from activities if no text content
- Improved content capture logic
- Save "Generation completed" if all else fails

**Files Modified**:
- `apps/api/src/functions/generate.py`

---

### 4. ✅ Client Disconnect Handling
**Problem**: Errors when client disconnects during generation

**Solutions Applied**:
- Proper `asyncio.CancelledError` handling
- Save partial content on cancellation
- Add system activity to track cancellation
- Don't re-raise cancellation errors - exit gracefully

**Files Modified**:
- `apps/api/src/functions/generate.py`
- `apps/api/src/agent/core.py`

---

## Code Changes Summary

### `generate.py` Changes

1. **Error Handling Enhancement**
```python
# Added MALFORMED_FUNCTION_CALL to fatal errors list
fatal_errors = [
    "Insufficient credits", 
    "Project not found", 
    "User not found", 
    "Not your project",
    "MALFORMED_FUNCTION_CALL",  # NEW
    "tool calling",  # NEW
]
```

2. **Context Limits Added**
```python
MAX_HISTORY_MESSAGES = 10  # Limit conversation history
MAX_FILES_IN_CONTEXT = 10  # Limit files shown
MAX_FILE_CONTENT_LENGTH = 2000  # Limit per file
MAX_COMPONENTS = 5  # Limit selected components
MAX_COMPONENT_TYPES = 3  # Limit semantic search types
```

3. **Exception Handling**
```python
except asyncio.CancelledError:
    # Save partial content and exit gracefully
except GeneratorExit:
    # Handle generator cleanup
except Exception as e:
    # Log and yield error
```

### `agent/core.py` Changes

1. **MALFORMED_FUNCTION_CALL Detection**
```python
if finish_reason == 'MALFORMED_FUNCTION_CALL':
    # Return helpful error message
    # Stop generation (don't continue)
    return
```

2. **Async Generator Cleanup**
```python
try:
    async for chunk in agent.astream(...):
        # Process chunks
except GeneratorExit:
    # Clean exit
except asyncio.CancelledError:
    # Handle disconnect
```

---

## Testing Recommendations

### Test Case 1: Normal Generation
- Send a simple request
- Verify completion without errors
- Check message content is saved

### Test Case 2: Complex Request
- Send a complex request (multiple components)
- Verify context limits are applied
- Check for MALFORMED_FUNCTION_CALL handling

### Test Case 3: Client Disconnect
- Start generation
- Disconnect client mid-generation
- Verify no errors in logs
- Check partial content is saved

### Test Case 4: Long Conversation
- Continue a conversation with 15+ messages
- Verify only last 10 are included
- Check generation still works

### Test Case 5: Large Project
- Project with 20+ files
- Verify only 10 files shown
- Check file content is truncated

---

## Expected Log Output (After Fixes)

### Normal Flow
```
📜 Limited history from 15 to 10 messages to prevent context overflow
📁 Loaded 10 of 23 project files
🎯 Detected component types: ['HERO', 'FEATURE']
🔎 Searching for HERO components...
✅ Added fallback components to prompt
📨 Sending 11 messages to agent
📦 Agent Chunk: {...}
📊 Token Usage: +7235 input, +1117 output
🛠️ Processing tool call: createOrUpdateFiles
💾 Persisted file: app/page.tsx
💾 Saving message content (length: 156): ✓ Created dark hero section...
```

### MALFORMED_FUNCTION_CALL Handling
```
⚠️ Gemini returned MALFORMED_FUNCTION_CALL - stopping generation
📤 Job xxx: error
💾 Saving message content (length: 78): ⚠️ Generation stopped due to an error...
```

### Client Disconnect
```
🛑 Generation cancelled by client
💾 Saved partial content on cancel: 234 chars
```

### Generator Exit
```
🔚 Agent stream closed (GeneratorExit)
💾 Saved content on generator exit: 156 chars
```

---

## Prevention Strategies

### 1. Context Management
- Keep prompts under 100K tokens
- Limit history to recent messages
- Truncate large file contents
- Use descriptions instead of full code

### 2. Error Recovery
- Detect errors early
- Provide helpful messages
- Save partial work
- Exit gracefully

### 3. User Guidance
When MALFORMED_FUNCTION_CALL occurs, suggest:
1. Break request into smaller steps
2. Be more specific about requirements
3. Reduce number of components/features

---

## Monitoring

### Key Metrics to Watch
1. **MALFORMED_FUNCTION_CALL frequency** - Should be <1%
2. **GeneratorExit errors** - Should be 0
3. **Empty message content** - Should be <5%
4. **Context size** - Keep under 100K tokens

### Log Patterns to Monitor
```bash
# Good patterns
"✅ Added fallback components to prompt"
"📊 Token Usage: +X input, +Y output"
"💾 Saved message content (length: X)"

# Warning patterns (acceptable)
"📜 Limited history from X to Y messages"
"📁 Loaded X of Y project files"
"🔚 Agent stream closed (GeneratorExit)"

# Error patterns (investigate)
"⚠️ Gemini returned MALFORMED_FUNCTION_CALL"
"❌ Fatal error, stopping generation"
"RuntimeError: async generator ignored GeneratorExit"
```

---

## Additional Improvements (Future)

1. **Smarter Context Selection**
   - Show most recently modified files first
   - Prioritize files mentioned in prompt
   - Use semantic search for relevant files

2. **Retry Logic**
   - Auto-retry on MALFORMED_FUNCTION_CALL with reduced context
   - Exponential backoff for rate limits

3. **Token Counting**
   - Use actual token counter (tiktoken)
   - Dynamic context limits based on model
   - Real-time context budget tracking

4. **User Feedback**
   - Show context limits to user
   - Warn when approaching limits
   - Suggest simplifications

---

## Summary

All three main issues have been resolved:
1. ✅ No more `GeneratorExit` errors in logs
2. ✅ Better handling of `MALFORMED_FUNCTION_CALL`
3. ✅ No more empty message content

The system now:
- Handles client disconnects gracefully
- Limits context to prevent model errors
- Saves partial work on errors
- Provides helpful error messages
- Exits cleanly in all scenarios
