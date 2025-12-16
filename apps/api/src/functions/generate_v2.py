"""
Clean Generate Module - Uses the new agent_streaming library.

This is a CLEAN implementation that replaces the complex generate.py logic.
It uses the modular streaming library for all processing.

Usage:
    from src.functions.generate_v2 import generate_code_v2
    
    async for event in generate_code_v2(prompt, project_id, user_id):
        yield event
"""

import asyncio
from typing import AsyncGenerator, Dict, Any, Optional, List
from datetime import datetime, timedelta, timezone

from langchain_core.messages import HumanMessage, AIMessage

from src.agent.core import DeepAgent
from src.database.client import db
from src.database.redis import redis_client
from src.sandbox.manager import SandboxManager
from src.lib.agent_streaming import StreamProcessor


async def generate_code_v2(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,
    selected_components: Optional[List[Dict[str, Any]]] = None,
    project: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[str, None]:
    """
    Clean code generation using the new streaming library.
    
    Args:
        prompt: User's prompt
        project_id: Optional project ID
        user_id: Optional user ID  
        conversation_history: Optional previous messages
        model_id: Optional model ID for the agent
        selected_components: Optional user's selected library components
        
    Yields:
        SSE-formatted strings for streaming to frontend
    """
    
    # =========================================================================
    # PHASE 1: SETUP & INITIALIZATION
    # =========================================================================
    
    conversation_id = None
    assistant_message_id = None
    existing_sandbox = None
    existing_sandbox_url = None
    
    # =========================================================================
    # PHASE 2: LOAD PROJECT & SANDBOX
    # =========================================================================
    
    if project_id:
        try:
            if not project:
                project_model = await db.project.find_unique(where={'id': project_id})
                if project_model:
                    project = project_model.model_dump()
            
            if project:
                # Try to reuse existing sandbox
                if project.get('sandboxId'):
                    sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
                        sandbox_id=project.get('sandboxId'),
                        sandbox_expires_at=project.get('sandboxExpiresAt')
                    )
                    if not is_new:
                        existing_sandbox = sandbox
                        existing_sandbox_url = project.get('sandboxUrl')
                    else:
                        existing_sandbox = sandbox
                        existing_sandbox_url = SandboxManager.get_url(sandbox)
                        await db.project.update(
                            where={'id': project_id},
                            data={
                                'sandboxId': sandbox.sandbox_id,
                                'sandboxUrl': existing_sandbox_url,
                                'sandboxExpiresAt': expires_at
                            }
                        )
                
                # Get or create conversation
                conversation = await db.conversation.find_first(
                    where={'projectId': project_id},
                    order={'createdAt': 'desc'}
                )
                
                if not conversation:
                    conversation = await db.conversation.create(
                        data={'projectId': project_id}
                    )
                
                conversation_id = conversation.id
                
                # Create user message
                user_message = await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'user',
                        'content': prompt,
                    }
                )
                
                # Create assistant message placeholder
                assistant_message = await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'assistant',
                        'content': '',  # Will be updated later
                    }
                )
                assistant_message_id = assistant_message.id
                
                # Invalidate cache
                if user_id:
                    await redis_client.delete(f"user:{user_id}:projects")
                    
        except Exception:
            pass  # Non-fatal - continue without project context
    
    # =========================================================================
    # PHASE 3: BUILD MESSAGE HISTORY
    # =========================================================================
    
    messages_list = []
    
    # Add conversation history
    if conversation_history:
        for msg in conversation_history:
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if role == 'user':
                messages_list.append(HumanMessage(content=content))
            elif role == 'assistant':
                messages_list.append(AIMessage(content=content))
    
    # Build enhanced prompt
    enhanced_prompt = prompt
    
    # Add selected components context
    if selected_components:
        components_context = "\n\n📚 USER'S SELECTED COMPONENTS:\n"
        for comp in selected_components[:5]:  # Limit to 5
            name = comp.get('name', 'Unnamed')
            code = comp.get('code', '')[:500]  # Truncate
            components_context += f"\n### {name}\n```tsx\n{code}\n```\n"
        enhanced_prompt = components_context + "\n\n" + prompt
    
    # Add current prompt
    messages_list.append(HumanMessage(content=enhanced_prompt))
    
    # =========================================================================
    # PHASE 4: INITIALIZE AGENT & PROCESSOR
    # =========================================================================
    
    agent = DeepAgent(model_id=model_id)
    
    # Create stream processor (this is the new clean library!)
    processor = StreamProcessor(
        db=db,
        project_id=project_id or "",
        message_id=assistant_message_id or "",
        user_id=user_id,
        conversation_id=conversation_id,
        emit_raw_logs=True,  # Include interaction_log for frontend
    )
    
    # =========================================================================
    # PHASE 5: STREAM AGENT OUTPUT
    # =========================================================================
    
    try:
        async for event_type, data in agent.run_streaming(
            messages_list,
            sandbox=existing_sandbox,
            sandbox_url=existing_sandbox_url,
            user_id=user_id,
        ):
            # Handle sandbox URL event specially
            if event_type == "sandbox_url" and project_id:
                sandbox_id = data.get("sandbox_id")
                sandbox_url = data.get("url")
                is_new = data.get("is_new", False)
                
                if sandbox_id and is_new:
                    try:
                        sandbox_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
                        await db.project.update(
                            where={'id': project_id},
                            data={
                                'sandboxId': sandbox_id,
                                'sandboxUrl': sandbox_url,
                                'sandboxExpiresAt': sandbox_expires_at
                            }
                        )
                        if user_id:
                            await redis_client.delete(f"user:{user_id}:projects")
                    except Exception:
                        pass  # Non-fatal
            
            # Process chunk through the library
            sse_events = await processor.process(event_type, data)
            
            # Yield each SSE event
            for event in sse_events:
                yield event.to_sse_string()
        
        # =====================================================================
        # PHASE 6: FINALIZE
        # =====================================================================
        
        # Finalize session
        final_event = await processor.finalize()
        yield final_event.to_sse_string()
        
        # Update assistant message with final content
        if assistant_message_id and processor.full_text:
            try:
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': processor.full_text}
                )
            except Exception:
                pass  # Non-fatal
        
    except GeneratorExit:
        # Clean cancellation
        if assistant_message_id:
            try:
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': processor.full_text or '[Generation cancelled]'}
                )
                
                from src.lib.agent_streaming import persist_activity
                await persist_activity(
                    db=db,
                    message_id=assistant_message_id,
                    activity_type="cancelled",
                    content={"reason": "user_cancelled"}
                )
            except Exception:
                pass  # Non-fatal
    
    except Exception as e:
        # Yield error event
        from src.lib.agent_streaming import format_sse
        yield format_sse("error", {"error": str(e)})


# ============================================================================
# HELPER: Convert to the old format for compatibility
# ============================================================================

async def generate_code(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,
    selected_components: Optional[List[Dict[str, Any]]] = None,
    project: Optional[Dict[str, Any]] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Compatibility wrapper that yields dict events like the old generate.py.
    Use generate_code_v2 for new code.
    """
    import json
    
    async for sse_string in generate_code_v2(
        prompt=prompt,
        project_id=project_id,
        user_id=user_id,
        conversation_history=conversation_history,
        model_id=model_id,
        selected_components=selected_components,
        project=project,
    ):
        # Parse SSE string back to dict
        # SSE format: "event: {type}\ndata: {json}\n\n"
        lines = sse_string.strip().split('\n')
        event_type = "unknown"
        data = {}
        
        for line in lines:
            if line.startswith("event: "):
                event_type = line[7:]
            elif line.startswith("data: "):
                try:
                    data = json.loads(line[6:])
                except:
                    data = {"raw": line[6:]}
        
        yield {"type": event_type, "data": data}
