from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional
from src.middleware import get_current_user
from src.middleware.rate_limit import rate_limit_middleware
from src.functions.extraction import process_component_capture
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from src.config.settings import Config
from urllib.parse import urlparse
from src.database.client import db
import json
import logging
import traceback

logger = logging.getLogger(__name__)

router = APIRouter()

class ExtensionCaptureRequest(BaseModel):
    type: str  # "GLOBAL_SCAN" or "COMPONENT_CAPTURE"
    data: Dict[str, Any]
    user_id: str
    url: str

@router.post("/api/extension/capture")
async def capture_from_extension(
    request: ExtensionCaptureRequest,
    current_user: dict = Depends(get_current_user),
    _: None = Depends(lambda r: rate_limit_middleware(r, "generate"))
):
    """
    Handle data captured from the Chrome Extension.
    """
    try:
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
            user = await db.user.find_unique(where={"id": current_user["id"]})
            if not user:
                raise HTTPException(status_code=404, detail="User not found")
                
            # Handler plan enum/string
            plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
            logger.info(f"👤 User: {user.email} (ID: {current_user["id"]}) Plan: {plan_value}")
            
            if plan_value == "FREE":
                from src.config.pricing import FREE_COMPONENT_CAPTURE_LIMIT
                limit = FREE_COMPONENT_CAPTURE_LIMIT
                
                current_count = await db.user_components.count(where={"userId": current_user["id"]})
                logger.info(f"📊 Capture Count: {current_count}/{limit}")
                
                if current_count >= limit:
                    logger.warning(f"⛔️ Limit reached for user {current_user["id"]}")
                    raise HTTPException(
                        status_code=403,
                        detail=f"Free plan capture limit reached ({limit}). Upgrade to Pro for unlimited captures."
                    )
            # -------------------

            # Process Component
            component_data = request.data.get("component", {})
            screenshot = component_data.get("screenshot")
            formatted_spec = component_data.get("formattedSpec")
            
            # Remove data:image/png;base64, prefix if present
            screenshot_base64_clean = screenshot
            if screenshot and "base64," in screenshot:
                screenshot_base64_clean = screenshot.split("base64,")[1]

            # Upload to GCP if enabled
            from src.services.storage import storage_service
            if storage_service.is_gcp_enabled() and screenshot:
                logger.info("Uploading screenshot to GCP...")
                screenshot_url = storage_service.upload_screenshot(screenshot)
                if screenshot_url:
                    # Replace base64 with URL in the data to be saved
                    component_data["screenshot"] = screenshot_url
                    logger.info(f"Screenshot uploaded: {screenshot_url}")

            logger.info("🧠 invoking LLM for component extraction...")
            extracted_component = await process_component_capture(
                screenshot_base64=screenshot_base64_clean,
                formatted_spec=formatted_spec
            )

            print(extracted_component)
            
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
            logger.info(f"💾 Saving component to DB for user {current_user["id"]}...")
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
                "structureJson": json.dumps(component_data), # Save original payload
                "propsDefinition": json.dumps(extracted_component.get("props_definition", [])),
                
                "description": extracted_component.get("description", "No description generated"),
                "tags": extracted_component.get("tags", []),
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
                "userId": current_user["id"],
                "componentId": component.id
            })
            logger.info(f"✅ Linked component {component.id} to user {current_user["id"]}")

            return {"status": "success", "id": component.id, "type": "component"}
        
        else:
            raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        logger.error(f"❌ Error processing capture: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))