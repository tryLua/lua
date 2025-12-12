"""
Retrieval Tools for Lua AI Agent
Allows the agent to search for Design Systems and Components in the database.
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool
from src.database.client import db
from src.config.settings import Config
import json

# --- Input Schemas ---

class SearchDesignSystemInput(BaseModel):
    query: str = Field(..., description="Semantic query for the design system (e.g., 'Dark mode fintech', 'Playful e-commerce').")
    limit: int = Field(default=3, description="Number of results to return.")

class SearchComponentInput(BaseModel):
    query: str = Field(..., description="Semantic query for the component (e.g., 'Bento grid hero', '3-column feature grid').")
    category: Optional[str] = Field(default=None, description="Filter by category (HERO, FEATURE, CTA, etc.)")
    layout: Optional[str] = Field(default=None, description="Filter by layout (GRID_3, SPLIT_LEFT, etc.)")
    visual_density: Optional[str] = Field(default=None, description="Filter by density (LOW, MEDIUM, HIGH)")
    has_image: Optional[bool] = Field(default=None, description="Filter components with images")
    has_form: Optional[bool] = Field(default=None, description="Filter components with forms")
    limit: int = Field(default=3, description="Number of results to return.")

class GetUserLibraryInput(BaseModel):
    user_id: str = Field(..., description="The user's ID to fetch library components from.")
    limit: int = Field(default=10, description="Number of components to return.")

# --- Tool Functions ---

async def search_design_systems(query: str, limit: int = 3) -> str:
    """
    Search for global design systems using vector similarity search.
    """
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from google.ai.generativelanguage_v1beta import types
        
        # Debug: Print API key status
        api_key = Config.GEMINI_API_KEY
        print(f"🔑 Using API key: {api_key[:20] if api_key else 'MISSING'}...")
        
        # Use text-embedding-004 which outputs 768 dimensions (matches DB)
        embeddings = GoogleGenerativeAIEmbeddings(
            model="models/gemini-embedding-001",
            google_api_key=api_key,
            config=types.EmbedContentConfig(output_dimensionality=768)
        )
        
        # Generate embedding for the query
        print(f"🧮 Generating embedding for query: {query}")
        query_embedding = embeddings.embed_query(query)
        print(f"✅ Generated embedding with {len(query_embedding)} dimensions")
        
        # Use raw SQL for vector similarity search (pgvector)
        # Note: Prisma Python doesn't have native vector support yet, so we use raw SQL
        # FIX: Specify ds.id to avoid ambiguous column reference
        sql = """
            SELECT ds.id, w.domain, ds.industry, ds.mood, ds.description, ds.tokens, ds."globalRules",
                   1 - (ds.embedding <=> $1::vector) AS similarity
            FROM design_systems ds
            JOIN websites w ON ds."websiteId" = w.id
            WHERE ds.embedding IS NOT NULL
            ORDER BY ds.embedding <=> $1::vector
            LIMIT $2
        """
        
        results = await db.query_raw(sql, query_embedding, limit)
        
        if not results:
            return "No matching design systems found."
            
        formatted_results = []
        for row in results:
            formatted_results.append({
                "website": row["domain"],
                "industry": row["industry"],
                "mood": row["mood"],
                "description": row["description"],
                "similarity": float(row["similarity"]),
                "tokens": json.loads(row["tokens"]) if isinstance(row["tokens"], str) else row["tokens"],
                "global_rules": json.loads(row["globalRules"]) if isinstance(row["globalRules"], str) else row["globalRules"]
            })
            
        return json.dumps(formatted_results, indent=2)
        
    except Exception as e:
        print(f"❌ Error in search_design_systems: {e}")
        import traceback
        traceback.print_exc()
        return f"Error searching design systems: {str(e)}"

async def search_components(
    query: str, 
    limit: int = 3, 
    category: Optional[str] = None,
    layout: Optional[str] = None,
    visual_density: Optional[str] = None,
    has_image: Optional[bool] = None,
    has_form: Optional[bool] = None
) -> str:
    """
    Two-stage hybrid search:
    Stage 1: Filter by category, layout, and feature flags (hard constraints)
    Stage 2: Vector similarity search on filtered results (semantic matching)
    """
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from google.ai.generativelanguage_v1beta import types
        
        # Debug: Print API key status
        api_key = Config.GEMINI_API_KEY
        print(f"🔑 [searchComponents] Using API key: {api_key[:20] if api_key else 'MISSING'}...")
        
        # Use text-embedding-004 which outputs 768 dimensions (matches DB)
        embeddings = GoogleGenerativeAIEmbeddings(
            model="models/gemini-mbedding-001",
            config=types.EmbedContentConfig(output_dimensionality=768),
            google_api_key=api_key
        )
        
        # Stage 1: Build WHERE clause for hard filters
        # Note: category, layout, and visualDensity are PostgreSQL enums,
        # so we need to cast the text value to the enum type
        where_conditions = ["embedding IS NOT NULL"]
        params = []
        param_index = 1
        
        if category:
            # Cast to enum type: "ComponentCategory"
            where_conditions.append(f'"category" = ${param_index}::"ComponentCategory"')
            params.append(category)
            param_index += 1
        
        if layout:
            # Cast to enum type: "ComponentLayout"
            where_conditions.append(f'"layout" = ${param_index}::"ComponentLayout"')
            params.append(layout)
            param_index += 1
        
        if visual_density:
            # Cast to enum type: "VisualDensity"
            where_conditions.append(f'"visualDensity" = ${param_index}::"VisualDensity"')
            params.append(visual_density)
            param_index += 1
        
        if has_image is not None:
            where_conditions.append(f'"hasImage" = ${param_index}')
            params.append(has_image)
            param_index += 1
        
        if has_form is not None:
            where_conditions.append(f'"hasForm" = ${param_index}')
            params.append(has_form)
            param_index += 1
        
        where_clause = " AND ".join(where_conditions)
        
        # Stage 2: Generate query embedding for semantic search
        # Note: We already have the embeddings instance created above with the API key
        print(f"🧮 [searchComponents] Generating embedding for query: {query}")
        query_embedding = embeddings.embed_query(query)
        print(f"✅ [searchComponents] Generated embedding with {len(query_embedding)} dimensions")
        
        # Add query embedding as next parameter
        params.insert(0, query_embedding)  # Put embedding as $1
        
        # Adjust param indices (shift by 1 since embedding is now $1)
        adjusted_where = where_clause
        for i in range(len(params) - 1, 0, -1):  # Start from end, skip embedding
            adjusted_where = adjusted_where.replace(f'${i}', f'${i + 1}')
        
        # Combined SQL: Filter first, then sort by similarity
        sql = f"""
            SELECT 
                id, category, layout, "variantName", "visualDensity",
                description, "hasImage", "hasVideo", "hasForm",
                "reactCode", "propsDefinition",
                1 - (embedding <=> $1::vector) AS similarity
            FROM components
            WHERE {adjusted_where}
            ORDER BY embedding <=> $1::vector
            LIMIT ${len(params) + 1}
        """
        
        params.append(limit)
        
        results = await db.query_raw(sql, *params)
        
        if not results:
            filter_desc = []
            if category:
                filter_desc.append(f"category={category}")
            if layout:
                filter_desc.append(f"layout={layout}")
            filters = ", ".join(filter_desc) if filter_desc else "given filters"
            return f"No matching components found for query '{query}' with {filters}."
            
        formatted_results = []
        for row in results:
            formatted_results.append({
                "category": row["category"],
                "layout": row["layout"],
                "variant_name": row["variantName"],
                "visual_density": row["visualDensity"],
                "description": row["description"],
                "has_image": row["hasImage"],
                "has_video": row["hasVideo"],
                "has_form": row["hasForm"],
                "similarity": float(row["similarity"]),
                "react_code": row["reactCode"],
                "props": json.loads(row["propsDefinition"]) if row["propsDefinition"] else []
            })
            
        return json.dumps(formatted_results, indent=2)
        
    except Exception as e:
        return f"Error searching components: {str(e)}"

async def get_user_library(user_id: str, limit: int = 10) -> str:
    """
    Fetch components from a user's personal library (saved components).
    Use this when the user mentions "my library", "my saved components", or wants
    to use components they've captured before.
    """
    try:
        print(f"📚 Fetching library for user: {user_id}")
        
        # Query user's saved components with full component details
        user_components = await db.user_components.find_many(
            where={"userId": user_id},
            include={"component": True},
            order={"savedAt": "desc"},
            take=limit
        )
        
        if not user_components:
            return f"User has no saved components in their library. Suggest using searchComponents to find components from the global database instead."
        
        formatted_results = []
        for uc in user_components:
            comp = uc.component
            if comp:
                # Include FULL react code for replication
                formatted_results.append({
                    "category": comp.category,
                    "layout": comp.layout,
                    "style": comp.style,
                    "theme": comp.theme,
                    "variant_name": comp.variantName,
                    "visual_density": comp.visualDensity,
                    "description": comp.description,
                    "tags": comp.tags,
                    "has_image": comp.hasImage,
                    "has_video": comp.hasVideo,
                    "has_form": comp.hasForm,
                    "react_code": comp.reactCode,  # Full code for AI to replicate
                    "saved_at": uc.savedAt.isoformat() if uc.savedAt else None
                })
        
        print(f"✅ Returning {len(formatted_results)} components from user's library")
        return json.dumps(formatted_results, indent=2)
        
    except Exception as e:
        print(f"❌ Error in get_user_library: {e}")
        import traceback
        traceback.print_exc()
        return f"Error fetching user library: {str(e)}"

# --- Tool Set Class ---

class RetrievalToolSet:
    def get_tools(self) -> List[StructuredTool]:
        return [
            StructuredTool.from_function(
                coroutine=search_design_systems,
                name="searchDesignSystems",
                description="Search for global design systems (colors, fonts, layout rules) from the database.",
                args_schema=SearchDesignSystemInput
            ),
            StructuredTool.from_function(
                coroutine=search_components,
                name="searchComponents",
                description="Search for specific React components (hero, nav, cards) from the global database.",
                args_schema=SearchComponentInput
            ),
            StructuredTool.from_function(
                coroutine=get_user_library,
                name="getUserLibrary",
                description="Fetch components from the user's personal library with FULL React code. Use this when the user mentions 'my library', 'my saved components', or wants to replicate components they captured. The returned components include complete code that can be adapted and integrated.",
                args_schema=GetUserLibraryInput
            )
        ]
