from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional
from src.functions.extraction import process_component_capture
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from src.config.settings import Config
from urllib.parse import urlparse
from src.database.client import db
from src.middleware import get_current_user
from prisma import Json
import json
import re
import html as html_lib
from datetime import datetime, timezone
import logging
import traceback

logger = logging.getLogger(__name__)

router = APIRouter()

class ExtensionCaptureRequest(BaseModel):
    type: str  # "GLOBAL_SCAN", "COMPONENT_CAPTURE", "WEBSITE_TEMPLATE_CAPTURE"
    data: Dict[str, Any]
    # Legacy field from early extension versions. We now derive the user from auth.
    user_id: Optional[str] = None
    url: str

@router.post("/api/extension/capture")
async def capture_from_extension(
    request: ExtensionCaptureRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Handle data captured from the Chrome Extension.
    """
    uploaded_blob_name: Optional[str] = None

    try:
        authed_user_id = current_user.get("user_id")
        if not authed_user_id:
            raise HTTPException(status_code=401, detail="Not authenticated")

        logger.info(f"📥 Received Extension Capture: {request.type} from {request.url}")
        
        # 1. Ensure Website exists
        # from urllib.parse import urlparse
        # domain = urlparse(request.url).netloc
        
        # website = await db.website.find_unique(where={"domain": domain})
        domain = urlparse(request.url).netloc
        
        website = await db.website.find_unique(where={"domain": domain})
        if not website:
            await db.website.create(data={
                "domain": domain,
                "name": request.data.get("meta", {}).get("title", domain)
            })
            
        if request.type == "GLOBAL_SCAN":
            # Global Scan logic temporarily disabled/removed as per request
            pass
            
            return {"status": "success", "id": None, "type": "design_system"}
            
        elif request.type == "COMPONENT_CAPTURE":
            # --- LIMIT CHECK ---
            user = await db.user.find_unique(where={"id": authed_user_id})
            if not user:
                raise HTTPException(status_code=404, detail="User not found")
                
            # Handler plan enum/string
            plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
            logger.info(f"👤 User: {user.email} (ID: {authed_user_id}) Plan: {plan_value}")
            
            if plan_value == "FREE":
                from src.config.pricing import FREE_COMPONENT_CAPTURE_LIMIT
                limit = FREE_COMPONENT_CAPTURE_LIMIT
                
                current_count = await db.user_components.count(where={"userId": authed_user_id})
                logger.info(f"📊 Capture Count: {current_count}/{limit}")
                
                if current_count >= limit:
                    logger.warning(f"⛔️ Limit reached for user {authed_user_id}")
                    raise HTTPException(
                        status_code=403,
                        detail=f"Free plan capture limit reached ({limit}). Upgrade to Pro for unlimited captures."
                    )
            # -------------------

            # Process Component
            component_data = request.data.get("component", {})
            screenshot = component_data.get("screenshot")
            formatted_spec = component_data.get("formattedSpec")
            offline_html = component_data.get("offlineHtml")
            component_name = (
                component_data.get("name")
                or request.data.get("meta", {}).get("name")
                or "captured_component"
            )
            
            # Remove data:image/png;base64, prefix if present
            screenshot_base64_clean = screenshot
            if screenshot and "base64," in screenshot:
                screenshot_base64_clean = screenshot.split("base64,")[1]

            # Upload to GCP if enabled
            from src.services.storage import storage_service
            if storage_service.is_gcp_enabled() and screenshot:
                logger.info("Uploading screenshot to GCP...")
                screenshot_url, uploaded_blob_name = storage_service.upload_screenshot(screenshot)
                if screenshot_url:
                    # Replace base64 with URL in the data to be saved
                    component_data["screenshot"] = screenshot_url
                    logger.info(f"Screenshot uploaded: {screenshot_url}")

            extracted_component = None
            embedding_vector = None

            # New flow: user-selected component capture sends offlineHtml + screenshot.
            # Store offlineHtml directly into Component.structureJson (and generate an embedding from text).
            if offline_html:
                logger.info("🧾 COMPONENT_CAPTURE (offlineHtml): storing captured HTML directly")

                # Heuristic text extraction for embeddings/search (no LLM required)
                try:
                    # Strip scripts/styles then tags
                    cleaned = re.sub(r"<script[\s\S]*?</script>", " ", offline_html, flags=re.IGNORECASE)
                    cleaned = re.sub(r"<style[\s\S]*?</style>", " ", cleaned, flags=re.IGNORECASE)
                    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
                    cleaned = html_lib.unescape(cleaned)
                    cleaned = re.sub(r"\s+", " ", cleaned).strip()
                except Exception:
                    cleaned = ""

                # Create semantic text for embedding
                semantic_text = f"{component_name}. {domain}. {cleaned[:2000]}".strip()

                logger.info("embeddings generation (offlineHtml)...")
                try:
                    embeddings = GoogleGenerativeAIEmbeddings(
                        model="models/text-embedding-004",
                        google_api_key=Config.GEMINI_API_KEY,
                    )
                    embedding_vector = embeddings.embed_query(semantic_text)
                except Exception as embed_err:
                    logger.error(f"⚠️ Embedding failed (non-fatal): {embed_err}")
                    embedding_vector = None

                has_image = "<img" in offline_html.lower()
                has_form = "<form" in offline_html.lower()
                has_video = ("<video" in offline_html.lower()) or ("youtube" in offline_html.lower())

                logger.info(f"💾 Saving captured component (offlineHtml) to components for user {request.user_id}...")
                component = await db.component.create(
                    data={
                        "category": "FEATURE",
                        "layout": "CENTER",
                        "style": "MINIMAL",
                        "theme": "LIGHT",
                        "screenshot": component_data.get("screenshot"),
                        "variantName": component_name,
                        "visualDensity": "MEDIUM",
                        "hasImage": has_image,
                        "hasVideo": has_video,
                        "hasForm": has_form,
                        "hasBackgroundPattern": False,
                        "reactCode": "// Captured HTML component (offlineHtml stored in structureJson)",
                        "structureJson": Json(
                            {
                                "offlineHtml": offline_html,
                                "sourceUrl": component_data.get("sourceUrl") or request.url,
                                "capturedAt": datetime.now(timezone.utc).isoformat(),
                            }
                        ),
                        "propsDefinition": Json([]),
                        "description": (cleaned[:500] if cleaned else f"Captured component: {component_name}"),
                        "tags": [],
                        "userId": authed_user_id,
                    }
                )

                if embedding_vector:
                    await db.execute_raw(
                        'UPDATE "components" SET "embedding" = $1::vector WHERE "id" = $2',
                        embedding_vector,
                        component.id,
                    )

                await db.user_components.create(
                    data={
                        "userId": authed_user_id,
                        "componentId": component.id,
                    }
                )

                return {"status": "success", "id": component.id, "type": "component"}

            # Legacy flow: screenshot + formattedSpec -> LLM extraction -> reactCode + metadata
            logger.info("🧠 invoking LLM for component extraction...")
            extracted_component = await process_component_capture(
                screenshot_base64=screenshot_base64_clean,
                formatted_spec=formatted_spec
            )

            if isinstance(extracted_component, dict):
                logger.debug(
                    "Extracted component via LLM",
                    extra={
                        "category": extracted_component.get("category"),
                        "layout": extracted_component.get("layout"),
                        "variant_name": extracted_component.get("variant_name"),
                    },
                )
            else:
                logger.warning(
                    "Extracted component via LLM (unexpected type)",
                    extra={"type": type(extracted_component).__name__},
                )
            
            # Generate embedding from description
            logger.info("embeddings generation...")
            try:
                embeddings = GoogleGenerativeAIEmbeddings(
                    model="models/text-embedding-004",
                    google_api_key=Config.GEMINI_API_KEY
                )
                
                # Create semantic text for embedding (combining category, layout, and description)
                semantic_text = f"{extracted_component.get('category', 'FEATURE')} component. {extracted_component.get('description', '')}"
                embedding_vector = embeddings.embed_query(semantic_text)
            except Exception as embed_err:
                 logger.error(f"⚠️ Embedding failed (non-fatal): {embed_err}")
                 embedding_vector = None
            
            # Save to DB with granular taxonomy
            logger.info(f"💾 Saving component to DB for user {request.user_id}...")
            component = await db.component.create(data={
                # Granular classification
                "category": extracted_component.get("category", "FEATURE"),
                "layout": extracted_component.get("layout", "CENTER"),
                "style": extracted_component.get("style", "MINIMAL"),  # Default style
                "theme": extracted_component.get("theme", "LIGHT"),    # Default theme
                "screenshot": component_data.get("screenshot"),
                "variantName": extracted_component.get("variant_name", "generated_component"),
                "visualDensity": extracted_component.get("visual_density", "MEDIUM"),
                
                # Feature Flags
                "hasImage": extracted_component.get("has_image", False),
                "hasVideo": extracted_component.get("has_video", False),
                "hasForm": extracted_component.get("has_form", False),
                "hasBackgroundPattern": extracted_component.get("has_background_pattern", False),
                
                # Artifacts
                "reactCode": extracted_component.get("react_code", "// Code generation failed"),
                # Prisma Json fields expect native dict/list values (not JSON strings)
                "structureJson": Json(component_data or {}),  # Save original payload
                "propsDefinition": Json(extracted_component.get("props_definition") or []),
                
                "description": extracted_component.get("description", "No description generated"),
                "tags": extracted_component.get("tags", []),
                "userId": authed_user_id,
            })
            logger.info(f"✅ Component saved successfully! ID: {component.id}")
            
            # Update embedding using raw SQL if needed
            if embedding_vector:
                await db.execute_raw(
                    'UPDATE "components" SET "embedding" = $1::vector WHERE "id" = $2',
                    embedding_vector,
                    component.id
                )
            
            # Link component to user via UserComponent join table
            await db.user_components.create(data={
                "userId": authed_user_id,
                "componentId": component.id
            })
            logger.info(f"✅ Linked component {component.id} to user {request.user_id}")

            return {"status": "success", "id": component.id, "type": "component"}

        elif request.type == "WEBSITE_TEMPLATE_CAPTURE":
            user = await db.user.find_unique(where={"id": authed_user_id})
            if not user:
                raise HTTPException(status_code=404, detail="User not found")

            template_data = request.data.get("template", {})
            label = template_data.get("label") or request.data.get("meta", {}).get("name") or "CapturedTemplate"
            html = template_data.get("html")
            if not html:
                raise HTTPException(status_code=400, detail="Missing template.html")

            screenshot_value = template_data.get("screenshot")
            if screenshot_value:
                from src.services.storage import storage_service
                if storage_service.is_gcp_enabled():
                    try:
                        logger.info("Uploading template screenshot to GCP...")
                        uploaded_url, template_blob_name = storage_service.upload_screenshot(screenshot_value)
                        if uploaded_url:
                            screenshot_value = uploaded_url
                            uploaded_blob_name = template_blob_name
                            logger.info(f"Template screenshot uploaded: {uploaded_url}")
                    except Exception as upload_err:
                        logger.error(f"⚠️ Template screenshot upload failed (non-fatal): {upload_err}")

            created = await db.websitetemplate.create(data={
                "label": label,
                "html": html,
                "description": template_data.get("description"),
                "theme": template_data.get("theme"),
                "design": template_data.get("design"),
                "style": template_data.get("style"),
                "colorPalette": Json(template_data.get("colorPalette")) if template_data.get("colorPalette") is not None else None,
                "typography": Json(template_data.get("typography")) if template_data.get("typography") is not None else None,
                "vectorHints": Json(template_data.get("vectorHints")) if template_data.get("vectorHints") is not None else None,
                "industries": template_data.get("industries") or [],
                "tags": template_data.get("tags") or [],
                "sourceUrl": template_data.get("sourceUrl") or request.url,
                "screenshot": screenshot_value,
            })

            return {"status": "success", "id": created.id, "type": "website_template"}
        
        else:
            raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        logger.error(f"❌ Error processing capture: {e}\n{traceback.format_exc()}")

        # Cleanup uploaded screenshot if it exists and we failed after upload.
        if uploaded_blob_name:
            try:
                from src.services.storage import storage_service

                logger.info(f"🧹 Cleaning up orphan screenshot: {uploaded_blob_name}")
                storage_service.delete_file(uploaded_blob_name)
            except Exception as del_err:
                logger.error(f"Failed to cleanup screenshot: {del_err}")

        raise HTTPException(status_code=500, detail=str(e))


@router.get("/api/extension/me")
async def extension_me(current_user: dict = Depends(get_current_user)):
    """Return authenticated user info for the browser extension."""
    return {
        "authenticated": True,
        "user": {
            "id": current_user.get("user_id"),
            "email": current_user.get("email"),
            "name": current_user.get("name"),
            "plan": current_user.get("plan"),
        },
    }