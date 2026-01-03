"""
AI Extraction Logic for Chrome Extension Data
Uses LangChain to process Global Scans and Component Captures.
"""
import json
import logging
from typing import Dict, Any, Optional, Literal
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.messages import HumanMessage
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field
from pathlib import Path

PROMPT_DIR = Path(__file__).parent / "prompts"

logger = logging.getLogger(__name__)

def load_prompt(filename: str) -> str:
    """Loads a prompt from the prompts directory."""
    with open(PROMPT_DIR / filename, "r", encoding="utf-8") as f:
        return f.read()


# Initialize LLM
llm = ChatGoogleGenerativeAI(model="gemini-3-flash-preview", temperature=0)

# --- Data Models (Pydantic) ---

class DesignSystemSchema(BaseModel):
    industry: str = Field(description="Industry of the website (e.g., SaaS, Fintech, E-commerce)")
    mood: str = Field(description="3-word vibe description (e.g., 'Dark Technical Grid')")
    description: str = Field(description="A verbose paragraph describing the look and feel for semantic search.")
    tokens: Dict[str, Any] = Field(description="Refined design tokens (colors, typography, spacing)")
    global_rules: Dict[str, Any] = Field(description="Global layout rules (max-width, borders, backgrounds)")

class ComponentSchema(BaseModel):
    # Granular Classification
    category: Literal["HERO", "FEATURE", "CTA", "SOCIAL_PROOF", "NAV", "FOOTER", "PRICING", "FAQ"] = Field(
        description="Primary function category of the component"
    )
    layout: Literal["CENTER", "SPLIT_LEFT", "SPLIT_RIGHT", "GRID_2", "GRID_3", "GRID_4", "BENTO", "LIST", "MASONRY"] = Field(
        description="Layout structure of the component"
    )
    variant_name: str = Field(
        description="Specific technical name (e.g., 'hero_saas_dashboard_mockup', 'feature_grid_3_col_with_icons')"
    )
    visual_density: Literal["LOW", "MEDIUM", "HIGH"] = Field(
        description="Content density: LOW (minimal/marketing), MEDIUM (balanced), HIGH (data-heavy/dashboard)"
    )
    
    # Feature Flags (for precise filtering)
    has_image: bool = Field(description="Contains image elements")
    has_video: bool = Field(description="Contains video elements")
    has_form: bool = Field(description="Contains form/input elements")
    has_background_pattern: bool = Field(description="Has decorative background pattern (dots, lines, gradients)")
    
    # The Code
    react_code: str = Field(description="Complete, functional React + Tailwind code")
    
    # Semantic Description (for embedding)
    description: str = Field(
        description="Detailed description of layout, usage, and visual style for semantic search. Include specifics like column count, visual features, use case."
    )
    
    # Props Definition
    props_definition: list[Dict[str, str]] = Field(
        description="List of props this component accepts (name, type, description)"
    )
    
    # Tags for filtering
    tags: list[str] = Field(
        description="List of Title Case keywords for filtering and discovery",
        default=[]
    )


class ComponentMetadataSchema(BaseModel):
    """Schema for structured metadata extraction from screenshot + code."""
    category: Literal["HERO", "FEATURE", "CTA", "SOCIAL_PROOF", "NAV", "FOOTER", "PRICING", "FAQ"] = Field(
        description="Primary function category of the component"
    )
    layout: Literal["CENTER", "SPLIT_LEFT", "SPLIT_RIGHT", "GRID_2", "GRID_3", "GRID_4", "BENTO", "LIST", "MASONRY", "OTHER"] = Field(
        description="Layout structure of the component"
    )
    style: Literal["MINIMAL", "CORPORATE", "NEOBRUTALISM", "GLASSMORPHIC", "WEB3_FUTURISTIC", "CLASSIC"] = Field(
        description="Visual style of the component"
    )
    theme: Literal["LIGHT", "DARK", "BOTH"] = Field(
        description="Color theme of the component"
    )
    variant_name: str = Field(
        description="Descriptive snake_case technical name"
    )
    visual_density: Literal["LOW", "MEDIUM", "HIGH"] = Field(
        description="Content density level"
    )
    has_image: bool = Field(description="Contains image elements")
    has_video: bool = Field(description="Contains video elements")
    has_form: bool = Field(description="Contains form/input elements")
    has_background_pattern: bool = Field(description="Has decorative background pattern")
    visual_description: str = Field(
        description="Strictly visual description focusing on colors, typography, shadows, borders for Style Embedding"
    )
    structure_description: str = Field(
        description="Strictly structural description focusing on DOM hierarchy and spatial arrangement for Layout Search"
    )
    props_definition: list[Dict[str, str]] = Field(
        description="List of props (name, type, description)",
        default=[]
    )
    tags: list[str] = Field(
        description="Title Case keywords for filtering",
        default=[]
    )

# --- Extraction Functions ---

async def process_global_scan(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Analyzes raw global scan data to extract a structured Design System.
    """
    parser = JsonOutputParser(pydantic_object=DesignSystemSchema)
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert UI/UX Engineer. Analyze the provided website CSS statistics and extract a cohesive Design System."),
        ("user", "Raw Data: {raw_data}\n\n{format_instructions}")
    ])
    
    chain = prompt | llm | parser
    
    try:
        result = await chain.ainvoke({
            "raw_data": json.dumps(raw_data),
            "format_instructions": parser.get_format_instructions()
        })
        return result
    except Exception as e:
        logger.error("Error extracting Design System", exc_info=True)
        raise e

async def extract_component_metadata(screenshot_base64: str, generated_code: str) -> Dict[str, Any]:
    """
    Extracts structured metadata from screenshot + generated code.
    This is the second AI call that analyzes the visual and code to produce
    database-ready structured output.
    """
    parser = JsonOutputParser(pydantic_object=ComponentMetadataSchema)
    
    system_instruction = load_prompt("design_capture_to_embed.txt")
    
    user_content = f"""Analyze this component and extract structured metadata.

## Generated React Code:
```jsx
{generated_code}
```

{parser.get_format_instructions()}"""
    
    messages = [
        ("system", system_instruction),
        HumanMessage(
            content=[
                {"type": "text", "text": user_content},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}
                }
            ]
        )
    ]
    
    try:
        result = await (llm | parser).ainvoke(messages)
        return result
    except Exception as e:
        logger.error("Error extracting component metadata", exc_info=True)
        # Return defaults if metadata extraction fails
        return {
            "category": "FEATURE",
            "layout": "CENTER",
            "style": "MINIMAL",
            "theme": "DARK",
            "variant_name": "generated_component",
            "visual_density": "MEDIUM",
            "has_image": False,
            "has_video": False,
            "has_form": False,
            "has_background_pattern": False,
            "visual_description": "Auto-generated from screenshot and code",
            "structure_description": "Auto-generated from screenshot and code",
            "props_definition": [],
            "tags": []
        }


async def process_component_capture(raw_html: Optional[str] = None, styles: Optional[Dict[str, Any]] = None, screenshot_base64: Optional[str] = None, formatted_spec: Optional[str] = None) -> Dict[str, Any]:
    """
    Reconstructs a React component from screenshot and parsed data.
    
    Two-step process:
    1. Generate React code from screenshot + spec
    2. Extract structured metadata from screenshot + generated code
    """
    
    # Step 1: Generate React Code
    system_instruction = load_prompt("component_capture_v2.xml")

    if formatted_spec:
        user_content = f"Component Specification (Text Format):\n{formatted_spec}"
    elif raw_html and styles:
        user_content = f"HTML Structure: {raw_html}\nComputed Styles: {json.dumps(styles)}"
    else:
        user_content = "Please analyze the attached screenshot and regenerate the component."
    
    messages = [
        ("system", system_instruction)
    ]

    if screenshot_base64:
        # Prepare multimodal message
        messages.append(
            HumanMessage(
                content=[
                    {"type": "text", "text": user_content},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}
                    }
                ]
            )
        )
    else:
        messages.append(("user", user_content))
    
    try:
        # Invoke LLM (expecting pure code string result)
        ai_message = await llm.ainvoke(messages)
        
        # Handle content - newer Gemini models may return list of parts
        content = ai_message.content
        if isinstance(content, list):
            # Extract text from parts
            generated_code = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            ).strip()
        else:
            generated_code = content.strip()
        
        # Step 2: Extract structured metadata from screenshot + code
        if screenshot_base64:
            metadata = await extract_component_metadata(screenshot_base64, generated_code)
        else:
            # Fallback if no screenshot available
            metadata = {
                "category": "FEATURE",
                "layout": "CENTER",
                "style": "MINIMAL",
                "theme": "DARK",
                "variant_name": "generated_component",
                "visual_density": "MEDIUM",
                "has_image": False,
                "has_video": False,
                "has_form": False,
                "has_background_pattern": False,
                "visual_description": "Auto-generated from specification",
                "structure_description": "Auto-generated from specification",
                "props_definition": [],
                "tags": []
            }
        
        # Combine code with extracted metadata
        return {
            **metadata,
            "react_code": generated_code.strip()
        }
    except Exception as e:
        logger.error("Error reconstructing Component", exc_info=True)
        raise e