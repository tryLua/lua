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
import logging
import re
from typing import AsyncGenerator, Dict, Any, Optional, List
from datetime import datetime, timedelta, timezone

from prisma import Json
from langchain_core.messages import HumanMessage, AIMessage

from src.agent.core import DeepAgentWrapper as DeepAgent
from src.database.client import db
from src.database.redis import redis_client
from src.database.checkpointer import get_checkpointer, get_thread_id
from src.sandbox.manager import SandboxManager
from src.services.langfuse_trace_id import make_langfuse_trace_id

from src.functions.model_input import build_user_messages


logger = logging.getLogger(__name__)


def _safe_json_loads(maybe_json: Any) -> Any:
    if isinstance(maybe_json, str):
        try:
            import json

            return json.loads(maybe_json)
        except Exception:
            return None
    return maybe_json


def _extract_dependency_names_from_requirements(text: str) -> List[str]:
    if not text:
        return []
    names: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-r") or line.startswith("--requirement"):
            continue
        if line.startswith("-"):
            continue
        # Drop environment markers and version pins; keep base name.
        base = line.split(";")[0].strip()
        for sep in ["==", ">=", "<=", "~=", "!=", ">", "<"]:
            if sep in base:
                base = base.split(sep)[0].strip()
                break
        if base:
            names.append(base)
    # De-dupe while preserving order.
    seen = set()
    out: List[str] = []
    for n in names:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out


def _extract_dependency_names_from_package_json(text: str) -> List[str]:
    if not text:
        return []
    try:
        import json

        data = json.loads(text)
        deps = data.get("dependencies") or {}
        dev_deps = data.get("devDependencies") or {}
        names = list(deps.keys()) + list(dev_deps.keys())
        # De-dupe while preserving order.
        seen = set()
        out: List[str] = []
        for n in names:
            if n and n not in seen:
                seen.add(n)
                out.append(n)
        return out
    except Exception:
        return []


def _build_user_messages(
    *,
    prompt: str,
    conversation_history: Optional[List[Dict[str, Any]]],
    selected_components: Optional[List[Dict[str, Any]]],
    reference_images: Optional[List[Dict[str, Any]]] = None,
    project_context: Optional[Dict[str, Any]] = None,
) -> List:
    import os

    # Default to no chunking per request; can be overridden by env.
    try:
        chunk_size = int(os.getenv("MODEL_INPUT_CHUNK_SIZE", "0") or "0")
    except Exception:
        chunk_size = 0

    separator_line = os.getenv(
        "MODEL_INPUT_SEPARATOR_LINE",
        "--------------------------------------------------------------------------------------------------",
    )
    return build_user_messages(
        prompt=prompt,
        conversation_history=conversation_history,
        selected_components=selected_components,
        reference_images=reference_images,
        project_context=project_context,
        chunk_size=chunk_size,
        separator_line=separator_line,
    )


async def generate_code_v2(
    prompt: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_history: Optional[List[Dict[str, Any]]] = None,
    model_id: Optional[str] = None,
    selected_components: Optional[List[Dict[str, Any]]] = None,
    reference_images: Optional[List[Dict[str, Any]]] = None,
    job_id: Optional[str] = None,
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
                
                # Extract GCS URLs from reference_images to persist in the message
                image_urls_to_store: List[str] = []
                if reference_images:
                    for img in reference_images:
                        if isinstance(img, dict):
                            # Prefer GCS URL (already uploaded by job service)
                            gcs_url = img.get("gcs_url")
                            if gcs_url:
                                image_urls_to_store.append(gcs_url)
                
                # Create user message
                user_message = await db.message.create(
                    data={
                        'conversationId': conversation_id,
                        'role': 'user',
                        'content': prompt,
                        'imageUrls': image_urls_to_store,
                    }
                )

                # Persist the component attachments for this user message.
                # This is what allows the UI/history to answer: "which bubble had which components?"
                if selected_components:
                    def _min_comp(c: Dict[str, Any]) -> Dict[str, Any]:
                        return {
                            "id": c.get("id"),
                            "variantName": c.get("variantName") or c.get("name") or c.get("id"),
                            "category": c.get("category"),
                            "style": c.get("style"),
                            "theme": c.get("theme"),
                            "layout": c.get("layout"),
                        }

                    safe_components = [
                        _min_comp(c)
                        for c in selected_components
                        if isinstance(c, dict) and c.get("id")
                    ][:20]

                    try:
                        await db.activity.create(
                            data={
                                "messageId": user_message.id,
                                "type": "selected_components",
                                "key": "attached",
                                "content": Json(
                                    {
                                        "selected_components": safe_components,
                                        "count": len(safe_components),
                                    }
                                ),
                            }
                        )
                    except Exception:
                        # Non-fatal; message history will just omit attachment labels.
                        pass
                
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

    # Build extra context to send to the model.
    # IMPORTANT: keep each enrichment in its own try/except so one failure doesn't
    # wipe all context (this was causing project_context_msgs=0 in logs).
    project_context: Dict[str, Any] = {}

    # Last 5 user library components (saved by the user). This is the user's actual library
    # source of truth (user_components join table), not Component.userId.
    if user_id:
        try:
            rows = await db.query_raw(
                'SELECT c."id", c."category", c."layout", c."style", c."theme", c."variantName", '
                'c."visualDensity", c."description", c."reactCode", c."structureJson" '
                'FROM "user_components" uc '
                'JOIN "components" c ON c."id" = uc."componentId" '
                'WHERE uc."userId" = $1 '
                'ORDER BY uc."savedAt" DESC '
                'LIMIT 5',
                user_id,
            )

            recent_components: List[Dict[str, Any]] = []
            for row in (rows or []):
                structure = row.get("structureJson")
                if isinstance(structure, str):
                    structure = _safe_json_loads(structure) or {}
                offline_html = ""
                if isinstance(structure, dict):
                    offline_html = str(structure.get("offlineHtml") or "")
                recent_components.append(
                    {
                        "id": row.get("id"),
                        "variantName": row.get("variantName"),
                        "category": row.get("category"),
                        "layout": row.get("layout"),
                        "style": row.get("style"),
                        "theme": row.get("theme"),
                        "visualDensity": row.get("visualDensity"),
                        "description": row.get("description"),
                        "reactCode": row.get("reactCode") or "",
                        "offlineHtml": offline_html,
                    }
                )
            if recent_components:
                project_context["recent_user_components"] = recent_components
        except Exception:
            # Non-fatal; just omit this enrichment.
            pass

    if project_id:
        # Project file names (from DB-synced ProjectFile table).
        try:
            files = await db.projectfile.find_many(
                where={"projectId": project_id},
                order={"updatedAt": "desc"},
                take=200,
            )
            project_context["project_files"] = [
                f.path for f in (files or []) if getattr(f, "path", None)
            ]
        except Exception:
            pass

        # Design memory files (persisted under _memory/).
        # These are stable, high-signal context for modification requests.
        try:
            memory_rows = await db.projectfile.find_many(
                where={
                    "projectId": project_id,
                    "path": {"in": ["_memory/design_plan.json", "_memory/user_context.md"]},
                },
            )

            memory_files: List[Dict[str, Any]] = []
            for row in (memory_rows or []):
                path = getattr(row, "path", "") or ""
                if not path:
                    continue
                content = getattr(row, "content", None)
                if content is None:
                    continue
                memory_files.append({"path": path, "content": content})

            if memory_files:
                project_context["memory_files"] = memory_files
        except Exception:
            pass

        # Last 5 edited files with content.
        try:
            # Safety: avoid sending common secret/env files.
            recent_file_rows = await db.projectfile.find_many(
                where={"projectId": project_id},
                order={"updatedAt": "desc"},
                take=20,
            )
            recent_files: List[Dict[str, Any]] = []
            for row in (recent_file_rows or []):
                path = getattr(row, "path", "") or ""
                if not path:
                    continue
                lower = path.lower()
                if lower.startswith(".env") or "/.env" in lower:
                    continue
                if "secret" in lower or "credentials" in lower:
                    continue
                if lower.startswith("node_modules/") or "/node_modules/" in lower:
                    continue
                recent_files.append(
                    {"path": path, "content": getattr(row, "content", "") or ""}
                )
                if len(recent_files) >= 5:
                    break
            if recent_files:
                project_context["recent_files"] = recent_files
        except Exception:
            pass

        # Last 5 project component files (best-effort heuristic).
        try:
            rows = await db.query_raw(
                'SELECT pf."path", pf."content" '
                'FROM "project_file" pf '
                'WHERE pf."projectId" = $1 '
                'AND (pf."path" ILIKE $2 OR pf."path" ILIKE $3) '
                'ORDER BY pf."updatedAt" DESC '
                'LIMIT 10',
                project_id,
                '%/components/%',
                'components/%',
            )

            component_files: List[Dict[str, Any]] = []
            for row in (rows or []):
                path = str(row.get("path") or "").strip()
                if not path:
                    continue
                lower = path.lower()
                if not (lower.endswith(".tsx") or lower.endswith(".jsx") or lower.endswith(".ts") or lower.endswith(".js")):
                    continue
                if lower.startswith("node_modules/") or "/node_modules/" in lower:
                    continue
                if lower.startswith(".env") or "/.env" in lower:
                    continue
                component_files.append({"path": path, "content": row.get("content") or ""})
                if len(component_files) >= 5:
                    break
            if component_files:
                project_context["recent_project_component_files"] = component_files
        except Exception:
            pass

        # Dependency names from common manifests.
        try:
            manifest_rows = await db.projectfile.find_many(
                where={
                    "projectId": project_id,
                    "path": {"in": ["package.json", "requirements.txt", "pyproject.toml"]},
                },
            )
            dep_names: List[str] = []
            for row in (manifest_rows or []):
                path = getattr(row, "path", "")
                content = getattr(row, "content", "") or ""
                if path == "requirements.txt":
                    dep_names.extend(_extract_dependency_names_from_requirements(content))
                elif path == "package.json":
                    dep_names.extend(_extract_dependency_names_from_package_json(content))
                elif path == "pyproject.toml":
                    if content:
                        dep_names.append("pyproject.toml (present)")

            # De-dupe while preserving order.
            seen = set()
            deduped: List[str] = []
            for n in dep_names:
                if n and n not in seen:
                    seen.add(n)
                    deduped.append(n)
            if deduped:
                project_context["dependency_names"] = deduped
        except Exception:
            pass
    
    # =========================================================================
    # PHASE 3: BUILD USER MESSAGES (system prompt is separate)
    # =========================================================================

    messages_list = _build_user_messages(
        prompt=prompt,
        conversation_history=conversation_history,
        selected_components=selected_components,
        project_context=project_context or None,
    )

    # Optional debug: explain why the agent receives N messages.
    # Enable with DEBUG_MODEL_INPUT=1 (kept off by default to avoid noisy logs).
    try:
        import os

        if os.getenv("DEBUG_MODEL_INPUT") == "1":
            from langchain_core.messages import HumanMessage as _HM, AIMessage as _AM

            total = len(messages_list)
            human = sum(1 for m in messages_list if isinstance(m, _HM))
            ai = sum(1 for m in messages_list if isinstance(m, _AM))

            def _starts_with(prefix: str) -> int:
                c = 0
                for m in messages_list:
                    if isinstance(m, _HM):
                        txt = getattr(m, "content", "") or ""
                        if isinstance(txt, str) and txt.startswith(prefix):
                            c += 1
                return c

            recent_blocks = _starts_with("RECENT USER COMPONENT")
            recent_project_component_blocks = _starts_with("RECENT PROJECT COMPONENT FILE")
            selected_blocks = _starts_with("USER SELECTED COMPONENT")
            project_blocks = _starts_with("PROJECT CONTEXT")

            logger.info(
                "🧾 Model input messages: total=%s human=%s ai=%s recent_component_msgs=%s recent_project_component_msgs=%s selected_component_msgs=%s project_context_msgs=%s history_msgs=%s final_prompt=1",
                total,
                human,
                ai,
                recent_blocks,
                recent_project_component_blocks,
                selected_blocks,
                project_blocks,
                max(total - recent_blocks - selected_blocks - project_blocks - 1, 0),
            )
    except Exception:
        pass
    
    # =========================================================================
    # PHASE 4: INITIALIZE AGENT WITH LANGGRAPH CHECKPOINTER
    # =========================================================================
    
    # Get LangGraph checkpointer for automatic state persistence
    checkpointer = await get_checkpointer()
    
    # Create agent with checkpointer (automatic persistence!)
    if job_id:
        langfuse_trace_id = make_langfuse_trace_id("job", job_id)
    else:
        langfuse_trace_id = None
    agent = DeepAgent(model_id=model_id, checkpointer=checkpointer, langfuse_trace_id=langfuse_trace_id)
    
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
    
    except Exception:
        # Propagate so the JobService can mark the job FAILED and handle billing correctly.
        raise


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
    reference_images: Optional[List[Dict[str, Any]]] = None,
    job_id: Optional[str] = None,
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
        reference_images=reference_images,
        job_id=job_id,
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
