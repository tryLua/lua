from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any
from src.functions.extraction import process_global_scan, process_component_capture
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
async def capture_from_extension(request: ExtensionCaptureRequest):
    """
    Handle data captured from the Chrome Extension.
    """
    try:
        print(f"📥 Received Extension Capture: {request.type} from {request.url}")
        
        # 1. Ensure Website exists
        # from urllib.parse import urlparse
        # domain = urlparse(request.url).netloc
        
        # website = await db.website.find_unique(where={"domain": domain})
        from urllib.parse import urlparse
        domain = urlparse(request.url).netloc
        
        website = await db.website.find_unique(where={"domain": domain})
        if not website:
            website = await db.website.create(data={
                "domain": domain,
                "name": request.data.get("meta", {}).get("title", domain)
            })
            
        if request.type == "GLOBAL_SCAN":
            # Process Global Design System
            # extracted_system = await process_global_scan(request.data)
            
            # # Generate embedding from description
            # from langchain_google_genai import GoogleGenerativeAIEmbeddings
            # from src.config.settings import Config
            # embeddings = GoogleGenerativeAIEmbeddings(
            #     model="models/text-embedding-004",
            #     google_api_key=Config.GEMINI_API_KEY
            # )
            
            # # Create semantic text for embedding
            # semantic_text = f"{extracted_system['industry']} website with {extracted_system['mood']} vibe. {extracted_system['description']}"
            # embedding_vector = embeddings.embed_query(semantic_text)
            
            # # Save to DB (without embedding first)
            # design_system = await db.designsystem.create(data={
            #     "websiteId": website.id,
            #     "tokens": json.dumps(extracted_system["tokens"]),
            #     "globalRules": json.dumps(extracted_system["global_rules"]),
            #     "industry": extracted_system["industry"],
            #     "mood": extracted_system["mood"],
            #     "description": extracted_system["description"],
            # })
            
            # # Update embedding using raw SQL
            # if embedding_vector:
            #     await db.execute_raw(
            #         'UPDATE "design_systems" SET "embedding" = $1::vector WHERE "id" = $2',
            #         embedding_vector,
            #         design_system.id
            #     )
            
            return {"status": "success", "id": "design_system.id", "type": "design_system"}
            
        elif request.type == "COMPONENT_CAPTURE":
            # Process Component
            component_data = request.data.get("component", {})
            screenshot = component_data.get("screenshot")
            formatted_spec = component_data.get("formattedSpec")
            
            # Remove data:image/png;base64, prefix if present
            if screenshot and "base64," in screenshot:
                screenshot = screenshot.split("base64,")[1]

            extracted_component = await process_component_capture(
                screenshot_base64=screenshot,
                formatted_spec=formatted_spec
            )
            
            # Generate embedding from description
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
            from src.config.settings import Config
            print("right before embedding")
            embeddings = GoogleGenerativeAIEmbeddings(
                model="models/text-embedding-004",
                google_api_key=Config.GEMINI_API_KEY
            )
            
            # Create semantic text for embedding (combining category, layout, and description)
            semantic_text = f"{extracted_component.get('category', 'FEATURE')} component. {extracted_component.get('description', '')}"
            embedding_vector = embeddings.embed_query(semantic_text)
            
            # Save to DB with granular taxonomy
            print("right before conversion")
            component = await db.component.create(data={
                "userId": request.user_id,
                # Granular classification
                "category": extracted_component.get("category", "FEATURE"),
                "layout": extracted_component.get("layout", "CENTER"),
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
            })
            print("done converting the component")
            
            # Update embedding using raw SQL if needed
            if embedding_vector:
                await db.execute_raw(
                    'UPDATE "components" SET "embedding" = $1::vector WHERE "id" = $2',
                    embedding_vector,
                    component.id
                )

            return {"status": "success", "id": component.id, "type": "component"}
        
        else:
            raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        logger.error(f"❌ Error processing capture: {e}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=str(e))
