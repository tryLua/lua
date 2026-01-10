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
from src.services.storage import storage_service
import json
import re
import html as html_lib
from datetime import datetime, timezone
import logging
import traceback
from google import genai
from google.genai import types
from typing import List, Dict, Set

logger = logging.getLogger(__name__)

router = APIRouter()

def extract_tailwind_utility_classes(react_code: str) -> Dict[str, List[str]]:
    """
    Main function to analyze React code and return a dictionary of unique 
    design tokens categorized by their visual role.
    """
    # 1. Extract all class names from the code (handles "", '', and {})
    all_classes = _get_all_class_names(react_code)
    
    # 2. Categorize them into Design Tokens
    return {
        "backgrounds": _filter_classes(all_classes, r"^bg-(?!opacity|clip|origin|repeat|attachment|blend)"),
        "text_colors": _filter_classes(all_classes, r"^text-(?!left|right|center|justify|wrap|nowrap|break|truncate|overflow)"),
        "borders": _filter_classes(all_classes, r"^border-(?!solid|dashed|dotted|double|hidden|none|collapse|separate)"),
        "roundness": _filter_classes(all_classes, r"^rounded"),
        "shadows": _filter_classes(all_classes, r"^shadow"),
        "fonts": _filter_classes(all_classes, r"^font-(?!bold|medium|light|semibold|extrabold|black)"), # Tries to grab font-family (sans, serif, mono)
        "font_weights": _filter_classes(all_classes, r"^font-(bold|medium|light|semibold|extrabold|black|thin|normal)"),
        "gradients": _filter_classes(all_classes, r"^from-|^to-|^via-"),
    }

def _get_all_class_names(code: str) -> Set[str]:
    """
    Parses React code to find className="..." attributes and splits them into individual classes.
    """
    # Regex to find className attributes: 
    # Matches className="...", className='...', and className={`...`} (simple backticks)
    class_attr_pattern = re.compile(r'className=["\'`{]([^"\'`}]*)["\'`}]')
    
    matches = class_attr_pattern.findall(code)
    
    unique_classes = set()
    for match in matches:
        # Split by whitespace to get individual classes (e.g. "bg-red-500 p-4")
        # Filter out dynamic variables like ${props} if simple parsing leaves them
        classes = match.split()
        for cls in classes:
            # Clean generic noise
            clean_cls = cls.strip("`'\"$,{}") 
            if clean_cls and not clean_cls.startswith("${") and not clean_cls.startswith("?"):
                unique_classes.add(clean_cls)
                
    return unique_classes

def _filter_classes(class_set: Set[str], regex_pattern: str) -> List[str]:
    """
    Helper to return a sorted list of classes matching a specific regex pattern.
    """
    pattern = re.compile(regex_pattern)
    return sorted([cls for cls in class_set if pattern.match(cls)])

class ExtensionCaptureRequest(BaseModel):
    type: str  # "GLOBAL_SCAN" or "COMPONENT_CAPTURE"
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
    try:
        uploaded_blob_name = None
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
            # Use authenticated user ID from session, not request body
            authed_user_id = current_user.get("user_id")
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
            
            # Remove data:image/png;base64, prefix if present
            screenshot_base64_clean = screenshot
            if screenshot and "base64," in screenshot:
                screenshot_base64_clean = screenshot.split("base64,")[1]

            # Upload to GCP if enabled
            if storage_service.is_gcp_enabled() and screenshot:
                logger.info("Uploading screenshot to GCP...")
                screenshot_url, uploaded_blob_name = storage_service.upload_screenshot(screenshot)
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
                from google import genai
                
                client = genai.Client(api_key=Config.GEMINI_API_KEY)
                
                # Create semantic text for embedding (combining category, layout, and description)
                tokens = extract_tailwind_utility_classes(extracted_component.get('react_code'))

                # 2. Flatten lists for the embedding string
                def join_tokens(token_list):
                    return ", ".join(token_list) if token_list else "None"

                # 3. Build the Semantic Text (The "Style DNA")
                semantic_text = f"""
                Visual Description: {extracted_component.get('visual_description')}
                Visual Density: {extracted_component.get('visual_density')}

                Design Tokens:
                - Background Colors: {join_tokens(tokens.get('backgrounds'))}
                - Text Colors: {join_tokens(tokens.get('text_colors'))}
                - Border Radius: {join_tokens(tokens.get('roundness'))}
                - Shadows: {join_tokens(tokens.get('shadows'))}
                - Font Families: {join_tokens(tokens.get('fonts'))}
                - Gradients: {join_tokens(tokens.get('gradients'))}
                """
                
                # Use native Google GenAI SDK with proper dimensionality config
                result = client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=semantic_text,
                    config=types.EmbedContentConfig(output_dimensionality=768)
                )
                embedding_vector = result.embeddings[0].values
            except Exception as embed_err:
                 logger.error(f"⚠️ Embedding failed (non-fatal): {embed_err}")
                 embedding_vector = None
            
            # Save to DB with granular taxonomy
            logger.info(f"💾 Saving component to DB for user {request.user_id}...")
            component = await db.component.create(data={
                # Granular classification
                "category": extracted_component.get("category", "OTHER"),
                "layout": extracted_component.get("layout", "OTHER"),
                "style": extracted_component.get("style", "MINIMAL"),
                "theme": extracted_component.get("theme", "LIGHT"),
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
                "structureJson": Json(component_data or {}),
                "propsDefinition": Json(extracted_component.get("props_definition") or []),
                
                "userId": authed_user_id,
                "visualDescription": extracted_component.get("visual_description"),
                "structureDescription": extracted_component.get("structure_description"),
                "designTokens": Json(extracted_component.get("design_tokens") or {}),
                "tags": extracted_component.get("tags"),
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
            logger.info(f"✅ Linked component {component.id} to user {authed_user_id}")

            return {"status": "success", "id": component.id, "type": "component"}
        
        else:
            raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        logger.error(f"❌ Error processing capture: {e}\n{traceback.format_exc()}")
        
        # Cleanup uploaded screenshot if it exists and we failed
        if uploaded_blob_name:
            logger.info(f"🧹 Cleaning up orphan screenshot: {uploaded_blob_name}")
            try:
                storage_service.delete_file(uploaded_blob_name)
            except Exception as del_err:
                logger.error(f"Failed to cleanup screenshot: {del_err}")
                
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/api/extension/user/usage")
async def check_user_usage(user_id: str):
    """
    Check user's current usage and plan limits.
    """
    try:
        user = await db.user.find_unique(where={"id": user_id})
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
            
        plan_value = user.plan.value if hasattr(user.plan, 'value') else str(user.plan)
        
        # Get Limit
        limit = -1 # Unlimited
        if plan_value == "FREE":
            from src.config.pricing import FREE_COMPONENT_CAPTURE_LIMIT
            limit = FREE_COMPONENT_CAPTURE_LIMIT
            
        current_count = await db.user_components.count(where={"userId": user_id})
        
        return {
            "status": "success",
            "plan": plan_value,
            "usage": current_count,
            "limit": limit,
            "is_limit_reached": (limit != -1 and current_count >= limit)
        }
        
    except Exception as e:
        logger.error(f"❌ Error checking usage: {e}")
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