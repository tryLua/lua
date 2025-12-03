"""
AI Extraction Logic for Chrome Extension Data
Uses LangChain to process Global Scans and Component Captures.
"""
import json
from typing import Dict, Any, Optional, Literal
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.output_parsers import JsonOutputParser
from pydantic import BaseModel, Field

# Initialize LLM
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)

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
        print(f"Error extracting Design System: {e}")
        raise e

async def process_component_capture(raw_html: str, styles: Dict[str, Any]) -> Dict[str, Any]:
    """
    Reconstructs a React component from raw HTML and computed styles.
    """
    parser = JsonOutputParser(pydantic_object=ComponentSchema)
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert React Developer. Reconstruct the provided HTML/CSS into a clean, reusable React component using Tailwind CSS."),
        ("user", "HTML Structure: {html}\nComputed Styles: {styles}\n\n{format_instructions}")
    ])
    
    chain = prompt | llm | parser
    
    try:
        result = await chain.ainvoke({
            "html": raw_html,
            "styles": json.dumps(styles),
            "format_instructions": parser.get_format_instructions()
        })
        return result
    except Exception as e:
        print(f"Error reconstructing Component: {e}")
        raise e
