import asyncio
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
from prisma import Json

from src.config.settings import Config
from src.database.client import db
from src.services.storage import storage_service
from src.services.website_template_scraper import ScrapeSession

logger = logging.getLogger(__name__)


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

    # Keep tokens bounded: feed only a slice.
    html_slice = (html or "")[:12000]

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
) -> str:
    urls_list = [u.strip() for u in urls if u and u.strip()]
    concurrency = max(1, min(int(concurrency or 5), 25))

    run = await db.websitetemplatescraperun.create(
        data={
            "createdByUserId": created_by_user_id,
            "status": "PENDING",
            "concurrency": concurrency,
            "totalTasks": len(urls_list),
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
    run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
    if not run:
        return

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

    semaphore = asyncio.Semaphore(max(1, int(run.concurrency or 5)))

    embeddings = None
    if Config.GEMINI_API_KEY:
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
                # Refresh task row
                task = await db.websitetemplatescrapetask.find_unique(where={"id": task_id})
                if not task:
                    return

                # Stop early if run cancelled
                current_run = await db.websitetemplatescraperun.find_unique(where={"id": run_id})
                if current_run and current_run.status == "CANCELLED":
                    await db.websitetemplatescrapetask.update(
                        where={"id": task_id},
                        data={
                            "status": "CANCELLED",
                            "completedAt": _utcnow(),
                        },
                    )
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
                    result = await session.scrape(task.url)

                    # Dedupe: if same URL already exists with same content hash, don't create a new row.
                    html_sha_pre = _sha256_hex(result.html)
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

                    preview = result.html[:8000]

                    structured = {}
                    try:
                        # Non-blocking-ish: if it fails, continue.
                        structured = await _ai_structured_metadata(html=result.html, url=task.url, title=label)
                    except Exception:
                        structured = {}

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

                    # Optional embedding
                    if embeddings is not None:
                        try:
                            cleaned = _clean_text_for_embedding(result.html)
                            semantic = f"{label}. {task.url}. {cleaned}".strip()
                            embedding_vector = embeddings.embed_query(semantic)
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

        await asyncio.gather(*(handle_task(t.id) for t in pending))

    # Finalize run
    tasks_after = await db.websitetemplatescrapetask.find_many(where={"runId": run_id})
    succeeded = sum(1 for t in tasks_after if t.status == "SUCCEEDED")
    failed = sum(1 for t in tasks_after if t.status == "FAILED")

    status = "COMPLETED" if failed == 0 else "FAILED"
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
    await _log(run_id, None, "INFO", f"Run finished: status={status} succeeded={succeeded} failed={failed}")
