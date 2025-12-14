import asyncio
import json
import queue
import threading
from typing import AsyncGenerator, Dict, Any, Optional, List
from datetime import datetime, timedelta, timezone
from langchain_core.messages import HumanMessage, AIMessage
from src.agent.core import DeepAgent
from src.database.client import db, connect_db
from src.database.redis import redis_client
from src.sandbox.manager import SandboxManager
from src.streaming_core.extract import (
    ensure_serialized_model_messages,
    extract_text_from_model_messages,
    extract_tool_calls_from_model_messages,
    normalize_todo_items,
)
from src.streaming_core.persist import (
    upsert_activity_by_hash,
    upsert_internal_file_op_activity,
    upsert_latest_todos_activity,
    upsert_project_files,
)

async def generate_code(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,  # NEW: Model to use based on user's plan
    selected_components: Optional[List[Dict[str, Any]]] = None,  # NEW: User's selected library components
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Generates code using the DeepAgent, handles persistence, and yields events.
    
    Args:
        prompt: The user's prompt.
        project_id: Optional project ID to associate with.
        user_id: Optional user ID (not fully used yet but good for future).
        conversation_history: Optional history (not fully used yet).
        selected_components: Optional list of user's selected library components.
        
    Yields:
        Dict: Event data {"type": str, "data": Any}
    """
    
    # --- Persistence: Initialization ---
    conversation_id = None
    assistant_message_id = None

    # Make persistence reliable: ensure Prisma client is connected in this process.
    # Jobs can run in contexts where the startup hook didn't connect the global client.
    await connect_db()
    
    # Sandbox persistence
    existing_sandbox = None
    existing_sandbox_url = None

    # Context Loading: Fetch existing files
    existing_files_context = ""
    existing_sandbox = None
    existing_sandbox_url = None
    sandbox_creation_task = None  # For deferred sandbox creation
    print(f"🔍 generate_code called with project_id: {project_id}, user_id: {user_id}")
    
    if project_id:
        print(f"✅ project_id provided, will save messages")
        try:
            # Check if project exists
            project = await db.project.find_unique(where={'id': project_id})
            if project:
                # Try to reuse existing sandbox
                if project.sandboxId:
                    print(f"🔌 Project has existing sandbox: {project.sandboxId}")
                    sandbox, expires_at, is_new = SandboxManager.get_or_create_sandbox(
                        sandbox_id=project.sandboxId,
                        sandbox_expires_at=project.sandboxExpiresAt
                    )
                    if not is_new:
                        existing_sandbox = sandbox
                        existing_sandbox_url = project.sandboxUrl
                        print(f"♻️ Successfully reconnected to existing sandbox!")
                    else:
                        # New sandbox was created, update project
                        print(f"🆕 Created new sandbox (reconnect failed)")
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
                        # Invalidate project list cache
                        if project.userId:
                            await redis_client.delete(f"user:{project.userId}:projects")
                else:
                    # OPTIMIZATION: Defer sandbox creation - start it in background
                    # This way it initializes while we're preparing messages
                    print("⏰ Deferring sandbox creation (will start in background)")
                    async def create_new_sandbox():
                        """Background task to create sandbox"""
                        sandbox, expires_at = SandboxManager.create_sandbox()
                        return sandbox, expires_at
                    
                    sandbox_creation_task = asyncio.create_task(create_new_sandbox())
                
                # OPTIMIZATION: Fetch files and check existing conversation in PARALLEL
                # Also include loading existing conversation for context
                project_files_task = db.projectfile.find_many(where={'projectId': project_id})
                existing_conv_task = db.conversation.find_first(
                    where={'projectId': project_id},
                    order={'createdAt': 'desc'}
                )
                
                project_files, existing_conversation = await asyncio.gather(
                    project_files_task,
                    existing_conv_task,
                    return_exceptions=False
                )
                
                if project_files:
                    # PRODUCTION: Include file paths AND truncated content for context
                    # This allows AI to understand existing code without token overflow
                    MAX_FILES_IN_CONTEXT = 10  # Limit to prevent token overflow
                    limited_files = project_files[:MAX_FILES_IN_CONTEXT]
                    
                    existing_files_context = "Here are the existing files in the project:\n\n"
                    for f in limited_files:
                        content = f.content
                        # Truncate large files to prevent context overflow
                        if len(content) > 2000:
                            content = content[:2000] + "\n... (truncated)"
                        existing_files_context += f"--- {f.path} ---\n{content}\n\n"
                    
                    if len(project_files) > MAX_FILES_IN_CONTEXT:
                        existing_files_context += f"\n(... and {len(project_files) - MAX_FILES_IN_CONTEXT} more files not shown)\n\n"
                    
                    print(f"📁 Loaded {len(limited_files)} of {len(project_files)} project files with content") 

                if existing_conversation:
                    conversation_id = existing_conversation.id
                    print(f"📁 Using existing conversation: {conversation_id}")
                else:
                    conversation = await db.conversation.create(
                        data={
                            'projectId': project_id,
                        }
                    )
                    conversation_id = conversation.id
                    print(f"📁 Created new conversation: {conversation_id}")
                
                # Create user message first to ensure correct order
                # We explicitly set timestamps to ensure strict ordering even if DB is fast
                now = datetime.now(timezone.utc)
                
                await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'user',
                        'content': prompt,
                        'createdAt': now
                    }
                )
                
                asst_msg = await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'assistant',
                        'content': '',
                        'createdAt': now + timedelta(milliseconds=100)
                    }
                )
                
                print(f"💾 Saved User Message: {prompt[:20]}...")
                assistant_message_id = asst_msg.id
                
                # Invalidate message cache
                await redis_client.delete_pattern(f"proj:{project_id}:msgs:*")
                
        except Exception as e:
            print(f"⚠️ DB Persistence Error (Init): {e}")
            import traceback
            traceback.print_exc()
            # If the caller gave a project_id, persistence is a core requirement.
            # Fail fast so we don't stream a seemingly-successful run that stores nothing.
            yield {"type": "error", "data": {"error": f"Database persistence failed during initialization: {str(e)}"}}
            return
    else:
        print(f"⚠️ No project_id provided, messages will NOT be saved!")

    # --- Agent Execution ---
    # Build message list with conversation history
    messages_list = []
    history_context = ""
    
    # IMPORTANT: Limit conversation history to prevent MALFORMED_FUNCTION_CALL
    # Gemini has token limits, and large history can cause tool calling errors
    MAX_HISTORY_MESSAGES = 10  # Keep last 10 messages (5 exchanges)
    
    # Add conversation history if provided, or load from DB as fallback
    if conversation_history and len(conversation_history) > 0:
        # Limit history to recent messages
        limited_history = conversation_history[-MAX_HISTORY_MESSAGES:] if len(conversation_history) > MAX_HISTORY_MESSAGES else conversation_history
        
        if len(conversation_history) > MAX_HISTORY_MESSAGES:
            print(f"📜 Limited history from {len(conversation_history)} to {len(limited_history)} messages to prevent context overflow")
        else:
            print(f"📜 Loading {len(limited_history)} previous messages from frontend")
        
        # Build XML-wrapped history for better context separation
        history_context = "<previous_messages>\n"
        history_context += "The following messages represent the conversation history up to this point.\n"
        history_context += "Use this context to understand what has been discussed and built so far.\n\n"
        
        for i, msg in enumerate(limited_history, 1):
            role = msg.get('role', 'unknown')
            content = msg.get('content', '')
            if role == 'user':
                history_context += f"<user_message_{i}>\n{content}\n</user_message_{i}>\n\n"
            elif role == 'assistant' and content.strip():
                history_context += f"<assistant_message_{i}>\n{content}\n</assistant_message_{i}>\n\n"
        
        history_context += "</previous_messages>\n\n"
        
    elif project_id:
        # Fallback: Load conversation history from database
        try:
            db_messages = await db.message.find_many(
                where={
                    'conversation': {
                        'projectId': project_id
                    }
                },
                order={'createdAt': 'asc'},
                take=MAX_HISTORY_MESSAGES  # Limit query results
            )
            if db_messages:
                print(f"📜 Loading {len(db_messages)} previous messages from database (limited to {MAX_HISTORY_MESSAGES})")
                
                # Build XML-wrapped history for better context separation
                history_context = "<previous_messages>\n"
                history_context += "The following messages represent the conversation history from the database.\n"
                history_context += "Use this context to understand what has been discussed and built so far.\n\n"
                
                for i, m in enumerate(db_messages, 1):
                    if m.role == 'user':
                        history_context += f"<user_message_{i}>\n{m.content}\n</user_message_{i}>\n\n"
                    elif m.role == 'assistant' and m.content.strip():
                        history_context += f"<assistant_message_{i}>\n{m.content}\n</assistant_message_{i}>\n\n"
                
                history_context += "</previous_messages>\n\n"
        except Exception as e:
            print(f"⚠️ Error loading history from DB: {e}")
    
    # Build the current prompt with file context and selected components
    final_prompt = prompt
    
    # Add selected components context if provided - SMART CODE INJECTION
    # Extract key patterns without overwhelming the context
    if selected_components:
        # Limit to max 3 components to avoid context overflow
        limited_components = selected_components[:3]
        component_context = "\n\n=== REFERENCE COMPONENTS FROM YOUR LIBRARY ===\n"
        
        for i, comp in enumerate(limited_components, 1):
            category = comp.get('category', 'Component')
            variant_name = comp.get('variantName', comp.get('variant_name', 'Unknown'))
            description = comp.get('description', 'No description')
            layout = comp.get('layout', 'Unknown')
            visual_density = comp.get('visualDensity', comp.get('visual_density', 'MEDIUM'))
            style = comp.get('style', '')
            theme = comp.get('theme', '')
            react_code = comp.get('reactCode', comp.get('react_code', ''))
            
            component_context += f"\n{i}. {category}: {variant_name}\n"
            component_context += f"   • Layout: {layout}\n"
            component_context += f"   • Style: {style} / {theme} theme / {visual_density} density\n"
            component_context += f"   • Design: {description}\n"
            
            # Extract ONLY key patterns from code (no full implementation)
            if react_code:
                # Extract key structural patterns
                patterns = []
                if 'useState' in react_code:
                    patterns.append("interactive state management")
                if 'grid' in react_code.lower() or 'grid-cols' in react_code:
                    patterns.append("responsive grid layout")
                if 'flex' in react_code.lower():
                    patterns.append("flexbox layouts")
                if 'rounded' in react_code or 'border-radius' in react_code:
                    patterns.append("rounded corners")
                if 'shadow' in react_code or 'drop-shadow' in react_code:
                    patterns.append("shadow effects")
                if 'gradient' in react_code:
                    patterns.append("gradient backgrounds")
                if 'animate' in react_code or 'transition' in react_code:
                    patterns.append("animations/transitions")
                if 'hover:' in react_code:
                    patterns.append("hover interactions")
                if 'lucide-react' in react_code:
                    patterns.append("lucide icons")
                
                if patterns:
                    component_context += f"   • Key patterns: {', '.join(patterns)}\n"
                
                # Get color palette (extract Tailwind color classes)
                import re
                colors = set()
                color_matches = re.findall(r'(bg|text|border)-(\w+)-(\d+)', react_code)
                for match in color_matches[:5]:  # Limit to 5 colors
                    colors.add(f"{match[1]}-{match[2]}")
                if colors:
                    component_context += f"   • Colors: {', '.join(sorted(colors))}\n"

        component_context += f"   • Code Snippet: {react_code}\n"
        
        if len(selected_components) > 3:
            component_context += f"\n(... and {len(selected_components) - 3} more components not shown)\n"
        
        component_context += "\n=== END REFERENCE COMPONENTS ===\n\n"
        component_context += "Instructions: Create a similar component using these design patterns. "
        component_context += "Match the layout style, color scheme, and visual density. "
        component_context += "Use searchComponents tool if you need to see actual code examples.\n\n"
        
        final_prompt = component_context + "User Request: " + prompt
        print(f"📚 Injected {len(limited_components)} component patterns (smart extraction)")
    else:
        # SMART FALLBACK: If no components selected, use semantic search
        # Extract component types from prompt (hero, nav, footer, feature, etc.)
        print("🔍 No components selected - initiating smart semantic search fallback")
        
        # Parse prompt to detect component types
        prompt_lower = prompt.lower()
        detected_components = []
        
        # Component type keywords mapping
        component_keywords = {
            "HERO": ["hero", "landing", "header section", "main banner"],
            "NAV": ["navigation", "navbar", "nav bar", "menu", "header"],
            "FEATURE": ["feature", "benefits", "services", "capabilities"],
            "CTA": ["cta", "call to action", "sign up", "get started"],
            "FOOTER": ["footer", "bottom"],
            "PRICING": ["pricing", "plans", "subscription"],
            "FAQ": ["faq", "questions", "q&a"],
            "SOCIAL_PROOF": ["testimonial", "review", "social proof", "customer"]
        }
        
        # Detect which component types are mentioned
        for category, keywords in component_keywords.items():
            if any(kw in prompt_lower for kw in keywords):
                detected_components.append(category)
        
        # If components detected, fetch from database using semantic search
        if detected_components:
            try:
                from src.tools.retrieval import search_components
                
                print(f"🎯 Detected component types: {detected_components}")
                fallback_context = "\n\n=== AUTO-FETCHED COMPONENTS (FROM SEMANTIC SEARCH) ===\n"
                components_found = False  # Flag to track if we found any components
                
                # Limit to first 3 component types to avoid context overflow
                for category in detected_components[:3]:
                    # Use semantic search with category filter
                    print(f"🔎 Searching for {category} components...")
                    results_json = await search_components(
                        query=prompt,  # Use full prompt for semantic matching
                        category=category,
                        limit=1  # Get only top 1 match per category to reduce context
                    )
                    
                    # Parse results and ensure they are not empty
                    results = json.loads(results_json)
                    if isinstance(results, list) and results:
                        components_found = True  # Mark that we found components
                        for comp in results:
                            fallback_context += f"\n{comp.get('category')} - {comp.get('variant_name')}\n"
                            fallback_context += f"Layout: {comp.get('layout')}, Density: {comp.get('visual_density')}\n"
                            # Smartly include a snippet of the code, not the whole thing
                            code_snippet = comp.get('react_code', '')
                            if len(code_snippet) > 500:
                                code_snippet = code_snippet[:500] + "\n... (truncated)"
                            fallback_context += f"React Code Snippet: {code_snippet}\n"
                
                # Only add the context block if we actually found components
                if components_found:
                    fallback_context += "\n=== END AUTO-FETCHED COMPONENTS ===\n"
                    final_prompt = fallback_context + "\n" + prompt
                    print("✅ Added fallback components to prompt")
                else:
                    print("✅ No relevant fallback components found, proceeding without them.")
            except Exception as e:
                print(f"⚠️ Semantic search fallback failed: {e}")
                # Continue without fallback components
    
    if existing_files_context:
        final_prompt = f"{existing_files_context}\n\nUser Request: {final_prompt}"

    # Inject conversation history context into the prompt
    if history_context:
        final_prompt = f"{history_context}\n{final_prompt}"
        print(f"📜 Injected conversation history into prompt with XML tags")
    
    # Add current user message
    messages_list.append(HumanMessage(content=final_prompt))
    
    print(f"📨 Sending {len(messages_list)} messages to agent")
    if existing_sandbox:
        print(f"🔌 Passing existing sandbox to agent: {existing_sandbox.sandbox_id}")

    # OPTIMIZATION: Wait for deferred sandbox creation if needed
    # This was started earlier while we were preparing messages
    if sandbox_creation_task and not existing_sandbox:
        print("⏳ Waiting for deferred sandbox to initialize...")
        try:
            existing_sandbox, sandbox_expires_at = await sandbox_creation_task
            existing_sandbox_url = SandboxManager.get_url(existing_sandbox)
            print(f"✅ Deferred sandbox ready: {existing_sandbox.sandbox_id}")
            
            # Save to project
            if project_id:
                try:
                    await db.project.update(
                        where={'id': project_id},
                        data={
                            'sandboxId': existing_sandbox.sandbox_id,
                            'sandboxUrl': existing_sandbox_url,
                            'sandboxExpiresAt': sandbox_expires_at
                        }
                    )
                    
                    # Invalidate project list cache
                    if user_id:
                        await redis_client.delete(f"user:{user_id}:projects")
                    print(f"💾 Saved deferred sandbox to project")
                except Exception as e:
                    print(f"⚠️ Error saving sandbox to project: {e}")
        except Exception as e:
            print(f"⚠️ Deferred sandbox creation failed: {e}")
            existing_sandbox = None

    # Initialize agent with model selection based on user's plan
    agent = DeepAgent(model_id=model_id)
    
    full_content = ""
    activity_hashes = set()  # Track activities to prevent duplicates
    
    # Queue for communicating between sync agent thread and async generator
    # REMOVED: Threading logic since run_streaming is now async
    
    try:
        async for event_type, data in agent.run_streaming(
            messages_list,
            sandbox=existing_sandbox,
            sandbox_url=existing_sandbox_url,
            user_id=user_id  # Pass user_id to agent
        ):
            # DEBUG: Log EVERY event we receive from agent
            print(f"🎯 [EVENT] Received: {event_type} (data type: {type(data).__name__})")
            
            # Save sandbox info to project when we get it
            if event_type == "sandbox_url" and project_id:
                sandbox_id = data.get("sandbox_id")
                sandbox_url = data.get("url")
                is_new = data.get("is_new", False)
                
                if sandbox_id and is_new:
                    # New sandbox was created, persist to project
                    try:
                        expires_at = datetime.now(timezone.utc) + timedelta(seconds=1800)  # 30 min
                        await db.project.update(
                            where={'id': project_id},
                            data={
                                'sandboxId': sandbox_id,
                                'sandboxUrl': sandbox_url,
                                'sandboxExpiresAt': expires_at
                            }
                        )
                        print(f"💾 Saved new sandbox to project: {sandbox_id}")
                    except Exception as e:
                        print(f"⚠️ Error saving sandbox to project: {e}")
            
            # Process Deep Agent built-in tools (todos, file system)
            if event_type == "tools" and assistant_message_id:
                print(f"\n🔧 [TOOLS] Processing Deep Agent built-in tools event")
                
                # Handle todos - Keep only latest state per message
                if 'todos' in data and data['todos']:
                    todos = normalize_todo_items(data['todos'])
                    print(f"✅ [TODOS] Upserting {len(todos)} todos for message {assistant_message_id}")
                    try:
                        await upsert_latest_todos_activity(db=db, message_id=assistant_message_id, todos=todos)
                        print(f"💾 [TODOS] Successfully stored latest todo state")
                    except Exception as e:
                        print(f"⚠️ [TODOS] Error upserting todos: {e}")
                        import traceback
                        traceback.print_exc()
                
                # Handle built-in file operations (write_file, read_file, etc.)
                # Store for audit trail but don't show to user
                if 'files' in data and data['files']:
                    files = data['files']
                    print(f"📁 [INTERNAL] Tracking {len(files)} built-in file operations")
                    for file_path, file_data in files.items():
                        try:
                            await upsert_internal_file_op_activity(
                                db=db,
                                message_id=assistant_message_id,
                                file_path=file_path,
                                created_at=file_data.get('created_at'),
                                modified_at=file_data.get('modified_at'),
                            )
                            print(f"💾 [INTERNAL] Tracked: {file_path}")
                        except Exception as e:
                            print(f"⚠️ [INTERNAL] Error tracking file operation: {e}")
                            continue
            
            if event_type == "error":
                # Handle error data properly - it may already be a dict with "error" key
                error_data = data if isinstance(data, dict) else {"error": str(data)}
                error_msg = str(error_data)
                
                # Log the error but don't break for recoverable errors
                print(f"⚠️ Error event received: {error_msg[:200]}")
                yield {"type": "error", "data": error_data}
                
                # Fatal errors that should stop generation
                fatal_errors = [
                    "Insufficient credits", 
                    "Project not found", 
                    "User not found", 
                    "Not your project",
                    "MALFORMED_FUNCTION_CALL",  # Stop on malformed tool calls
                    "tool calling",  # Generic tool calling errors
                ]
                is_fatal = any(fe.lower() in error_msg.lower() for fe in fatal_errors)
                
                if is_fatal:
                    print(f"❌ Fatal error, stopping generation: {error_msg[:100]}")
                    # Add a user-friendly message to content
                    full_content += "\n\n⚠️ Generation stopped due to an error. Please try again with a simpler request."
                    break
                else:
                    # Non-fatal error - continue to let agent recover
                    print(f"⚠️ Non-fatal error, continuing generation...")
                    continue
            
            # Capture content for persistence
            if event_type == "interaction_log" and data:
                print(f"\n📥 [GENERATE] Received interaction_log event")
                print(f"📊 [GENERATE] Data keys: {list(data.keys()) if isinstance(data, dict) else type(data)}")
                
                # Harden: ensure JSON-friendly message dicts
                data = ensure_serialized_model_messages(data)

                if 'model' in data and 'messages' in data['model']:
                    print(f"📨 [GENERATE] Processing {len(data['model']['messages'])} messages from interaction_log")

                model_data = data.get('model', {})
                messages = model_data.get('messages', [])
                print(f"🔍 DEBUG: Processing interaction_log, messages count: {len(messages)}")

                # Capture ALL text chunks (some providers emit content across multiple messages)
                text_chunk = extract_text_from_model_messages(messages)
                if text_chunk:
                    full_content += text_chunk
                elif not full_content:
                    print(f"⚠️ No text content in messages, only tool calls (will generate summary)")

                # Extract tool calls from ALL messages (critical for persistence)
                print(f"\n🔍 [EXTRACT] Starting tool call extraction across all messages...")
                tool_calls = extract_tool_calls_from_model_messages(messages)
                print(f"\n✅ [EXTRACT] Extraction complete. Found {len(tool_calls)} tool calls (all messages)")
                if tool_calls:
                    print(f"🔧 [EXTRACT] Tool names: {[tc.get('name') for tc in tool_calls if isinstance(tc, dict)]}")

                print(f"\n🔄 [LOOP] ========== START: Processing {len(tool_calls)} tool calls ==========\n")
                for idx, tool_call in enumerate(tool_calls):
                    tool_name = tool_call.get('name')
                    print(f"\n🛠️ [LOOP-{idx+1}] Processing tool: {tool_name}")
                    print(f"🔑 [LOOP-{idx+1}] Tool call keys: {list(tool_call.keys())}")
                    args = tool_call.get('args', {}) or {}

                    if assistant_message_id:
                        print(f"📋 assistant_message_id present: {assistant_message_id[:20]}...")

                        if tool_name == 'write_todos':
                            todos = normalize_todo_items(args.get('todos', []))
                            try:
                                await upsert_latest_todos_activity(
                                    db=db,
                                    message_id=assistant_message_id,
                                    todos=todos,
                                )
                                print(f"💾 Persisted Activity: todo (latest) - write_todos")
                            except Exception as e:
                                print(f"⚠️ Error upserting todos: {e}")
                                import traceback
                                traceback.print_exc()
                            continue

                        if tool_name == 'createOrUpdateFiles':
                            files = args.get('files', []) or []
                            file_paths = [f.get('path') for f in files if isinstance(f, dict) and f.get('path')]
                            try:
                                await upsert_activity_by_hash(
                                    db=db,
                                    message_id=assistant_message_id,
                                    activity_type='tool_call',
                                    activity_content={
                                        'tool': 'createOrUpdateFiles',
                                        'files': file_paths,
                                    },
                                )
                                print(f"💾 Persisted Activity: tool_call - createOrUpdateFiles")
                            except Exception as e:
                                print(f"⚠️ Error persisting activity: {e}")
                                import traceback
                                traceback.print_exc()

                            # Persist files to project
                            if project_id and files:
                                print(f"\n💾 [DB] ========== STARTING FILE PERSISTENCE ==========\n")
                                counts = await upsert_project_files(db=db, project_id=project_id, files=files)
                                print(f"✅ File persistence complete: {counts['persisted']} saved, {counts['failed']} failed")
                                print(f"\n✅ [DB] ========== FILE PERSISTENCE COMPLETE ==========\n")
                                print(f"✅ [DB] Persisted: {counts['persisted']}, Failed: {counts['failed']}\n")
                            continue

                        if tool_name == 'readFiles':
                            paths = args.get('paths', []) or []
                            try:
                                await upsert_activity_by_hash(
                                    db=db,
                                    message_id=assistant_message_id,
                                    activity_type='tool_call',
                                    activity_content={
                                        'tool': 'readFiles',
                                        'files': paths,
                                    },
                                )
                                print(f"💾 Persisted Activity: tool_call - readFiles")
                            except Exception as e:
                                print(f"⚠️ Error persisting activity: {e}")
                                import traceback
                                traceback.print_exc()
                            continue

                        # Any other tool calls: internal audit
                        try:
                            await upsert_activity_by_hash(
                                db=db,
                                message_id=assistant_message_id,
                                activity_type='internal_tool',
                                activity_content={
                                    'tool': tool_name,
                                    'args': args,
                                },
                            )
                            print(f"💾 Persisted Activity: internal_tool - {tool_name}")
                        except Exception as e:
                            print(f"⚠️ Error persisting activity: {e}")
                            import traceback
                            traceback.print_exc()

            yield {"type": event_type, "data": data}
    
    except asyncio.CancelledError:
        # Client disconnected - save partial content
        print("🛑 Generation cancelled by client")
        if assistant_message_id:
            try:
                # Add stopped indicator and save whatever content we have
                stopped_content = full_content if full_content else "Generation stopped by user"
                stopped_content += "\n\n*[Generation stopped by user]*"
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': stopped_content}
                )
                print(f"💾 Saved partial content on cancel: {len(stopped_content)} chars")
                
                # Also add an activity to track the cancellation
                await db.activity.create(
                    data={
                        'messageId': assistant_message_id,
                        'type': 'system',
                        'content': json.dumps({
                            'event': 'generation_stopped',
                            'reason': 'User cancelled',
                            'partial_content_length': len(full_content)
                        })
                    }
                )
            except Exception as e:
                print(f"⚠️ Error saving partial content on cancel: {e}")
        # Don't re-raise - let it finish gracefully
        return
    
    except GeneratorExit:
        # Async generator is being closed - this is normal cleanup
        print("🔚 Async generator closed (GeneratorExit)")
        if assistant_message_id:
            try:
                # Save whatever content we have
                final_content = full_content if full_content else "Generation completed"
                await db.message.update(
                    where={'id': assistant_message_id},
                    data={'content': final_content}
                )
                print(f"💾 Saved content on generator exit: {len(final_content)} chars")
            except Exception as e:
                print(f"⚠️ Error saving on generator exit: {e}")
        return
                    
    except Exception as e:
        print(f"❌ Unexpected error in generate_code: {e}")
        import traceback
        traceback.print_exc()
        yield {"type": "error", "data": {"error": str(e)}}
    
    finally:
        # --- Persistence: Finalization ---
        # This runs whether the stream completes normally, is cancelled, or errors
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
