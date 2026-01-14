import asyncio
import base64
import html as html_lib
import logging
import re
import json
import hashlib
import os
from datetime import datetime, timezone
from typing import Iterable, Optional
from urllib.parse import urlparse

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_google_vertexai import VertexAIEmbeddings
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field
from typing import Literal, Any, Dict
from prisma import Json

from src.config.settings import Config
from src.database.client import db
from src.services.storage import storage_service
from src.services.website_template_scraper import ScrapeSession

logger = logging.getLogger(__name__)

# Track active executors to prevent redundant background tasks for the same run.
_RUNNING_EXECUTORS: set[str] = set()


def _utcnow():
    return datetime.now(timezone.utc)


def _clean_text_for_embedding(html: str, *, limit: int = 2000) -> str:
    if not html:
        return ""
    cleaned = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.IGNORECASE)
    cleaned = re.sub(r"<style[\s\S]*?</style>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html_lib.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:limit]


def _sha256_hex(text: str) -> str:
    data = (text or "").encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _normalize_url(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""

    # Clean up common paste issues (e.g., "https://https://example.com" or backslashes)
    s = s.replace("\\", "")  # Remove backslashes
    # Fix double protocols like "https://https://example.com" or "http://https://example.com"
    if s.count("://") > 1:
        # Find the last occurrence of :// and use everything from the last http/https
        import re
        match = re.search(r'(https?://[^/]+.*?)$', s)
        if match:
            s = match.group(1)

    # Allow people to paste domains like "example.com".
    parsed = urlparse(s)
    if not parsed.scheme:
        s = f"https://{s}"
        parsed = urlparse(s)

    # Basic validation to prevent Playwright "Cannot navigate to invalid URL".
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")
    if not parsed.netloc:
        raise ValueError("Invalid URL")
    return s


def _extract_json_object(text: str) -> dict:
    if not text:
        return {}
    s = text.strip()
    # Strip common markdown fences
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s)
        s = s.strip()
    # Attempt to isolate first JSON object
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        s = s[start : end + 1]
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


_SCRAPED_CSS_STYLE_RE = re.compile(
    r"<style\b[^>]*id=\"__lua_scraped_css__\"[^>]*>[\s\S]*?</style\s*>",
    flags=re.IGNORECASE,
)


def _strip_inlined_scraped_css(html: str) -> str:
    """Remove the scraper-injected CSS block from HTML.

    This keeps preview fidelity (stored HTML can include CSS), while ensuring:
    - dedupe/hash is stable and not dominated by CSS
    - AI extraction sees mostly DOM/content, not megabytes of CSS
    - htmlPreview contains useful body content
    """
    if not html:
        return html
    return _SCRAPED_CSS_STYLE_RE.sub("", html)


def _get_ai_input_token_budget() -> int:
    # User-requested range is ~10k–20k tokens. Default to 20k.
    raw = os.getenv("ADMIN_SCRAPE_AI_INPUT_TOKENS", "20000")
    try:
        v = int(raw)
    except Exception:
        v = 20000
    return max(1000, min(v, 20000))


def _approx_chars_for_tokens(tokens: int) -> int:
    # Rough heuristic: ~4 chars/token for English-like text.
    return int(tokens) * 4


def _clip_text(value: str, *, max_len: int) -> str:
    s = (value or "").strip()
    if not s:
        return ""
    if len(s) <= max_len:
        return s
    return s[: max(0, max_len - 1)].rstrip() + "…"


def _build_embedding_document(
    *,
    label: str,
    url: str,
    structured: dict,
    design_capture: dict,
    merged_tags: list[str],
) -> str:
    """Build the only text we embed.

    Requirement: embed metadata in a deterministic document format (not raw HTML).
    """

    def add_line(lines: list[str], key: str, value: str) -> None:
        v = (value or "").strip()
        if v:
            lines.append(f"{key}: {v}")

    def add_list(lines: list[str], key: str, items: list[str]) -> None:
        cleaned: list[str] = []
        seen: set[str] = set()
        for it in items or []:
            if not isinstance(it, str):
                continue
            s = it.strip()
            if not s or s in seen:
                continue
            seen.add(s)
            cleaned.append(s)
        if cleaned:
            lines.append(f"{key}: {', '.join(cleaned)}")

    def add_json(lines: list[str], key: str, obj: dict) -> None:
        if not isinstance(obj, dict) or not obj:
            return
        try:
            lines.append(f"{key}: {json.dumps(obj, sort_keys=True, ensure_ascii=False)}")
        except Exception:
            return

    lines: list[str] = []

    add_line(lines, "label", label)
    add_line(lines, "source_url", url)

    # Primary structured metadata (legacy fields)
    if isinstance(structured, dict):
        add_line(lines, "description", _clip_text(str(structured.get("description") or ""), max_len=800))
        add_line(lines, "theme", str(structured.get("theme") or "").strip())
        add_line(lines, "design", str(structured.get("design") or "").strip())
        add_line(lines, "style", str(structured.get("style") or "").strip())
        industries = structured.get("industries")
        if isinstance(industries, list):
            add_list(lines, "industries", industries)
        color_palette = structured.get("colorPalette")
        if isinstance(color_palette, dict):
            add_json(lines, "color_palette", color_palette)
        typography = structured.get("typography")
        if isinstance(typography, dict):
            add_json(lines, "typography", typography)

    # Strict design_capture metadata (the new schema)
    if isinstance(design_capture, dict) and design_capture:
        add_line(lines, "category", str(design_capture.get("category") or "").strip())
        add_line(lines, "layout", str(design_capture.get("layout") or "").strip())
        add_line(lines, "style_family", str(design_capture.get("style") or "").strip())
        add_line(lines, "theme_mode", str(design_capture.get("theme") or "").strip())
        add_line(lines, "variant_name", str(design_capture.get("variant_name") or "").strip())
        add_line(lines, "visual_density", str(design_capture.get("visual_density") or "").strip())

        # Booleans as explicit text for embeddings.
        for k in ("has_image", "has_video", "has_form", "has_background_pattern"):
            if k in design_capture:
                lines.append(f"{k}: {bool(design_capture.get(k))}")

        add_line(
            lines,
            "visual_description",
            _clip_text(str(design_capture.get("visual_description") or ""), max_len=1200),
        )
        add_line(
            lines,
            "structure_description",
            _clip_text(str(design_capture.get("structure_description") or ""), max_len=1200),
        )

        dc_tags = design_capture.get("tags")
        if isinstance(dc_tags, list):
            add_list(lines, "design_capture_tags", dc_tags)

    # Final merged tags used for filtering.
    add_list(lines, "tags", merged_tags)

    return "\n".join(lines).strip()


class DesignCaptureEmbedSchema(BaseModel):
    category: Literal[
        "HERO",
        "FEATURE",
        "CTA",
        "SOCIAL_PROOF",
        "NAV",
        "FOOTER",
        "PRICING",
        "FAQ",
    ]
    layout: Literal[
        "CENTER",
        "SPLIT_LEFT",
        "SPLIT_RIGHT",
        "GRID_2",
        "GRID_3",
        "GRID_4",
        "BENTO",
        "LIST",
        "MASONRY",
        "OTHER",
    ]
    style: Literal[
        "MINIMAL",
        "CORPORATE",
        "NEOBRUTALISM",
        "GLASSMORPHIC",
        "WEB3_FUTURISTIC",
        "CLASSIC",
    ]
    theme: Literal["LIGHT", "DARK", "BOTH"]
    variant_name: str
    visual_density: Literal["LOW", "MEDIUM", "HIGH"]
    has_image: bool
    has_video: bool
    has_form: bool
    has_background_pattern: bool
    visual_description: str
    structure_description: str
    tags: list[str] = Field(default_factory=list)


def _load_prompt_file(rel_path_from_src: str) -> str:
    # rel_path_from_src example: "functions/prompts/design_capture_to_embed.txt"
    here = os.path.dirname(__file__)
    src_root = os.path.abspath(os.path.join(here, ".."))
    prompt_path = os.path.join(src_root, rel_path_from_src)
    with open(prompt_path, "r", encoding="utf-8") as f:
        return f.read()


async def _ai_design_capture_metadata(
    *,
    html: str,
    url: str,
    title: str,
    screenshot_png: Optional[bytes],
) -> dict:
    """Extract strict UI metadata (category/layout/style/etc) from screenshot + page HTML.

    This uses the user-provided classification prompt (stored in design_capture_to_embed.txt)
    and feeds a larger slice of the page content (10k–20k token budget).
    """
    if not Config.GEMINI_API_KEY:
        return {}

    enabled = (os.getenv("ADMIN_SCRAPE_ENABLE_AI_METADATA", "true").lower() in ("1", "true", "yes"))
    if not enabled:
        return {}

    # Use the same model setting as other scrape enrichment.
    model = ChatGoogleGenerativeAI(
        model=Config.MODEL_NAME or "gemini-2.0-flash",
        google_api_key=Config.GEMINI_API_KEY,
        temperature=0.2,
    )

    token_budget = _get_ai_input_token_budget()
    max_chars = _approx_chars_for_tokens(token_budget)
    # Cap to avoid accidentally sending megabytes.
    max_chars = min(max_chars, 200_000)
    html_slice = (html or "")[:max_chars]

    system_instruction = _load_prompt_file("functions/prompts/design_capture_to_embed.txt")

    # IMPORTANT: Keep this message as *inputs only*. The instruction prompt is used verbatim.
    user_text = (
        f"URL: {url}\n"
        f"Title: {title}\n\n"
        "Generated React + Tailwind code that replicates the screenshot:\n"
        "```\n"
        f"{html_slice}\n"
        "```\n"
    )

    content_parts: list[dict] = [{"type": "text", "text": user_text}]
    if screenshot_png:
        screenshot_b64 = base64.b64encode(screenshot_png).decode("utf-8")
        content_parts.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"},
            }
        )

    try:
        resp = await model.ainvoke([("system", system_instruction), HumanMessage(content=content_parts)])
        content = getattr(resp, "content", None) or ""
        obj = _extract_json_object(str(content))
        if not isinstance(obj, dict):
            return {}

        # Validate against schema; if invalid, discard (non-fatal).
        try:
            DesignCaptureEmbedSchema.model_validate(obj)
        except Exception:
            return {}

        return obj
    except Exception:
        return {}


async def _ai_structured_metadata(*, html: str, url: str, title: str) -> dict:
    if not Config.GEMINI_API_KEY:
        return {}

    enabled = (os.getenv("ADMIN_SCRAPE_ENABLE_AI_METADATA", "true").lower() in ("1", "true", "yes"))
    if not enabled:
        return {}

    model = ChatGoogleGenerativeAI(
        model=Config.MODEL_NAME or "gemini-2.0-flash",
        google_api_key=Config.GEMINI_API_KEY,
        temperature=0.2,
    )

    # Keep tokens bounded: feed a larger slice per user request.
    token_budget = _get_ai_input_token_budget()
    max_chars = _approx_chars_for_tokens(token_budget)
    max_chars = min(max_chars, 200_000)
    html_slice = (html or "")[:max_chars]

    prompt = (
        "You are extracting structured design metadata for a webpage template library. "
        "Return ONLY valid JSON (no markdown).\n\n"
        "Fields:\n"
        "- description: short 1-2 sentence description\n"
        "- theme: short string (e.g., 'modern', 'minimal', 'bold')\n"
        "- design: short string\n"
        "- style: short string\n"
        "- industries: array of strings (0-5)\n"
        "- tags: array of strings (0-10)\n"
        "- colorPalette: object with optional keys {primary, secondary, background, text, accent} as hex strings when possible\n"
        "- typography: object with optional keys {headingFont, bodyFont, notes} (strings)\n"
        "- vectorHints: object for any UI/layout hints (strings/arrays)\n\n"
        f"URL: {url}\n"
        f"Title: {title}\n\n"
        "HTML (truncated):\n"
        f"{html_slice}\n"
    )

    try:
        resp = await model.ainvoke(prompt)
        content = getattr(resp, "content", None) or ""
        return _extract_json_object(str(content))
    except Exception:
        return {}


async def _log(run_id: str, task_id: Optional[str], level: str, message: str) -> None:
    try:
        await db.websitetemplatescrapelog.create(
            data={
                "runId": run_id,
                "taskId": task_id,
                "level": level,
                "message": message,
            }
        )
    except Exception as e:
        logger.warning("Failed to write scrape log: %s", e)


async def create_run(
    *,
    created_by_user_id: str,
    urls: Iterable[str],
    concurrency: int,
    include_media: bool = False,
) -> str:
    urls_list: list[str] = []
    for u in urls:
        if not u or not str(u).strip():
            continue
        urls_list.append(_normalize_url(str(u)))
    concurrency = max(1, min(int(concurrency or 5), 25))

    run = await db.websitetemplatescraperun.create(
        data={
            "createdByUserId": created_by_user_id,
            "status": "PENDING",
            "concurrency": concurrency,
            "totalTasks": len(urls_list),
            "includeMedia": bool(include_media),
        }
    )

    if urls_list:
        await db.websitetemplatescrapetask.create_many(
            data=[
                {
                    "runId": run.id,
                    "url": url,
                    "status": "PENDING",
                }
                for url in urls_list
            ]
        )

    await _log(run.id, None, "INFO", f"Run created with {len(urls_list)} URLs; concurrency={concurrency}")
    return run.id


def start_run_background(run_id: str) -> None:
    asyncio.create_task(execute_run(run_id))


async def execute_run(run_id: str) -> None:
    if run_id in _RUNNING_EXECUTORS:
        logger.info(f"Run {run_id} already has an active executor; skipping")
        return

    _RUNNING_EXECUTORS.add(run_id)
    try:
        run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
        if not run:
            logger.warning(f"Run {run_id} not found; exiting executor")
            return

        # If already cancelled, don't start.
        if run.status == "CANCELLED":
            logger.info(f"Run {run_id} is CANCELLED; exiting executor early")
            return

        logger.info(f"Starting executor for run {run_id} (status={run.status})")

        await db.websitetemplatescraperun.update(
            where={"id": run_id},
            data={
                "status": "RUNNING",
                "startedAt": _utcnow(),
            },
        )
        await _log(run_id, None, "INFO", "Run started")

        tasks = await db.websitetemplatescrapetask.find_many(where={"runId": run_id})
        pending = [t for t in tasks if t.status in ("PENDING", "FAILED")]

        concurrency_val = max(1, int(run.concurrency or 5))
        semaphore = asyncio.Semaphore(concurrency_val)

        embeddings = None
        ai_provider = (Config.AI_PROVIDER or "gemini").lower()

        if ai_provider == "vertexai":
            try:
                embeddings = VertexAIEmbeddings(
                    model_name="text-embedding-004",
                    project=Config.VERTEXAI_PROJECT,
                    location=Config.VERTEXAI_LOCATION,
                )
            except Exception as e:
                await _log(run_id, None, "WARN", f"Vertex embeddings init failed; continuing without embeddings: {e}")
                embeddings = None
        elif Config.GEMINI_API_KEY:
            try:
                embeddings = GoogleGenerativeAIEmbeddings(
                    model="models/text-embedding-004",
                    google_api_key=Config.GEMINI_API_KEY,
                )
            except Exception as e:
                await _log(run_id, None, "WARN", f"Embeddings init failed; continuing without embeddings: {e}")
                embeddings = None

        async with ScrapeSession() as session:

            async def handle_task(task_id: str) -> None:
                async with semaphore:
                    # RE-CHECK status and cancellation immediately after acquiring the slot.
                    current_run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
                    if not current_run or current_run.status == "CANCELLED":
                        await db.websitetemplatescrapetask.update(
                            where={"id": task_id},
                            data={"status": "CANCELLED", "completedAt": _utcnow()}
                        )
                        return

                    # RE-FETCH task to ensure it's still pending (atomic claim test)
                    task = await db.websitetemplatescrapetask.find_unique(where={"id": task_id})
                    if not task or task.status not in ("PENDING", "FAILED"):
                        return

                    await db.websitetemplatescrapetask.update(
                        where={"id": task_id},
                        data={
                            "status": "RUNNING",
                            "startedAt": _utcnow(),
                            "attemptCount": int(task.attemptCount or 0) + 1,
                            "error": None,
                        },
                    )

                    await _log(run_id, task_id, "INFO", f"Scraping {task.url}")

                try:
                    include_media = bool(getattr(current_run, "includeMedia", False))
                    result = await session.scrape(task.url, strip_media=(not include_media))

                    # Use a CSS-stripped variant for hashing/previews/AI so injected CSS doesn't swamp content.
                    html_for_ai = _strip_inlined_scraped_css(result.html)

                    # Dedupe: if same URL already exists with same content hash, don't create a new row.
                    html_sha_pre = _sha256_hex(html_for_ai)
                    existing = await db.query_first(
                        'SELECT "id" FROM "website_templates" WHERE "sourceUrl" = $1 AND "htmlSha256" = $2 LIMIT 1',
                        task.url,
                        html_sha_pre,
                    )
                    if existing and existing.get("id"):
                        existing_id = existing.get("id")
                        await _log(run_id, task_id, "INFO", f"Duplicate detected (same URL + sha); reusing templateId={existing_id}")
                        await db.websitetemplatescrapetask.update(
                            where={"id": task_id},
                            data={
                                "status": "SUCCEEDED",
                                "completedAt": _utcnow(),
                                "websiteTemplateId": existing_id,
                                "htmlStorageKey": None,
                                "screenshotStorageKey": None,
                            },
                        )
                        return

                    gcs_enabled = storage_service.is_gcp_enabled()
                    html_key = None
                    html_size = None
                    html_sha = html_sha_pre
                    html_db = None

                    if gcs_enabled:
                        html_key, html_size, html_sha = storage_service.upload_text(
                            result.html,
                            folder="website-templates/html",
                            extension="html",
                        )
                        if not html_key:
                            raise RuntimeError("Failed to upload HTML to GCS")
                    else:
                        # Local/dev fallback: keep HTML in the DB legacy column.
                        html_db = result.html
                        await _log(
                            run_id,
                            task_id,
                            "WARN",
                            "GCS not configured; storing HTML in DB (legacy WebsiteTemplate.html)",
                        )

                    screenshot_key = None
                    screenshot_signed_url = None
                    if gcs_enabled and result.screenshot_png:
                        screenshot_key = storage_service.upload_bytes(
                            result.screenshot_png,
                            storage_key=f"website-templates/screenshots/{urlparse(task.url).netloc}/{task_id}.png",
                            content_type="image/png",
                        )
                        if screenshot_key:
                            try:
                                from datetime import timedelta

                                bucket = storage_service.client.bucket(storage_service.bucket_name)
                                blob = bucket.blob(screenshot_key)
                                screenshot_signed_url = blob.generate_signed_url(
                                    version="v4",
                                    expiration=timedelta(days=7),
                                    method="GET",
                                )
                            except Exception:
                                screenshot_signed_url = None

                    title = (result.title or "").strip() or urlparse(task.url).netloc
                    label = title[:120]

                    # Preview should prioritize body/content (avoid leading injected CSS).
                    preview = html_for_ai[:8000]

                    structured = {}
                    try:
                        # Non-blocking-ish: if it fails, continue.
                        structured = await _ai_structured_metadata(html=html_for_ai, url=task.url, title=label)
                    except Exception:
                        structured = {}

                    design_capture = {}
                    try:
                        # Additional strict UI metadata extraction using screenshot + HTML.
                        design_capture = await _ai_design_capture_metadata(
                            html=html_for_ai,
                            url=task.url,
                            title=label,
                            screenshot_png=result.screenshot_png,
                        )
                    except Exception:
                        design_capture = {}

                    description = structured.get("description") if isinstance(structured, dict) else None
                    theme = structured.get("theme") if isinstance(structured, dict) else None
                    design = structured.get("design") if isinstance(structured, dict) else None
                    style = structured.get("style") if isinstance(structured, dict) else None
                    industries = structured.get("industries") if isinstance(structured, dict) else None
                    tags = structured.get("tags") if isinstance(structured, dict) else None
                    color_palette = structured.get("colorPalette") if isinstance(structured, dict) else None
                    typography = structured.get("typography") if isinstance(structured, dict) else None
                    vector_hints = structured.get("vectorHints") if isinstance(structured, dict) else None

                    if not isinstance(industries, list):
                        industries = []
                    if not isinstance(tags, list):
                        tags = []
                    if not isinstance(color_palette, dict):
                        color_palette = {}
                    if not isinstance(typography, dict):
                        typography = {}
                    if not isinstance(vector_hints, dict):
                        vector_hints = {}

                    # Store the design-capture output inside vectorHints to avoid breaking existing
                    # WebsiteTemplate fields (theme/design/style/colorPalette/typography).
                    if isinstance(design_capture, dict) and design_capture:
                        vector_hints = {**vector_hints, "design_capture": design_capture}

                        # Merge tags for filtering/discovery.
                        extra_tags = design_capture.get("tags")
                        if isinstance(extra_tags, list):
                            merged = []
                            seen = set()
                            for t in (tags or []) + extra_tags:
                                if not isinstance(t, str):
                                    continue
                                s = t.strip()
                                if not s or s in seen:
                                    continue
                                seen.add(s)
                                merged.append(s)
                            tags = merged

                    # Build and store the exact embedding document (for debugging / reproducibility).
                    # Embeddings are generated from this document ONLY (no raw HTML).
                    embedding_document = _build_embedding_document(
                        label=label,
                        url=task.url,
                        structured=structured if isinstance(structured, dict) else {},
                        design_capture=design_capture if isinstance(design_capture, dict) else {},
                        merged_tags=tags if isinstance(tags, list) else [],
                    )

                    created_template = await db.websitetemplate.create(
                        data={
                            "label": label,
                            "html": html_db,
                            "htmlStorageKey": html_key,
                            "htmlSizeBytes": html_size,
                            "htmlSha256": html_sha,
                            "htmlPreview": preview,
                            "description": description,
                            "theme": theme,
                            "design": design,
                            "style": style,
                            "colorPalette": Json(color_palette),
                            "typography": Json(typography),
                            "vectorHints": Json(vector_hints),
                            "industries": industries,
                            "tags": tags,
                            "sourceUrl": task.url,
                            "screenshot": screenshot_signed_url,
                        }
                    )

                    # Store the embedding document for debugging/repro (raw SQL to avoid Prisma client regen dependency).
                    if embedding_document:
                        try:
                            await db.execute_raw(
                                'UPDATE "website_templates" SET "embeddingDocument" = $1 WHERE "id" = $2',
                                embedding_document,
                                created_template.id,
                            )
                        except Exception as e:
                            await _log(
                                run_id,
                                task_id,
                                "WARN",
                                f"Failed to persist embeddingDocument (non-fatal): {e}",
                            )

                    # Optional embedding
                    if embeddings is not None:
                        try:
                            if not embedding_document:
                                raise RuntimeError("Embedding document was empty")

                            embedding_vector = embeddings.embed_query(embedding_document)
                            await db.execute_raw(
                                'UPDATE "website_templates" SET "embedding" = $1::vector WHERE "id" = $2',
                                embedding_vector,
                                created_template.id,
                            )
                        except Exception as e:
                            await _log(run_id, task_id, "WARN", f"Embedding generation failed (non-fatal): {e}")

                    await db.websitetemplatescrapetask.update(
                        where={"id": task_id},
                        data={
                            "status": "SUCCEEDED",
                            "completedAt": _utcnow(),
                            "htmlStorageKey": html_key,
                            "screenshotStorageKey": screenshot_key,
                            "websiteTemplateId": created_template.id,
                        },
                    )
                    await _log(run_id, task_id, "INFO", f"Succeeded; templateId={created_template.id}")

                    # Trigger Clone Agent to convert HTML to React/Tailwind components
                    # This runs in the background (fire-and-forget) for one-time conversion
                    try:
                        from src.services.clone_agent_runner import start_clone_agent_background
                        start_clone_agent_background(
                            template_id=created_template.id,
                            html=result.html,
                            screenshot_png=result.screenshot_png,
                            url=task.url,
                            title=label,
                            run_id=run_id,
                            task_id=task_id,
                        )
                        await _log(run_id, task_id, "INFO", "Clone agent started in background")
                    except Exception as clone_err:
                        # Clone failure is non-fatal; template is still usable with raw HTML
                        await _log(run_id, task_id, "WARN", f"Clone agent start failed (non-fatal): {clone_err}")

                except Exception as e:
                    await db.websitetemplatescrapetask.update(
                        where={"id": task_id},
                        data={
                            "status": "FAILED",
                            "completedAt": _utcnow(),
                            "error": str(e),
                        },
                    )
                    await _log(run_id, task_id, "ERROR", f"Failed: {e}")

            while True:
                # Get next batch of pending tasks
                logger.info(f"Checking for pending tasks in run {run_id}...")
                pending_batch = await db.websitetemplatescrapetask.find_many(
                    where={
                        "runId": run_id,
                        "status": "PENDING",
                    },
                    take=concurrency_val,
                )
                logger.info(f"Found {len(pending_batch)} pending tasks for run {run_id}")

                if not pending_batch:
                    break

                # Run batch
                await asyncio.gather(*(handle_task(t.id) for t in pending_batch))

        # Finalize run
        tasks_after = await db.websitetemplatescrapetask.find_many(where={"runId": run_id})
        succeeded = sum(1 for t in tasks_after if t.status == "SUCCEEDED")
        failed = sum(1 for t in tasks_after if t.status == "FAILED")
        pending_count = sum(1 for t in tasks_after if t.status == "PENDING" or t.status == "RUNNING")

        status = "COMPLETED"
        if failed > 0 or pending_count > 0:
            status = "FAILED"

        # If explicitly cancelled, keep that
        current_run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
        if current_run and current_run.status == "CANCELLED":
            status = "CANCELLED"

        await db.websitetemplatescraperun.update(
            where={"id": run_id},
            data={
                "status": status,
                "completedAt": _utcnow(),
                "succeededTasks": succeeded,
                "failedTasks": failed,
            },
        )
        await _log(
            run_id,
            None,
            "INFO",
            f"Scrape run finished: status={status} succeeded={succeeded} failed={failed}",
        )
    finally:
        if run_id in _RUNNING_EXECUTORS:
            _RUNNING_EXECUTORS.remove(run_id)
            logger.info(f"Executor for run {run_id} finished and removed from registry")
