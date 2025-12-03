import asyncio
import json
import queue
import threading
from typing import AsyncGenerator, Dict, Any, Optional, List
from src.agent.core import DeepAgent
from src.database.client import db

async def generate_code(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,  # NEW: Model to use based on user's plan
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Generates code using the DeepAgent, handles persistence, and yields events.
    
    Args:
        prompt: The user's prompt.
        project_id: Optional project ID to associate with.
        user_id: Optional user ID (not fully used yet but good for future).
        conversation_history: Optional history (not fully used yet).
        
    Yields:
        Dict: Event data {"type": str, "data": Any}
    """
    
    # --- Persistence: Initialization ---
    conversation_id = None
    assistant_message_id = None
    
    # Context Loading: Fetch existing files
    existing_files_context = ""
    print(f"🔍 generate_code called with project_id: {project_id}, user_id: {user_id}")
    
    if project_id:
        print(f"✅ project_id provided, will save messages")
        try:
            # Check if project exists
            project = await db.project.find_unique(where={'id': project_id})
            if project:
                # Fetch existing files
                project_files = await db.projectfile.find_many(where={'projectId': project_id})
                if project_files:
                    existing_files_context = "Here are the existing files in the project:\n\n"
                    for f in project_files:
                        existing_files_context += f"--- {f.path} ---\n{f.content}\n\n"
                    
                    # Prepend to prompt or add as system message context
                    # For simplicity, we'll prepend to the prompt for now, 
                    # but ideally this should be a SystemMessage or part of history.
                    # prompt = existing_files_context + "\n\nUser Request: " + prompt
                    # Actually, let's keep the prompt clean and rely on the agent's ability to see history if we passed it.
                    # But since we are stateless here, we MUST pass it.
                    pass 

                conversation = await db.conversation.create(
                    data={
                        'projectId': project_id,
                    }
                )
                conversation_id = conversation.id
                
                await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'user',
                        'content': prompt
                    }
                )
                print(f"💾 Saved User Message: {prompt[:20]}...")
                
                # Create Assistant Message Placeholder
                asst_msg = await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'assistant',
                        'content': '' # Will update later
                    }
                )
                assistant_message_id = asst_msg.id
        except Exception as e:
            print(f"⚠️ DB Persistence Error (Init): {e}")
            # We continue even if DB fails, to at least generate code
    else:
        print(f"⚠️ No project_id provided, messages will NOT be saved!")

    # --- Agent Execution ---
    # Inject existing files into the agent if available
    # We can modify the prompt to include context
    final_prompt = prompt
    if existing_files_context:
        final_prompt = f"{existing_files_context}\n\nUser Request: {prompt}"

    # Initialize agent with model selection based on user's plan
    agent = DeepAgent(model_id=model_id)
    
    full_content = ""
    activity_hashes = set()  # Track activities to prevent duplicates
    
    # Queue for communicating between sync agent thread and async generator
    # REMOVED: Threading logic since run_streaming is now async
    
    try:
        async for event_type, data in agent.run_streaming(final_prompt):
            if event_type == "error":
                yield {"type": "error", "data": {"error": data}}
                break
            
            # Capture content for persistence
            if event_type == "interaction_log" and data:
                model_data = data.get('model', {})
                messages = model_data.get('messages', [])
                model_msg = None
                if messages:
                    model_msg = messages[0]
                    content = ''
                    
                    # Handle dict vs object (LangChain Message)
                    if isinstance(model_msg, dict):
                        content = model_msg.get('content', '')
                    elif hasattr(model_msg, 'content'):
                        content = model_msg.content
                    
                    text_chunk = ""
                    if isinstance(content, str):
                        text_chunk = content
                    elif isinstance(content, list):
                        for part in content:
                            if isinstance(part, dict) and part.get('type') == 'text':
                                text_chunk += part.get('text', '')
                    
                    if text_chunk:
                        print(f"📝 Captured text chunk: {text_chunk[:100]}...")
                        full_content += text_chunk
                    else:
                        print(f"⚠️ No text content in message, only tool calls")
                
                # Check for tool calls to persist files
                # We look for 'tool_calls' in the message
                tool_calls = []
                if model_msg:
                    if isinstance(model_msg, dict):
                        tool_calls = model_msg.get('tool_calls', [])
                    elif hasattr(model_msg, 'tool_calls') and model_msg.tool_calls:
                        tool_calls = model_msg.tool_calls
                    
                    # Fallback for legacy function_call
                    if not tool_calls:
                        if isinstance(model_msg, dict):
                            function_call = model_msg.get('additional_kwargs', {}).get('function_call')
                        elif hasattr(model_msg, 'additional_kwargs'):
                            function_call = model_msg.additional_kwargs.get('function_call')
                        
                        if function_call:
                            # Normalize to tool_call format
                            tool_calls = [{
                                'name': function_call.get('name'),
                                'args': function_call.get('arguments')
                            }]
                
                for tool_call in tool_calls:
                    tool_name = tool_call.get('name')
                    args = tool_call.get('args', {})
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except:
                            pass
                    
                    # Persist Activity
                    if assistant_message_id:
                        activity_type = None
                        activity_content = None
                        
                        if tool_name == 'write_todos':
                            activity_type = 'todo'
                            activity_content = args.get('todos', [])
                        elif tool_name == 'createOrUpdateFiles':
                            activity_type = 'tool_call'
                            files = args.get('files', [])
                            file_paths = [f.get('path') for f in files if f.get('path')]
                            activity_content = {
                                'tool': 'createOrUpdateFiles',
                                'files': file_paths
                            }
                        elif tool_name == 'readFiles':
                            activity_type = 'tool_call'
                            paths = args.get('paths', [])
                            activity_content = {
                                'tool': 'readFiles',
                                'files': paths
                            }
                        
                        # Only save if we haven't already saved this exact activity
                        # We use a hash of (type + content) to detect duplicates
                        if activity_type and activity_content:
                            import hashlib
                            content_hash = hashlib.md5(
                                f"{activity_type}:{json.dumps(activity_content, sort_keys=True)}".encode()
                            ).hexdigest()
                            
                            # Check if we already saved this activity
                            if content_hash not in activity_hashes:
                                activity_hashes.add(content_hash)
                                try:
                                    # Convert to JSON string for Prisma
                                    await db.activity.create(
                                        data={
                                            'messageId': assistant_message_id,
                                            'type': activity_type,
                                            'content': json.dumps(activity_content)  # Serialize to JSON
                                        }
                                    )
                                    print(f"💾 Persisted Activity: {activity_type}")
                                except Exception as e:
                                    print(f"⚠️ Error persisting activity: {e}")

                    if tool_name == 'createOrUpdateFiles':
                        files = args.get('files', [])
                        if project_id and files:
                            # Persist files to DB
                            try:
                                for file in files:
                                    path = file.get('path')
                                    content = file.get('content')
                                    if path and content:
                                        # Upsert file
                                        await db.projectfile.upsert(
                                            where={
                                                'projectId_path': {
                                                    'projectId': project_id,
                                                    'path': path
                                                }
                                            },
                                            data={
                                                'create': {
                                                    'projectId': project_id,
                                                    'path': path,
                                                    'content': content
                                                },
                                                'update': {
                                                    'content': content
                                                }
                                            }
                                        )
                                        print(f"💾 Persisted file: {path}")
                            except Exception as e:
                                print(f"⚠️ Error persisting file: {e}")

            yield {"type": event_type, "data": data}
                    
    except Exception as e:
        yield {"type": "error", "data": {"error": str(e)}}

    # --- Persistence: Finalization ---
    if assistant_message_id:
        try:
            # Estimate tokens (simple char count / 4)
            est_tokens = len(full_content) // 4 + len(prompt) // 4
            
            # If no text content was captured, generate a summary from activities
            if not full_content and assistant_message_id:
                try:
                    activities = await db.activity.find_many(
                        where={'messageId': assistant_message_id}
                    )
                    
                    if activities:
                        summary_parts = []
                        
                        # Count todos
                        todos = [a for a in activities if a.type == 'todo']
                        if todos:
                            summary_parts.append(f"Created {len(todos)} tasks")
                        
                        # Count file operations
                        file_ops = [a for a in activities if a.type == 'tool_call']
                        for op in file_ops:
                            if isinstance(op.content, dict):
                                tool = op.content.get('tool', '')
                                files = op.content.get('files', [])
                                if tool == 'createOrUpdateFiles' and files:
                                    summary_parts.append(f"Created/updated {len(files)} files")
                                elif tool == 'readFiles' and files:
                                    summary_parts.append(f"Read {len(files)} files")
                        
                        if summary_parts:
                            full_content = "✓ " + ", ".join(summary_parts)
                            print(f"📝 Generated summary from activities: {full_content}")
                except Exception as e:
                    print(f"⚠️ Error generating content summary: {e}")
            
            print(f"💾 Saving message content (length: {len(full_content)}): {full_content[:200] if full_content else '(EMPTY)'}...")
            await db.message.update(
                where={'id': assistant_message_id},
                data={'content': full_content}
            )
            
            if conversation_id:
                await db.conversation.update(
                    where={'id': conversation_id},
                    data={'tokensUsed': {'increment': est_tokens}}
                )
                
            if project_id:
                await db.project.update(
                    where={'id': project_id},
                    data={'tokensUsed': {'increment': est_tokens}}
                )
                
        except Exception as e:
            print(f"⚠️ DB Persistence Error (Finalize): {e}")
