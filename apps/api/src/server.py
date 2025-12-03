"""
FastAPI server for Lua AI Builder
Provides RESTful API endpoints for the AI agent
"""
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import json
import asyncio
from src.config.settings import Config
from src.database.client import db, connect_db, disconnect_db
from src.functions.generate import generate_code

app = FastAPI(title="Lua AI Builder API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this properly in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    await connect_db()

@app.on_event("shutdown")
async def shutdown():
    await disconnect_db()

class GenerateRequest(BaseModel):
    prompt: str
    conversation_history: Optional[List[Dict[str, Any]]] = None
    project_id: Optional[str] = None
    user_id: Optional[str] = None

class GenerateResponse(BaseModel):
    status: str
    message: str

@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "service": "Lua AI Builder API"}

@app.get("/health")
async def health():
    """Detailed health check"""
    try:
        Config.validate()
        return {
            "status": "healthy",
            "model": Config.MODEL_NAME,
            "sandbox_configured": bool(Config.E2B_API_KEY),
            "database_connected": db.is_connected()
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

def custom_serializer(obj):
    """JSON serializer for objects not serializable by default json code"""
    # Handle LangChain/Pydantic models
    if hasattr(obj, 'model_dump'):
        return obj.model_dump()
    if hasattr(obj, 'dict') and callable(obj.dict):
        return obj.dict()
    # Handle LangGraph Overwrite objects
    if type(obj).__name__ == 'Overwrite' and hasattr(obj, 'value'):
        return obj.value
    # Handle other objects with to_dict
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    # Fallback to string
    return str(obj)

from src.functions.projects import get_user_projects, create_project

class CreateProjectRequest(BaseModel):
    user_id: str
    name: str
    description: Optional[str] = None

@app.get("/api/projects")
async def list_projects(user_id: str):
    """List projects for a user"""
    return await get_user_projects(user_id)

@app.post("/api/projects")
async def create_new_project(request: CreateProjectRequest):
    """Create a new project"""
    project = await create_project(request.user_id, request.name, request.description)
    if not project:
        raise HTTPException(status_code=500, detail="Failed to create project")
    return project

from src.functions.projects import get_project_files

@app.get("/api/projects/{project_id}/files")
async def get_files(project_id: str):
    """Get all files for a project"""
    return await get_project_files(project_id)

from src.functions.projects import start_project_preview

@app.post("/api/projects/{project_id}/preview")
async def preview_project(project_id: str):
    """Start a preview sandbox for the project"""
    url = await start_project_preview(project_id)
    if not url:
        raise HTTPException(status_code=500, detail="Failed to start preview")
    return {"url": url}

from src.functions.projects import get_project_messages

@app.get("/api/projects/{project_id}/messages")
async def get_messages(project_id: str):
    """Get conversation history for a project"""
    return await get_project_messages(project_id)

@app.post("/api/generate")
async def generate(request: GenerateRequest):
    """
    Generate code based on prompt
    Returns a streaming response with Server-Sent Events
    """
    try:
        async def event_generator():
            async for event in generate_code(
                prompt=request.prompt,
                project_id=request.project_id,
                user_id=request.user_id,
                conversation_history=request.conversation_history
            ):
                # Log outgoing event
                print(f"📤 Sending Event: {event['type']}")
                
                # Format as Server-Sent Event
                yield f'data: {json.dumps(event, default=custom_serializer)}\n\n'
        
        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Extension Endpoints ---

from src.functions.extraction import process_global_scan, process_component_capture

class ExtensionCaptureRequest(BaseModel):
    type: str  # "GLOBAL_SCAN" or "COMPONENT_CAPTURE"
    data: Dict[str, Any]
    user_id: str
    url: str

@app.post("/api/extension/capture")
async def capture_from_extension(request: ExtensionCaptureRequest):
    """
    Handle data captured from the Chrome Extension.
    """
    try:
        print(f"📥 Received Extension Capture: {request.type} from {request.url}")
        
        # 1. Ensure Website exists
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
            extracted_system = await process_global_scan(request.data)
            
            # Generate embedding from description
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
            from src.config.settings import Config
            embeddings = GoogleGenerativeAIEmbeddings(
                model="models/gemini-embedding-001",
                google_api_key=Config.GEMINI_API_KEY
            )
            
            # Create semantic text for embedding
            semantic_text = f"{extracted_system['industry']} website with {extracted_system['mood']} vibe. {extracted_system['description']}"
            embedding_vector = embeddings.embed_query(semantic_text)
            
            # Save to DB with embedding
            design_system = await db.designsystem.create(data={
                "websiteId": website.id,
                "tokens": json.dumps(extracted_system["tokens"]),
                "globalRules": json.dumps(extracted_system["global_rules"]),
                "industry": extracted_system["industry"],
                "mood": extracted_system["mood"],
                "description": extracted_system["description"],
                "embedding": embedding_vector,
            })
            
            return {"status": "success", "id": design_system.id, "type": "design_system"}
            
        elif request.type == "COMPONENT_CAPTURE":
            # Process Component
            component_data = request.data.get("component", {})
            html = component_data.get("html", "")
            styles = component_data.get("structure", {}).get("styles", {})
            
            extracted_component = await process_component_capture(html, styles)
            
            # Generate embedding from description
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
            from src.config.settings import Config
            embeddings = GoogleGenerativeAIEmbeddings(
                model="models/gemini-embedding-001",
                google_api_key=Config.GEMINI_API_KEY
            )
            
            # Create semantic text for embedding (combining category, layout, and description)
            semantic_text = f"{extracted_component['category']} {extracted_component['layout']} component. {extracted_component['description']}"
            embedding_vector = embeddings.embed_query(semantic_text)
            
            # Save to DB with granular taxonomy and embedding
            component = await db.component.create(data={
                "userId": request.user_id,
                # Granular classification
                "category": extracted_component["category"],
                "layout": extracted_component["layout"],
                "variantName": extracted_component["variant_name"],
                "visualDensity": extracted_component["visual_density"],
                # Feature flags
                "hasImage": extracted_component["has_image"],
                "hasVideo": extracted_component["has_video"],
                "hasForm": extracted_component["has_form"],
                "hasBackgroundPattern": extracted_component["has_background_pattern"],
                # Code & structure
                "reactCode": extracted_component["react_code"],
                "structureJson": json.dumps(component_data),
                "propsDefinition": json.dumps(extracted_component["props_definition"]),
                "description": extracted_component["description"],
                "embedding": embedding_vector,
                # Link to latest design system for this website if available
                # "designSystemId": ... (Logic to find relevant DS)
            })
            
            return {"status": "success", "id": component.id, "type": "component"}
            
        else:
            raise HTTPException(status_code=400, detail="Invalid capture type")

    except Exception as e:
        print(f"❌ Error processing capture: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/user/library")
async def get_user_library(user_id: str):
    """
    Fetch all components captured by the user.
    """
    try:
        components = await db.component.find_many(
            where={"userId": user_id},
            order={"createdAt": "desc"}
        )
        return components
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def start_server(host: str = "0.0.0.0", port: int = 8000):
    """Start the FastAPI server"""
    import uvicorn
    print(f"🚀 Starting Lua AI Builder API server on {host}:{port}")
    print(f"📚 API Documentation: http://{host}:{port}/docs")
    uvicorn.run(app, host=host, port=port)

if __name__ == "__main__":
    start_server()
