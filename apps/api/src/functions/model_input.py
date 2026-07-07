from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, HumanMessage


def _append_chunked(
    messages: List,
    *,
    header: str,
    body: str,
    chunk_size: int,
) -> None:
    """Append header+body, chunking ONLY the body if needed.

    This avoids duplicating headers inside chunks (which bloats inputs and makes
    previews misleading).
    """

    full_block = header + body
    if chunk_size <= 0:
        messages.append(HumanMessage(content=full_block))
        return
    if len(full_block) <= chunk_size:
        messages.append(HumanMessage(content=full_block))
        return

    total_chunks = (len(body) + chunk_size - 1) // chunk_size
    header_line = (header.splitlines()[0] if header else "").strip()
    if not header_line:
        header_line = "CHUNKED BLOCK"
    for chunk_index in range(total_chunks):
        start = chunk_index * chunk_size
        end = start + chunk_size
        chunk = body[start:end]
        # Ensure the chunk label is always on the first line.
        chunk_header = f"{header_line} (chunk {chunk_index+1}/{total_chunks})\n"
        messages.append(HumanMessage(content=chunk_header + header + chunk))


def _extract_tagged_component_refs(
    prompt: str,
    conversation_history: Optional[List[Dict[str, Any]]],
) -> tuple[set[str], set[str]]:
    """Extract tagged component names (e.g. @hero) and ids (e.g. id=cmj...)."""

    text_parts: List[str] = [str(prompt or "")]
    if conversation_history:
        for msg in conversation_history:
            text_parts.append(str(msg.get("content", "") or ""))

    all_text = "\n".join(text_parts)
    # names: @foo-bar_123
    names = set(re.findall(r"@([A-Za-z0-9_-]{1,64})", all_text))
    # ids: id=<cuid-ish>
    ids = set(re.findall(r"\bid=([a-z0-9]{10,})\b", all_text))
    # also accept raw cuid-ish tokens (helps when user pastes an id)
    ids.update(re.findall(r"\b(c[a-z0-9]{15,40})\b", all_text))
    return names, ids


def _build_project_tree(file_paths: List[str]) -> str:
    """Build a visual tree structure from a list of file paths.
    
    Example output:
    ```
    app/
    ├── page.tsx
    ├── layout.tsx
    ├── globals.css
    └── components/
        ├── Hero.tsx
        ├── Features.tsx
        └── Footer.tsx
    ```
    """
    if not file_paths:
        return ""
    
    # Build a nested dict representing the tree
    tree: Dict[str, Any] = {}
    for path in sorted(file_paths):
        parts = path.split("/")
        current = tree
        for i, part in enumerate(parts):
            if i == len(parts) - 1:
                # It's a file
                current[part] = None
            else:
                # It's a directory
                if part not in current:
                    current[part] = {}
                current = current[part]
    
    def render_tree(node: Dict[str, Any], prefix: str = "") -> List[str]:
        lines: List[str] = []
        items = list(node.items())
        for i, (name, subtree) in enumerate(items):
            is_last = i == len(items) - 1
            connector = "└── " if is_last else "├── "
            
            if subtree is None:
                # File
                lines.append(f"{prefix}{connector}{name}")
            else:
                # Directory
                lines.append(f"{prefix}{connector}{name}/")
                extension = "    " if is_last else "│   "
                lines.extend(render_tree(subtree, prefix + extension))
        return lines
    
    return "\n".join(render_tree(tree))


def build_user_messages(
    *,
    prompt: str,
    conversation_history: Optional[List[Dict[str, Any]]],
    selected_components: Optional[List[Dict[str, Any]]],
    reference_images: Optional[List[Dict[str, Any]]] = None,
    project_context: Optional[Dict[str, Any]] = None,
    chunk_size: Optional[int] = None,
    separator_line: Optional[str] = None,
) -> List:
    """Build the list of user/assistant messages sent to the model.

    This module is intentionally dependency-light so it can be unit tested
    without requiring DB/Prisma/Sandbox/Agent setup.

    NOTE: The system prompt is configured separately inside the agent.
    """

    messages: List = []

    # Default chunking is kept for safety (providers often reject oversized single messages).
    # Set MODEL_INPUT_CHUNK_SIZE=0 (or pass chunk_size=0) to disable chunking.
    if chunk_size is None:
        env_val = os.getenv("MODEL_INPUT_CHUNK_SIZE", "")
        try:
            chunk_size = int(env_val) if env_val.strip() else 20000
        except Exception:
            chunk_size = 20000
    if chunk_size is None:
        chunk_size = 20000

    if separator_line is None:
        separator_line = os.getenv("MODEL_INPUT_SEPARATOR_LINE", "") or None

    tagged_names, tagged_ids = _extract_tagged_component_refs(prompt, conversation_history)

    # 0) Include design memory files first (stable, high-signal context for modifications).
    # We keep this before conversation history to improve cache locality and reduce tool calls.
    if project_context and project_context.get("memory_files"):
        memory_files = project_context.get("memory_files") or []
        if isinstance(memory_files, list) and memory_files:
            for idx, f in enumerate(memory_files, start=1):
                if not isinstance(f, dict):
                    continue
                path = str(f.get("path") or "").strip()
                content = f.get("content")
                if not path or content is None:
                    continue
                content_str = str(content)

                header = f"DESIGN MEMORY FILE {idx}/{len(memory_files)}: {path}\n"
                body = f"```\n{content_str}\n```\n"
                if separator_line:
                    body += f"{separator_line}\n"
                _append_chunked(
                    messages,
                    header=header,
                    body=body,
                    chunk_size=chunk_size,
                )

    # 1) Include the last 5 user library components (most recent first) if available.
    #    This is separate from `selected_components` (which is explicit attachments).
    if project_context and project_context.get("recent_user_components"):
        recent_components = project_context.get("recent_user_components") or []
        if isinstance(recent_components, list) and recent_components:
            # Only include recent library components if user explicitly referenced them.
            # This prevents sending the whole library context by default.
            if not (tagged_names or tagged_ids):
                recent_components = []
            else:
                filtered: List[Dict[str, Any]] = []
                for comp in recent_components:
                    if not isinstance(comp, dict):
                        continue
                    cid = str(comp.get("id") or "")
                    vname = str(comp.get("variantName") or comp.get("name") or "")
                    if (cid and cid in tagged_ids) or (vname and vname in tagged_names):
                        filtered.append(comp)
                recent_components = filtered

            if not recent_components:
                # Nothing tagged; skip.
                recent_components = []

            for idx, comp in enumerate(recent_components, start=1):
                if not isinstance(comp, dict):
                    continue

                variant_name = (
                    comp.get("variantName")
                    or comp.get("name")
                    or comp.get("title")
                    or comp.get("id")
                    or f"Component {idx}"
                )
                category = comp.get("category")
                style = comp.get("style")
                theme = comp.get("theme")
                layout = comp.get("layout")
                visual_density = comp.get("visualDensity")
                description = (comp.get("description") or "")

                comp_id = comp.get("id")
                react_code = comp.get("reactCode") or ""
                offline_html = comp.get("offlineHtml") or ""
                offline_html = str(offline_html)

                meta_bits = [b for b in [category, style, theme, layout, visual_density] if b]
                meta_line = f" ({', '.join(meta_bits)})" if meta_bits else ""

                placeholder = "offlineHtml stored in structureJson"
                has_real_react = bool(react_code and placeholder not in str(react_code))

                header = (
                    f"RECENT USER COMPONENT {idx}/{len(recent_components)}: @{variant_name}{meta_line}"
                )
                if comp_id:
                    header += f" (id={comp_id})"
                header += "\n"
                if description:
                    header += f"Description: {description}\n"

                if has_real_react:
                    body = f"```tsx\n{react_code}\n```\n"
                elif offline_html:
                    body = f"```html\n{offline_html}\n```\n"
                else:
                    body = "(No component source provided)\n"

                if separator_line:
                    body += f"{separator_line}\n"

                _append_chunked(
                    messages,
                    header=header,
                    body=body,
                    chunk_size=chunk_size,
                )

    # 1b) Include the last 5 project component files (components/*.tsx etc.) if available.
    if project_context and project_context.get("recent_project_component_files"):
        component_files = project_context.get("recent_project_component_files") or []
        if isinstance(component_files, list) and component_files:
            for idx, f in enumerate(component_files, start=1):
                if not isinstance(f, dict):
                    continue
                path = str(f.get("path") or "").strip()
                content = f.get("content")
                if not path or content is None:
                    continue
                content_str = str(content)

                header = f"RECENT PROJECT COMPONENT FILE {idx}/{len(component_files)}: {path}\n"
                body = f"```\n{content_str}\n```\n"
                if separator_line:
                    body += f"{separator_line}\n"
                _append_chunked(
                    messages,
                    header=header,
                    body=body,
                    chunk_size=chunk_size,
                )

    # 2) Add conversation history.
    # If separator_line is provided, format as a single readable block with separators.
    # Images from previous messages are included inline where they were originally sent.
    if conversation_history:
        if separator_line:
            # Collect text parts and any images from user messages
            parts: List[str] = ["CONVERSATION HISTORY", separator_line]
            history_images: List[str] = []  # Collect GCS URLs from previous user messages
            
            for msg in conversation_history:
                role = msg.get("role", "user")
                content = str(msg.get("content", "") or "")
                label = "USER" if role == "user" else "ASSISTANT" if role == "assistant" else str(role).upper()
                
                # Check for stored image URLs in user messages
                if role == "user":
                    image_urls = msg.get("imageUrls") or []
                    if image_urls:
                        label = "USER (with reference images)"
                        history_images.extend(image_urls)
                
                parts.append(f"{label}:\n{content}")
                parts.append(separator_line)
            
            text_content = "\n".join(parts).strip()
            
            # If there are images from history, create a multi-part message
            if history_images:
                multi_parts: List[Dict[str, Any]] = [
                    {"type": "text", "text": text_content}
                ]
                for img_url in history_images:
                    if img_url:
                        multi_parts.append({"type": "image_url", "image_url": {"url": img_url}})
                messages.append(HumanMessage(content=multi_parts))
            else:
                messages.append(HumanMessage(content=text_content))
        else:
            for msg in conversation_history:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                
                if role == "user":
                    # Check for stored image URLs
                    image_urls = msg.get("imageUrls") or []
                    if image_urls:
                        # Create multi-part message with text and images
                        multi_parts: List[Dict[str, Any]] = [
                            {"type": "text", "text": content}
                        ]
                        for img_url in image_urls:
                            if img_url:
                                multi_parts.append({"type": "image_url", "image_url": {"url": img_url}})
                        messages.append(HumanMessage(content=multi_parts))
                    else:
                        messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    messages.append(AIMessage(content=content))

    # 3) Include file names + dependency names (just names, no contents).
    if project_context:
        files = project_context.get("project_files") or []
        deps = project_context.get("dependency_names") or []
        if isinstance(files, list) and (files or deps):
            file_lines = []
            for f in files:
                if isinstance(f, str) and f.strip():
                    file_lines.append(f.strip())
            dep_lines = []
            if isinstance(deps, list):
                for d in deps:
                    if isinstance(d, str) and d.strip():
                        dep_lines.append(d.strip())

            block = "PROJECT STRUCTURE\n"
            block += "=" * 50 + "\n\n"
            
            if file_lines:
                # Build visual tree from file paths
                tree_str = _build_project_tree(file_lines)
                if tree_str:
                    block += "```\n" + tree_str + "\n```\n\n"
                else:
                    # Fallback to flat list if tree building fails
                    block += "Files:\n" + "\n".join(f"- {p}" for p in file_lines) + "\n\n"
            
            if dep_lines:
                block += "Dependencies: " + ", ".join(dep_lines[:20])
                if len(dep_lines) > 20:
                    block += f" (+{len(dep_lines) - 20} more)"
                block += "\n"
            
            if separator_line:
                block += separator_line + "\n"
            messages.append(HumanMessage(content=block.strip()))

    # 4) Include last edited file contents (full content; chunked).
    if project_context and project_context.get("recent_files"):
        recent_files = project_context.get("recent_files") or []
        if isinstance(recent_files, list) and recent_files:
            for idx, f in enumerate(recent_files, start=1):
                if not isinstance(f, dict):
                    continue
                path = str(f.get("path") or "").strip()
                content = f.get("content")
                if not path or content is None:
                    continue
                content_str = str(content)

                header = f"RECENTLY EDITED FILE {idx}/{len(recent_files)}: {path}\n"
                body = f"```\n{content_str}\n```\n"
                if separator_line:
                    body += f"{separator_line}\n"
                _append_chunked(
                    messages,
                    header=header,
                    body=body,
                    chunk_size=chunk_size,
                )

    # 5) If the user selected components, include their FULL source (no truncation).
    if selected_components:
        total_selected = len(selected_components)

        for idx, comp in enumerate(selected_components, start=1):
            variant_name = (
                comp.get("variantName")
                or comp.get("name")
                or comp.get("title")
                or comp.get("id")
                or f"Component {idx}"
            )

            category = comp.get("category")
            style = comp.get("style")
            theme = comp.get("theme")
            layout = comp.get("layout")
            visual_density = comp.get("visualDensity")
            description = (comp.get("description") or "")

            react_code = comp.get("reactCode") or comp.get("code") or ""
            offline_html = str(comp.get("offlineHtml") or "")

            meta_bits = [b for b in [category, style, theme, layout, visual_density] if b]
            meta_line = f" ({', '.join(meta_bits)})" if meta_bits else ""

            placeholder = "offlineHtml stored in structureJson"
            has_real_react = bool(react_code and placeholder not in str(react_code))

            comp_id = comp.get("id")
            header = f"USER SELECTED COMPONENT {idx}/{total_selected}: @{variant_name}{meta_line}"
            if comp_id:
                header += f" (id={comp_id})"
            header += "\n"
            if description:
                header += f"Description: {description}\n"

            if has_real_react:
                body = f"```tsx\n{react_code}\n```\n"
            elif offline_html:
                body = f"```html\n{offline_html}\n```\n"
            else:
                body = "(No component source provided)\n"

            if separator_line:
                body += f"{separator_line}\n"

            _append_chunked(
                messages,
                header=header,
                body=body,
                chunk_size=chunk_size,
            )

    # Final user prompt (after any component context messages)
    if reference_images:
        parts: List[Dict[str, Any]] = []
        instruction = (
            "REFERENCE IMAGES PROVIDED\n"
            "These images are user-provided visual references. Recreate the overall layout and structure as closely as possible, "
            "including spacing, typography, alignment, and section ordering, while staying consistent with the existing design system and styling patterns in this project.\n\n"
            "User prompt:\n"
            f"{prompt}"
        )
        parts.append({"type": "text", "text": instruction})

        valid_images = 0
        for img in reference_images:
            if not isinstance(img, dict):
                continue
            # Support both data_url (base64) and gcs_url (GCS signed URL)
            url = str(img.get("data_url") or img.get("gcs_url") or "").strip()
            if not url:
                continue
            parts.append({"type": "image_url", "image_url": {"url": url}})
            valid_images += 1

        # If nothing was usable, fall back to text-only.
        if valid_images:
            messages.append(HumanMessage(content=parts))
        else:
            messages.append(HumanMessage(content=prompt))
    else:
        messages.append(HumanMessage(content=prompt))
    return messages
