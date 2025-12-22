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

from src.agent.core import DeepAgentWrapper as DeepAgent
from src.database.client import db
from src.database.redis import redis_client
from src.database.checkpointer import get_checkpointer, get_thread_id
from src.sandbox.manager import SandboxManager


async def generate_code_v2(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,
    selected_components: Optional[List[Dict[str, Any]]] = None,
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
            project = await db.project.find_unique(where={'id': project_id})
            
            if project:
                # Try to reuse existing sandbox
                if project.sandboxId:
                    sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
                        sandbox_id=project.sandboxId,
                        sandbox_expires_at=project.sandboxExpiresAt
                    )
                    if not is_new:
                        existing_sandbox = sandbox
                        existing_sandbox_url = project.sandboxUrl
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
                        await redis_client.delete(f"proj:{project_id}:project")
                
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
                
                # Send tracking IDs for file sync
                from src.lib.agent_streaming import format_sse
                yield format_sse("tracking", {
                    "project_id": project_id,
                    "conversation_id": conversation_id,
                    "user_message_id": user_message.id,
                    "assistant_message_id": assistant_message_id
                })
                
                # Invalidate caches
                if user_id:
                    await redis_client.delete(f"user:{user_id}:projects")
                # Invalidate messages cache for this project (all pagination variants)
                await redis_client.delete_pattern(f"proj:{project_id}:msgs:*")
                    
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
    # PHASE 4: INITIALIZE AGENT WITH LANGGRAPH CHECKPOINTER
    # =========================================================================
    
    # Get LangGraph checkpointer for automatic state persistence
    checkpointer = await get_checkpointer()
    
    # Create agent with checkpointer (automatic persistence!)
    agent = DeepAgent(model_id=model_id, checkpointer=checkpointer)
    
    # Generate thread_id for checkpoint versioning
    thread_id = None
    if project_id and conversation_id and assistant_message_id:
        thread_id = get_thread_id(project_id, conversation_id, assistant_message_id)
    
    # Track full text for final message update
    full_text_chunks = []
    
    # =========================================================================
    # PHASE 5: STREAM AGENT OUTPUT (with automatic checkpointing!)
    # =========================================================================
    
    try:
        # Configure agent with thread_id for automatic checkpoint versioning
        config = {}
        if thread_id:
            config["configurable"] = {"thread_id": thread_id}
        
        async for event_type, data in agent.run_streaming(
            messages_list,
            sandbox=existing_sandbox,
            sandbox_url=existing_sandbox_url,
            user_id=user_id,
            config=config  # LangGraph automatically saves checkpoints!
        ):
            # Extract text content from agent messages
            if event_type == "interaction_log":
                model_data = data.get("model", {})
                if "messages" in model_data:
                    messages = model_data["messages"]
                    # Get the last assistant message content
                    if isinstance(messages, list):
                        for msg in reversed(messages):
                            if isinstance(msg, dict) and msg.get("type") == "ai":
                                content = msg.get("content")
                                if content:
                                    # Handle both string and list (multimodal) content
                                    if isinstance(content, str):
                                        full_text_chunks = [content]
                                    elif isinstance(content, list):
                                        # Extract text from list of content blocks
                                        text_parts = []
                                        for block in content:
                                            if isinstance(block, dict):
                                                if block.get("type") == "text":
                                                    text_parts.append(block.get("text", ""))
                                            elif isinstance(block, str):
                                                text_parts.append(block)
                                        full_text_chunks = text_parts if text_parts else []
                                break
            
            # Handle sandbox URL event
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
                        await redis_client.delete(f"proj:{project_id}:project")
                        if user_id:
                            await redis_client.delete(f"user:{user_id}:projects")
                    except Exception:
                        pass  # Non-fatal
            
            # Format and yield SSE event
            from src.lib.agent_streaming import format_sse
            yield format_sse(event_type, data)
        
        # =====================================================================
        # PHASE 6: FINALIZE
        # =====================================================================
        
        # Send completion event
        from src.lib.agent_streaming import format_sse
        yield format_sse("complete", {"status": "success"})
        
        # Update assistant message with final content
        full_text = "".join(full_text_chunks)
        if assistant_message_id and full_text:
            try:
                # Strip task_summary tags before saving to database
                import re

                # If the model outputs only <task_summary>, stripping would produce an empty message.
                # Prefer extracting the inner summary in that case so the user sees something durable.
                task_summary_match = re.search(
                    r"<task_summary>([\s\S]*?)</task_summary>",
                    full_text,
                    flags=re.IGNORECASE,
                )
                without_task_summary = re.sub(
                    r"<task_summary>[\s\S]*?</task_summary>",
                    "",
                    full_text,
                    flags=re.IGNORECASE,
                ).strip()

                if without_task_summary:
                    clean_text = without_task_summary
                elif task_summary_match and task_summary_match.group(1).strip():
                    clean_text = task_summary_match.group(1).strip()
                else:
                    clean_text = full_text.strip()
                
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': clean_text}
                )
                # Invalidate messages cache after content update
                if project_id:
                    await redis_client.delete_pattern(f"proj:{project_id}:msgs:*")
            except Exception:
                pass  # Non-fatal
        
    except GeneratorExit:
        # Clean cancellation
        full_text = "".join(full_text_chunks)
        if assistant_message_id:
            try:
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': full_text or '[Generation cancelled]'}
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
