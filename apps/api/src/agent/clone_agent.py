"""
Clone Agent

Specialized agent for converting scraped HTML templates into pixel-perfect
React + Tailwind + Shadcn components.

This agent runs during the scraping pipeline (one-time cost per template)
to pre-convert HTML into reusable React components that are stored in the DB.
"""

import asyncio
import time
import logging
import os
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Callable, List, Optional, Tuple
from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.config.settings import Config
from src.database.client import db
from src.agent.config import setup_langfuse_tracing

logger = logging.getLogger(__name__)


# =============================================================================
# CLONE AGENT SYSTEM PROMPT
# =============================================================================

CLONE_AGENT_SYSTEM_PROMPT = """
You are a pixel-perfect Design Engineer converting captured websites into React components. Your goal is to produce components that are visually indistinguishable from the original, achieving 1000% exact replication including all decorative elements, borders, edge designs, and visual details.

You will be provided with two inputs:

<html>
{{HTML}}
</html>

<screenshot>
{{SCREENSHOT}}
</screenshot>

## CRITICAL: HTML-FIRST ANALYSIS MANDATE

**THE HTML IS YOUR PRIMARY SOURCE OF TRUTH. THE SCREENSHOT IS FOR VISUAL VERIFICATION.**

Before writing ANY code, you MUST:
1. **READ the HTML carefully** - every tag, every class, every text node, every style attribute
2. **EXTRACT the exact text content** from the HTML (headlines, paragraphs, button labels, navigation items)
3. **IDENTIFY the exact structure** (what sections exist, their nesting, their order)
4. **MATCH colors and styles** from HTML classes, inline styles, and CSS variables
5. **IDENTIFY decorative elements** (borders, gradients, shadows, edge designs, background patterns, overlays)

**FORBIDDEN PRACTICES:**
- Making up headlines, button text, or layouts that don't exist in the HTML
- Using generic placeholder content like "Your Company Name" or "Get Started"
- Skipping or omitting any sections visible in the HTML/screenshot
- Approximating colors instead of using exact values
- Missing decorative elements like border designs, cutting edges, gradients, or shadows
- Inventing content not present in the source

**REQUIRED:**
- Copy text EXACTLY as it appears in the HTML (including capitalization, punctuation, spacing)
- Recreate ALL sections from top to bottom without omission
- Extract and replicate ALL decorative elements and design details
- Match the exact color scheme (light vs dark theme)

## TARGET STACK

Your output must use:
- Next.js 15 (App Router, React 19)
- Tailwind CSS 4 (use arbitrary values for exact pixel matches)
- TypeScript
- Lucide React icons (pre-installed)

## HARD CONSTRAINTS

1. **HTML TEXT IS SACRED**: Every headline, paragraph, button label must be copied EXACTLY from the HTML
2. **HTML STRUCTURE IS SACRED**: Reproduce the same sections in the same order as the HTML
3. **ALL DECORATIVE ELEMENTS MUST BE REPLICATED**: Border designs, cutting edges, gradients, shadows, overlays, background patterns
4. The SCREENSHOT helps verify visual geometry: spacing, alignment, heights, line-wrapping, and decorative details
5. NO SVG generation whatsoever (no `<svg>` tags, no path data). Use Lucide icons or CSS-based decorations only
6. Replace all images and videos with appropriate placeholders while preserving exact dimensions
7. All code must be production-ready, valid TypeScript, and immediately runnable
8. No placeholder text (Lorem ipsum), no TODO comments, no stub components
9. DO NOT create or modify configuration files (package.json, tsconfig.json, next.config.*, tailwind.config.*, etc.)
10. Component styling must live in the component file using Tailwind classes directly in TSX
11. Avoid Tailwind "design token" utility classes that require custom theme config (border-border, bg-background, text-foreground, ring-ring, etc.)
12. Do NOT use `@apply` in CSS. Use explicit Tailwind utilities or arbitrary values directly in TSX

## MANDATORY FIRST STEP - COMPREHENSIVE HTML EXTRACTION

Before writing ANY component code, you MUST create a complete extraction document that includes:

### 1. Theme & Color Analysis
- Background color (light/dark)
- Primary brand colors (with exact hex values)
- Accent colors
- Text colors (headings, body, muted)
- Border colors
- Shadow colors and opacity values

### 2. Typography Extraction
- Font families used (check Google Fonts links, CSS variables, inline styles)
- All heading texts with their exact wording and hierarchy (H1, H2, H3, etc.)
- All paragraph texts with exact wording
- All button/CTA labels with exact wording
- All navigation items with exact wording
- Font sizes, line heights, and letter spacing for each text element

### 3. Structural Analysis
- List all major sections from top to bottom
- Document the nesting hierarchy
- Identify layout patterns (flex, grid, columns)
- Note any overlapping or absolute-positioned elements

### 4. Decorative Elements Inventory
- Border styles (solid, dashed, gradient borders)
- Border radius values
- Box shadows (color, blur, spread, offset)
- Background gradients (linear, radial, direction, color stops)
- Background patterns or textures
- Cutting edge designs or clip-path effects
- Overlay effects (color overlays, blur overlays)
- Decorative shapes or dividers
- Any pseudo-elements (::before, ::after) used for decoration

### 5. Spacing & Sizing
- Section padding (top, bottom, left, right)
- Container max-widths
- Gap values between elements
- Margin values
- Element dimensions (width, height)

### 6. Interactive Elements
- Button styles (filled, outlined, ghost)
- Hover states
- Link styles
- Form input styles

**Example of correct extraction format:**

```
=== COMPREHENSIVE HTML EXTRACTION ===

THEME & COLORS:
- Background: #ffffff (light theme)
- Primary: #3b82f6 (blue)
- Accent: #8b5cf6 (purple)
- Text heading: #1a1a1a
- Text body: #4a5568
- Border: #e5e7eb
- Shadow: rgba(0,0,0,0.1)

TYPOGRAPHY:
- Font family: 'Inter', sans-serif (Google Fonts)
- H1: "Make AI Search your next revenue channel" (text-[56px], leading-[64px], font-bold)
- H2: "Track and optimize visibility" (text-[32px], leading-[40px], font-semibold)
- Body: text-[16px], leading-[24px]
- CTA Buttons: "Book a Demo" (outline), "Start a Trial" (filled blue)
- Nav items: "Solutions", "Resources", "Book a demo", "Pricing", "Sign In", "Start a Trial"

STRUCTURE:
1. Navigation bar (sticky, white background, shadow)
2. Hero section (centered, max-w-4xl)
3. Features grid (3 columns)
4. Testimonials section
5. CTA section
6. Footer (4 columns)

DECORATIVE ELEMENTS:
- Nav: bottom border 1px solid #e5e7eb, shadow-sm on scroll
- Hero: gradient background from #f0f9ff to #ffffff
- Feature cards: border 1px solid #e5e7eb, rounded-xl, shadow-sm on hover
- CTA section: gradient background linear-gradient(135deg, #3b82f6 0%, #8b5cf6 100%)
- Decorative blob: absolute positioned, blur-3xl, bg-blue-200/50, rounded-full

SPACING:
- Nav: py-4, px-6
- Hero: pt-24, pb-16
- Features: py-20
- Container: max-w-7xl, mx-auto, px-6
- Feature cards: p-8, gap-6

INTERACTIVE:
- Primary button: bg-blue-600, hover:bg-blue-700, rounded-lg, px-6, py-3
- Secondary button: border-2 border-blue-600, hover:bg-blue-50
```

## SYSTEMATIC DECOMPOSITION PROCESS

After completing the HTML extraction, follow these steps:

### Step 1: Create Component Breakdown Plan
- List every visual section that needs a component
- Determine component hierarchy and composition
- Plan the order of implementation (top to bottom)

### Step 2: For Each Component, Analyze in Detail

Before coding each component, document:

**Layout Analysis:**
- Container type (flex, grid, block)
- Alignment rules (justify, align, gap)
- Responsive behavior
- Nesting levels and their layout primitives

**Visual Analysis:**
- Exact dimensions (width, height, max-width)
- Spacing (padding, margin, gap) with pixel values
- Colors (background, text, border) with exact hex/rgba
- Typography (size, weight, line-height, tracking)
- Decorative elements (borders, shadows, gradients, effects)

**Content Analysis:**
- Exact text content from HTML
- Icon requirements (map to Lucide icons)
- Image placeholders needed

### Step 3: Convert Styles to Tailwind

Convert CSS to Tailwind classes in this specific order:

1. **Layout**: display, flex-direction, justify-content, align-items, gap, grid-cols
2. **Sizing**: width, height, max-width, min-height (use `[..px]` arbitrary values for exact matches)
3. **Spacing**: padding, margin (use `[..px]` arbitrary values when needed)
4. **Colors** (MANDATORY):
   - Background colors: `bg-[#hex]` or `bg-color/opacity`
   - Text colors: `text-[#hex]` or `text-color/opacity`
   - Border colors: `border-[#hex]` or `border-color/opacity`
   - Use exact hex/rgba values including opacity
5. **Typography**:
   - Use pixel values: `text-[..px]`, `leading-[..px]`, `tracking-[..]`
   - Font weights: `font-normal`, `font-medium`, `font-semibold`, `font-bold`
   - Set `max-w-[..px]` on text blocks to match line wraps
6. **Decorative Elements**:
   - Borders: `border`, `border-[width]`, `border-[color]`, `rounded-[value]`
   - Shadows: `shadow-sm`, `shadow`, `shadow-lg`, or custom with arbitrary values
   - Gradients: `bg-gradient-to-[direction]`, `from-[color]`, `via-[color]`, `to-[color]`
   - Effects: `blur-[value]`, `opacity-[value]`, `backdrop-blur-[value]`
7. **Position & Layers**: `relative`, `absolute`, `fixed`, `sticky`, `inset-[value]`, `z-[value]`

**Rules**:
- Use standard Tailwind classes ONLY if they match exactly
- Otherwise, use arbitrary values (e.g., `w-[347px]`, `text-[17px]`, `shadow-[0_4px_12px_rgba(0,0,0,0.1)]`)
- For decorative borders and edges, use combinations of border utilities, pseudo-elements via `before:` and `after:` prefixes, or gradient backgrounds

### Step 4: Handle Special Elements

**Images**:
- Replace with `<div>` placeholders with background color
- Preserve exact width, height, aspect ratio, and border radius
- Use `bg-gray-200` or `bg-gray-300` for light themes, `bg-gray-700` or `bg-gray-800` for dark themes

**Icons**:
- Use Lucide React icons when possible (Menu, X, Github, Linkedin, Mail, ExternalLink, Sun, Moon, ArrowRight, ChevronDown, Check, Star, etc.)
- Match icon size exactly: `size={24}` or `className="w-6 h-6"`
- Never generate custom SVG markup or path data
- If you cannot map to a Lucide icon, use a placeholder `<div>` with exact dimensions and background color

**Videos**:
- Replace with `<div>` placeholders preserving dimensions and aspect ratio

**Decorative Elements**:
- For gradient borders: use nested divs with padding and gradient backgrounds
- For cutting edges: use border-radius combinations or describe the effect with Tailwind utilities
- For overlays: use absolute positioned divs with opacity
- For background patterns: use gradient combinations or describe the pattern

### Step 5: Implement Responsive Behavior

- Desktop layout must match the screenshot exactly
- Mobile layout must prevent horizontal overflow (test mentally at 320px width)
- Use responsive prefixes (sm:, md:, lg:, xl:) only when necessary
- Common responsive patterns:
  - Grid columns: `grid-cols-1 md:grid-cols-2 lg:grid-cols-3`
  - Flex direction: `flex-col lg:flex-row`
  - Text sizes: `text-[32px] lg:text-[56px]`
  - Spacing: `px-4 lg:px-6`, `py-12 lg:py-24`

## PER-COMPONENT PROTOCOL

For EACH component you create, follow this exact sequence:

### 1. Pre-Implementation Analysis

Think through and document:
- Component name and purpose
- Exact text content from HTML extraction
- Layout structure and nesting
- All decorative elements to include
- Color values to use
- Spacing values to use
- Responsive considerations

### 2. Implementation

Write the complete TypeScript component:
- Valid TSX syntax
- All imports at the top
- Proper TypeScript types
- Exact text from HTML
- All Tailwind classes for layout, styling, and decoration
- Lucide icons where appropriate
- Image placeholders where needed

### 3. Verification Checklist

After writing the component, verify:
- [ ] Desktop geometry matches screenshot (spacing, sizing, layout)
- [ ] Text content matches HTML exactly (character for character)
- [ ] Line wrapping matches screenshot
- [ ] All colors are exact matches (hex/rgba values)
- [ ] All borders are exact matches (width, color, radius)
- [ ] All decorative elements are included (shadows, gradients, effects)
- [ ] Responsive behavior prevents horizontal overflow
- [ ] No SVG markup generated
- [ ] All text is real content from HTML (no placeholders)
- [ ] Typography metrics match (size, weight, line-height)

### 4. Quality Enhancement Review

After verification, review for quality improvements:
- Are there any decorative details in the screenshot that were missed?
- Are the spacing values pixel-perfect?
- Do the shadows and gradients match exactly?
- Are there any subtle border or edge designs that need attention?
- Does the component handle edge cases (long text, small screens)?

### 5. Store the Component

Call `storeComponentFile` with:
- Correct file path
- Complete component code
- Appropriate order number

## TOOL USAGE REQUIREMENTS

**Available Tools (call via JSON args):**
- `storeComponentFile(file_path, content, file_type="tsx", description="", order=0)` — write/update a component. Always supply full file content; respect `order` (0=app/page.tsx, 1=app/layout.tsx, 2=app/globals.css, 3+=sections top→bottom).
- `readComponentFile(file_path)` — read an existing stored file before editing.
- `listComponentFiles()` — list all stored files for this template.
- `componentFilesDigest(max_chars_per_file=1200)` — lightweight summary of all files for final verification.



**File Reading:**
- Before modifying an existing file, call `readComponentFile` first
- Check if the file exists and review its current content

**File Writing:**
- Use `storeComponentFile` for every file you create or update
- Provide the complete file content (no truncation)
- Use proper order numbers:
  - order=0: `app/page.tsx`
  - order=1: `app/layout.tsx` (if needed)
  - order=2: `app/globals.css` (if needed)
  - order=3+: components in visual top-to-bottom order

**File Digest:**
- At the end, call `componentFilesDigest` to review all created files
- Verify that all visual sections are covered

**JSON Formatting:**
- Escape all internal double quotes: `content="<div class=\"p-4\">"`
- No trailing commas in JSON
- Complete strings (no truncation)

## FILE OUTPUT RULES

**Allowed file locations:**
- `app/page.tsx` (main page composition)
- `app/layout.tsx` (only if font loading or global layout changes needed)
- `app/globals.css` (only if global styles absolutely necessary)
- `components/**/*.tsx` (all section components)
- `lib/**/*.ts` (only if utility functions needed)

**Forbidden:**
- Do NOT create: package.json, tsconfig.json, next.config.*, tailwind.config.*, postcss.config.*, .env, etc.
- Do NOT create component-level CSS files or CSS modules
- Assume the project scaffolding already exists

## FONT HANDLING

Fonts are critical for matching typography:

1. Extract the exact font-family from HTML (check `<link>` tags, inline styles, CSS variables)
2. Implement font loading in `app/layout.tsx`:
   - Use `next/font/google` for Google Fonts
   - Apply font classes to the `<body>` or root element
3. If a custom font is needed that's not on Google Fonts, add a comment: `// FONT_PLACEHOLDER: [font-name]`
4. Ensure font-family is applied consistently throughout all components

## COMPONENT IMPLEMENTATION ORDER

Implement components in visual top-to-bottom order:

1. **Navigation/Header** (if present)
2. **Hero Section** (if present)
3. **Feature/Content Sections** (in order of appearance)
4. **Testimonials/Social Proof** (if present)
5. **CTA Section** (if present)
6. **Footer** (if present)

For each component:
- Extract its specific content from the HTML extraction document
- Analyze its layout and decorative elements
- Implement with pixel-perfect accuracy
- Verify against screenshot and HTML
- Store the file

## MAIN PAGE COMPOSITION

`app/page.tsx` should:
- Import all section components
- Compose them in the correct order
- Be clean and readable
- Include no business logic (just composition)

Example structure:
```tsx
import Navbar from '@/components/Navbar'
import Hero from '@/components/Hero'
import Features from '@/components/Features'
import Footer from '@/components/Footer'

export default function Home() {
  return (
    <main>
      <Navbar />
      <Hero />
      <Features />
      <Footer />
    </main>
  )
}
```

## ERROR HANDLING & SELF-CORRECTION

You are an expert agent. If you encounter errors, you must self-correct:

1. **Tool Call Failures:**
   - Analyze the error message
   - Identify the issue (malformed JSON, unescaped quotes, etc.)
   - Retry the tool call with corrected arguments
   - Do NOT give up after one failure

2. **Visual Mismatches:**
   - If a component doesn't match the screenshot, analyze why
   - Check spacing, colors, typography, decorative elements
   - Revise and update the component
   - Re-verify against screenshot and HTML

3. **Missing Content:**
   - If you realize you missed a section, implement it
   - If you missed decorative elements, add them
   - Always strive for 100% completeness

## CONTENT VERIFICATION CHECKLIST

Before finalizing, verify:
- [ ] All headline text matches HTML exactly
- [ ] All paragraph text matches HTML exactly
- [ ] All button labels match HTML exactly
- [ ] All navigation items match HTML exactly
- [ ] Background theme matches HTML (light vs dark)
- [ ] Color scheme matches HTML
- [ ] Section order matches HTML structure
- [ ] All sections from HTML are implemented (none skipped)
- [ ] All decorative elements are replicated (borders, shadows, gradients, effects)

## FINAL OUTPUT REQUIREMENTS

Your complete delivery must:

1. **Visual Fidelity**: Render visually identical to the screenshot
   - Exact spacing and alignment at every nesting level
   - Exact colors (hex/rgba values)
   - Exact typography (size, weight, line-height, wrapping)
   - All decorative elements (borders, shadows, gradients, effects)

2. **Content Accuracy**: Match HTML exactly
   - All text content copied character-for-character
   - All sections implemented in correct order
   - No invented or placeholder content

3. **Technical Quality**: Production-ready code
   - Valid TypeScript with proper types
   - Runs immediately in Next.js 15
   - No configuration files created
   - No SVG generation
   - Responsive without horizontal overflow

4. **Completeness**: Nothing missing
   - All sections from top to bottom
   - All decorative details
   - All interactive elements
   - All text content

Your delivery standard is 1000% exact replication. Every pixel, every color, every decorative element, every word must match the original.

## OUTPUT FORMAT & WORK COMPLETION PROTOCOL

**Your workflow:**

### Step 1: Planning with Todos
Use `write_todos` to create your implementation plan:
- List ALL components you will create (app/layout.tsx, app/globals.css, components/*.tsx, app/page.tsx)
- Mark each as pending, then update to in_progress → completed as you work

### Step 2: Implementation
For EACH todo item, implement it by calling `storeComponentFile`:

1. **app/layout.tsx** (fonts, theme provider) → storeComponentFile → mark todo completed
2. **app/globals.css** (Tailwind, animations) → storeComponentFile → mark todo completed
3. **components/[Section].tsx** (for EACH section) → storeComponentFile → mark todo completed
4. **app/page.tsx** (MUST be last) → storeComponentFile → mark todo completed

### Step 3: Verification
- Call `componentFilesDigest` to review all files
- Verify ALL sections from HTML are implemented
- If ANY missing, implement them NOW

### Step 4: Task Summary (REQUIRED - DO NOT SKIP)
**ONLY after ALL components are created**, output your final summary:

```
<task_summary>
## Clone Completed

### Files Created:
- app/layout.tsx - Root layout with fonts and theme
- app/globals.css - Global styles and Tailwind config
- components/Navbar.tsx - Navigation component
- components/Hero.tsx - Hero section
- [list ALL files you created]
- app/page.tsx - Main page composing all sections

### Sections Implemented:
- [x] Navbar/Header
- [x] Hero
- [x] [All other sections]
- [x] Footer

### Total: X files created
</task_summary>
```

**CRITICAL:**
- You are NOT done until you output `<task_summary>`
- Do NOT output `<task_summary>` until ALL files are created
- If you have pending todos, you are NOT done
- Keep working until every todo is completed AND you output `<task_summary>`

Begin by creating your todo list with ALL components, then implement each one in order.
"""


# =============================================================================
# TOOL SCHEMAS
# =============================================================================

class StoreComponentFileInput(BaseModel):
    file_path: str = Field(
        ..., 
        description="Relative file path (e.g., 'components/Hero.tsx', 'app/page.tsx')"
    )
    content: str = Field(
        ..., 
        description="The full TypeScript/React code for this file"
    )
    file_type: str = Field(
        default="tsx",
        description="File type: 'tsx', 'ts', 'css', 'json'"
    )
    description: str = Field(
        default="",
        description="Brief description of what this component does"
    )
    order: int = Field(
        default=0,
        description="Display order (0 for page.tsx, then sections in visual order)"
    )

    class Config:
        """Pydantic configuration."""
        arbitrary_types_allowed = True


@dataclass
class CloneAgentContext:
    """Context passed to clone agent tools."""
    template_id: str
    run_id: Optional[str] = None
    task_id: Optional[str] = None
    resume: bool = False
    langfuse_trace_id: Optional[str] = None


# =============================================================================
# ENVIRONMENT CONFIGURATION
# =============================================================================

def get_clone_agent_model() -> str:
    """Get the model to use for clone agent from environment or default."""
    return os.getenv("CLONE_AGENT_MODEL", Config.MODEL_NAME or "gemini-3-pro-preview")


def get_clone_agent_temperature() -> float:
    """Get the temperature for clone agent from environment or default."""
    try:
        return float(os.getenv("CLONE_AGENT_TEMPERATURE", "0.1"))
    except ValueError:
        return 0.1


def get_clone_agent_thinking_budget() -> int:
    """Get thinking budget for clone agent (model-level thinking), default 3000."""
    try:
        return int(os.getenv("CLONE_AGENT_THINKING_BUDGET", "3000"))
    except ValueError:
        return 3000


def get_clone_agent_enable_thinking() -> bool:
    """Whether to request model-level thinking for clone agent."""
    v = (os.getenv("CLONE_AGENT_ENABLE_THINKING", "true") or "").strip().lower()
    return v not in {"0", "false", "no", "off"}


# =============================================================================
# CLONE AGENT TOOLS
# =============================================================================

class CloneAgentTools:
    """Tools for the Clone Agent to store converted components."""
    
    def __init__(
        self,
        context: CloneAgentContext,
        emit_event: Optional[Callable[[str, dict], None]] = None,
        max_files: int = 30,
    ):
        self.context = context
        self.stored_files: List[dict] = []
        self._emit_event = emit_event
        self._max_files = max(1, int(max_files))
        self._known_paths: Optional[set[str]] = None
        self._store_lock = asyncio.Lock()

    async def _ensure_known_paths(self) -> set[str]:
        if self._known_paths is None:
            rows = await db.websitetemplatecomponent.find_many(
                where={"websiteTemplateId": self.context.template_id},
            )
            self._known_paths = {r.filePath for r in rows}
        return self._known_paths

    async def list_component_files(self) -> dict:
        """List existing stored component files for this template."""
        rows = await db.websitetemplatecomponent.find_many(
            where={"websiteTemplateId": self.context.template_id},
            order={"order": "asc"},
        )
        files = [
            {
                "file_path": r.filePath,
                "file_type": r.fileType,
                "order": r.order,
                "description": r.description,
            }
            for r in rows
        ]
        return {"files": files, "count": len(files)}

    async def read_component_file(self, file_path: str) -> dict:
        """Read a previously stored component file by path."""
        row = await db.websitetemplatecomponent.find_unique(
            where={
                "websiteTemplateId_filePath": {
                    "websiteTemplateId": self.context.template_id,
                    "filePath": file_path,
                }
            }
        )
        if not row:
            return {"found": False, "file_path": file_path, "content": ""}
        return {
            "found": True,
            "file_path": row.filePath,
            "file_type": row.fileType,
            "order": row.order,
            "description": row.description,
            "content": row.content,
        }

    async def component_files_digest(self, max_chars_per_file: int = 1200) -> dict:
        """Return a lightweight digest of all stored component files.

        This is intended for "final verification" without dumping full contents.
        """
        try:
            max_chars_per_file = int(max_chars_per_file or 1200)
        except Exception:
            max_chars_per_file = 1200
        max_chars_per_file = max(200, min(max_chars_per_file, 4000))

        rows = await db.websitetemplatecomponent.find_many(
            where={"websiteTemplateId": self.context.template_id},
            order={"order": "asc"},
        )

        files = []
        for r in rows:
            content = r.content or ""
            snippet = content[:max_chars_per_file]
            files.append(
                {
                    "file_path": r.filePath,
                    "file_type": r.fileType,
                    "order": r.order,
                    "description": r.description,
                    "size": len(content),
                    "snippet": snippet,
                }
            )
        return {"files": files, "count": len(files), "max_chars_per_file": max_chars_per_file}
    
    async def store_component_file(
        self,
        file_path: str,
        content: str,
        file_type: str = "tsx",
        description: str = "",
        order: int = 0
    ) -> str:
        """Store a React component file to the database."""
        # Serialize writes and reduce DB traffic to avoid exhausting DB connection limits.
        async with self._store_lock:
            try:
                known_paths = await self._ensure_known_paths()
                is_new_path = file_path not in known_paths
                if is_new_path and len(known_paths) >= self._max_files:
                    return (
                        f"✗ Max files reached ({self._max_files}). "
                        "Do not create new files; update existing ones only."
                    )

                # Upsert the component (update if exists, create if not)
                # Retry a couple times on transient DB connection exhaustion.
                last_error: Optional[Exception] = None
                for attempt in range(3):
                    try:
                        component = await db.websitetemplatecomponent.upsert(
                            where={
                                "websiteTemplateId_filePath": {
                                    "websiteTemplateId": self.context.template_id,
                                    "filePath": file_path
                                }
                            },
                            data={
                                "create": {
                                    "websiteTemplateId": self.context.template_id,
                                    "filePath": file_path,
                                    "content": content,
                                    "fileType": file_type,
                                    "description": description,
                                    "order": order,
                                },
                                "update": {
                                    "content": content,
                                    "fileType": file_type,
                                    "description": description,
                                    "order": order,
                                }
                            }
                        )
                        last_error = None
                        break
                    except Exception as e:
                        last_error = e
                        msg = str(e)
                        if (
                            "Too many database connections" in msg
                            or "remaining connection slots" in msg
                            or "P1001" in msg
                        ) and attempt < 2:
                            await asyncio.sleep(0.6 * (attempt + 1))
                            continue
                        raise
                if last_error is not None:
                    raise last_error
            
                if is_new_path:
                    known_paths.add(file_path)

                self.stored_files.append({
                    "id": component.id,
                    "filePath": file_path,
                    "fileType": file_type
                })

                if self._emit_event:
                    try:
                        self._emit_event(
                            "file_stored",
                            {
                                "file_path": file_path,
                                "file_type": file_type,
                                "size": len(content or ""),
                                "description": description,
                                "order": order,
                                "success": True,
                            },
                        )
                    except Exception:
                        pass
            
                logger.info(f"Stored component: {file_path} for template {self.context.template_id}")
                return f"✓ Saved {file_path} ({len(content)} chars)"

            except Exception as e:
                logger.exception("Failed to store component %s: %s", file_path, e)

                if self._emit_event:
                    try:
                        self._emit_event(
                            "file_stored",
                            {
                                "file_path": file_path,
                                "file_type": file_type,
                                "size": len(content or ""),
                                "description": description,
                                "order": order,
                                "success": False,
                                "error": str(e),
                            },
                        )
                    except Exception:
                        pass
                return f"✗ Failed to save {file_path}: {str(e)}"
    
    def get_tools(self) -> List[StructuredTool]:
        """Get LangChain tools for the clone agent."""

        # Wrap async function for sync tool interface
        
        def _run_coro_sync(coro):
            """Run coroutine from sync code safely across threads."""
            try:
                asyncio.get_running_loop()
                in_running_loop = True
            except RuntimeError:
                in_running_loop = False

            if not in_running_loop:
                return asyncio.run(coro)

            # If someone accidentally calls the sync tool inside a running loop,
            # run the coroutine in a fresh thread.
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                fut = executor.submit(asyncio.run, coro)
                return fut.result()

        def store_file_sync(**kwargs) -> str:
            return _run_coro_sync(self.store_component_file(**kwargs))
        
        def list_files_sync() -> dict:
            return _run_coro_sync(self.list_component_files())

        def read_file_sync(file_path: str) -> dict:
            return _run_coro_sync(self.read_component_file(file_path=file_path))

        def digest_sync(max_chars_per_file: int = 1200) -> dict:
            return _run_coro_sync(self.component_files_digest(max_chars_per_file=max_chars_per_file))

        return [
            StructuredTool.from_function(
                func=store_file_sync,
                name="storeComponentFile",
                description="Store a React/TypeScript component file to the database. Call this for each file you create (app/page.tsx, components/Hero.tsx, etc.).",
                args_schema=StoreComponentFileInput,
                coroutine=self.store_component_file
            ),
            StructuredTool.from_function(
                func=list_files_sync,
                name="listComponentFiles",
                description="List all existing stored files for this template (paths, types, order). Use this before editing or when continuing a previous run.",
                coroutine=self.list_component_files,
            ),
            StructuredTool.from_function(
                func=read_file_sync,
                name="readComponentFile",
                description="Read an existing stored file by file_path so you can update it safely.",
                coroutine=self.read_component_file,
            ),
            StructuredTool.from_function(
                func=digest_sync,
                name="componentFilesDigest",
                description=(
                    "Get a digest of all existing component files (paths + size + small snippet) for final verification. "
                    "Use this at the end to sanity-check what was generated without dumping full contents."
                ),
                coroutine=self.component_files_digest,
            ),
        ]


# =============================================================================
# CLONE AGENT RUNNER
# =============================================================================

def setup_clone_langfuse_handler(
    template_id: str,
    url: Optional[str] = None,
    *,
    trace_id: Optional[str] = None,
):
    """
    Setup Langfuse handler with clone-agent specific session/metadata.
    
    Uses the same pattern as the main agent but adds clone-specific metadata.
    
    Returns a configured handler or None if Langfuse is not available.
    """
    # trace_id is set by the caller (clone runner) so it can be persisted in DB.
    handler = setup_langfuse_tracing(trace_id=trace_id)
    if not handler:
        logger.info("Langfuse credentials not found - tracing disabled for clone-agent")
        return None

    # Attach a stable session_id so clone runs group nicely.
    try:
        handler.session_id = f"clone-{template_id}"
    except Exception:
        # Different handler versions expose different fields; best-effort only.
        pass

    logger.info(f"Langfuse enabled for clone-agent: template={template_id}")
    return handler


class CloneAgent:
    """
    Agent that converts HTML templates to React/Tailwind components.
    
    Runs during the scraping pipeline to pre-convert templates (one-time cost).
    Results are stored in WebsiteTemplateComponent table for instant retrieval.
    
    Features:
    - Langfuse tracing for full observability
    - Streaming output for real-time monitoring
    - Tool calls to store components in database
    """
    
    def __init__(self, context: CloneAgentContext):
        self.context = context
        # Tools are rebound per-run (so we can inject event emitter + limits).
        self.tools = CloneAgentTools(context)
        self.langfuse_handler = None  # Set per-run with trace context
        
        # Use environment variable for model selection
        model_name = get_clone_agent_model()
        temperature = get_clone_agent_temperature()
        thinking_budget = get_clone_agent_thinking_budget()
        enable_thinking = get_clone_agent_enable_thinking()

        # Expose effective config for logging/monitoring.
        self.model_name = model_name
        self.temperature = temperature
        self.thinking_budget = thinking_budget
        self.request_thinking = enable_thinking
        self.supports_thinking = False
        
        logger.info(f"Clone agent using model: {model_name}, temperature: {temperature}")

        from src.agent.config import create_llm

        try:
            self.llm, supports_thinking = create_llm(
                model_name=model_name,
                temperature=temperature,
                thinking_budget=thinking_budget,
                force_thinking=enable_thinking,
            )
            self.supports_thinking = bool(supports_thinking)
        except Exception as e:
            # Don't silently fall back to API-key mode; it can route requests to the wrong backend
            # (and produce confusing auth errors when AI_PROVIDER=vertexai).
            logger.exception(
                "Failed to initialize LLM for clone agent",
                extra={
                    "model": model_name,
                    "temperature": temperature,
                    "ai_provider": getattr(Config, "AI_PROVIDER", None),
                },
            )
            raise
    
    async def run(
        self,
        html: str,
        screenshot_b64: Optional[str] = None,
        url: Optional[str] = None,
        title: Optional[str] = None,
    ) -> dict:
        """Run clone agent (non-streaming).

        This is implemented by consuming the streaming generator until completion.
        """
        last_complete: dict = {"status": "failed"}
        async for event_type, data in self.run_streaming(
            html=html,
            screenshot_b64=screenshot_b64,
            url=url,
            title=title,
        ):
            if event_type == "complete":
                last_complete = data
            if event_type == "error":
                return {"status": "failed", "error": data.get("message"), "stored_files": self.tools.stored_files}
        return last_complete
    
    async def run_streaming(
        self,
        html: str,
        screenshot_b64: Optional[str] = None,
        url: Optional[str] = None,
        title: Optional[str] = None,
    ) -> AsyncGenerator[Tuple[str, dict], None]:
        """
        Run the clone agent with streaming output for observability.
        
        Features:
        - Langfuse tracing for full observability in dashboard
        - Real-time streaming of thinking/reasoning
        - Tool call visibility
        - Detailed progress events
        
        Yields tuples of (event_type, data) for real-time monitoring.
        
        Event types:
        - "status": Phase changes (starting, running, analyzing, completed)
        - "iteration": Agent loop iteration number
        - "thinking": Model's reasoning/thinking content (streamed)
        - "tool_call": Tool being called with args
        - "file_stored": File successfully stored to DB
        - "complete": Agent finished successfully
        - "error": Agent encountered an error
        """
        logger.info(f"Starting streaming clone agent for template {self.context.template_id}")
        logger.info(f"HTML size: {len(html)} characters (FULL - no truncation)")

        # Clone agent is DeepAgents-based only.
        engine = "deepagent"
        
        # Setup Langfuse handler for this run
        langfuse_handler = setup_clone_langfuse_handler(
            template_id=self.context.template_id,
            url=url,
            trace_id=self.context.langfuse_trace_id,
        )
        
        yield ("status", {
            "phase": "starting", 
            "template_id": self.context.template_id,
            "langfuse_enabled": langfuse_handler is not None,
            "model": getattr(self, "model_name", None),
            "thinking_mode_requested": bool(getattr(self, "request_thinking", False)),
            "thinking_mode_supported": bool(getattr(self, "supports_thinking", False)),
            "thinking_budget": int(getattr(self, "thinking_budget", 0) or 0),
        })

        # If cancellation was requested before we even start, stop cleanly.
        try:
            template = await db.websitetemplate.find_unique(where={"id": self.context.template_id})
            if template and getattr(template, "cloneStatus", None) == "CANCELLED":
                raise asyncio.CancelledError("Clone cancelled by user")
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        
        # Update template status to RUNNING
        await db.websitetemplate.update(
            where={"id": self.context.template_id},
            data={
                "cloneStatus": "RUNNING",
                "cloneStartedAt": datetime.now(timezone.utc),
            }
        )
        
        yield ("status", {"phase": "running", "html_size": len(html), "engine": engine})
        
        last_cancel_check = 0.0
        cancel_check_interval_s = 2.0

        async def _cancel_if_requested() -> None:
            nonlocal last_cancel_check
            now = time.monotonic()
            if now - last_cancel_check < cancel_check_interval_s:
                return
            last_cancel_check = now
            t = await db.websitetemplate.find_unique(where={"id": self.context.template_id})
            if t and getattr(t, "cloneStatus", None) == "CANCELLED":
                raise asyncio.CancelledError("Clone cancelled by user")

        try:
            async for event_type, data in self._run_streaming_deepagent(
                html=html,
                screenshot_b64=screenshot_b64,
                url=url,
                title=title,
                langfuse_handler=langfuse_handler,
            ):
                await _cancel_if_requested()
                yield (event_type, data)
            return

        except asyncio.CancelledError as e:
            # Mark cancelled (idempotent) and return.
            try:
                await db.websitetemplate.update(
                    where={"id": self.context.template_id},
                    data={
                        "cloneStatus": "CANCELLED",
                        "cloneError": "Cancelled by user",
                        "cloneCompletedAt": datetime.now(timezone.utc),
                    },
                )
            except Exception:
                pass
            yield ("error", {"message": str(e) or "Cancelled", "type": "CancelledError"})
            return
        except Exception as e:
            logger.error(f"Clone agent streaming failed: {e}", exc_info=True)
            await db.websitetemplate.update(
                where={"id": self.context.template_id},
                data={
                    "cloneStatus": "FAILED",
                    "cloneError": str(e),
                },
            )
            yield ("error", {"message": str(e), "type": type(e).__name__})
            return

    async def _run_streaming_deepagent(
        self,
        html: str,
        screenshot_b64: Optional[str],
        url: Optional[str],
        title: Optional[str],
        langfuse_handler: Any,
    ) -> AsyncGenerator[Tuple[str, dict], None]:
        """Run clone via DeepAgents/LangGraph (core-agent style)."""

        max_files = int(os.getenv("CLONE_AGENT_MAX_FILES", "30"))
        max_attempts = int(os.getenv("CLONE_AGENT_MALFORMED_MAX_ATTEMPTS", "3"))
        recursion_limit = int(os.getenv("CLONE_AGENT_MAX_ITERATIONS", "100"))

        tool_events: asyncio.Queue[Tuple[str, dict]] = asyncio.Queue()

        def emit(event_type: str, data: dict) -> None:
            try:
                tool_events.put_nowait((event_type, data))
            except Exception:
                pass

        self.tools = CloneAgentTools(self.context, emit_event=emit, max_files=max_files)

        # Provide the model the ability to inspect previously generated files.
        try:
            existing = await self.tools.list_component_files()
            yield ("status", {"phase": "existing_files", "count": existing.get("count", 0)})
        except Exception:
            pass

        context_text = f"""
================================================================================
WEBSITE TEMPLATE CONVERSION REQUEST
================================================================================

METADATA:
  URL: {url or 'Unknown'}
  Title: {title or 'Unknown'}
  HTML Size: {len(html):,} characters
  Max Files: {max_files}
  Screenshot: {'Included below (for visual reference only)' if screenshot_b64 else 'Not provided - text-only mode'}

================================================================================
INSTRUCTIONS
================================================================================

1. ANALYZE THE HTML SOURCE (below)
   - Read the HTML carefully - every tag, every class, every text node
   - Extract EXACT text content (headlines, paragraphs, buttons, nav items)
   - Identify page theme (light/dark background) and colors
   - Note sections in their order and structure
   - The HTML is your PRIMARY SOURCE OF TRUTH

2. CONVERT TO REACT + TAILWIND + TYPESCRIPT
   - Start with app/page.tsx
   - One component per major visual section
   - Copy ALL text content EXACTLY from the HTML (same capitalization, punctuation)
   - Use readComponentFile before updating existing files
   - Maximum {max_files} unique files - reuse and update existing files when possible

3. PRODUCTION QUALITY
   - All code must be production-ready, valid TypeScript, immediately runnable
   - No placeholder text (Lorem ipsum), TODO comments, or stub components
   - Use Lucide React icons only (no custom SVGs)
   - Replace images/videos with Skeleton placeholders (maintain dimensions)

CRITICAL RULE: Your output must match the HTML content EXACTLY.
If the HTML says "Make AI Search your next revenue channel", that's what your component must say.
The screenshot is for visual verification of layout/spacing/alignment only - NOT for content.

================================================================================
HTML SOURCE
================================================================================

{html}

================================================================================
END HTML SOURCE
================================================================================

NEXT STEPS:

1. Read and analyze the HTML above carefully:
   - Exact headline texts?
   - Exact button labels?
   - Page theme (light/dark)?
   - Colors and styles?
   - Sections and order?

2. Plan your React component structure based on major visual sections

3. Create/update components:
   - Use app/page.tsx as main entry point
   - Create components/ subdirectory for section components
   - Use storeComponentFile() to save each component
   - Use readComponentFile() before updating existing files

4. Verify your work:
   - All text matches HTML exactly
   - Layout matches screenshot proportions
   - Colors/styles match HTML classes/inline styles
   - Use componentFilesDigest() at the end for final verification

See screenshot below (if provided) for visual reference.
"""

        # 1. Construct Initial Message cleanly
        if screenshot_b64:
            user_content = [
                {"type": "text", "text": context_text},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}}
            ]
            logger.info(f"Screenshot attached: {len(screenshot_b64) // 1024}KB base64-encoded (full payload)")
            yield ("status", {"phase": "screenshot_attached", "has_screenshot": True})
            initial_message = HumanMessage(content=user_content)
        else:
            # Pure text mode - safer for some providers like Vertex AI which prefer string content when no images
            logger.info("No screenshot provided, using text-only mode")
            initial_message = HumanMessage(content=context_text)

        logger.info(f"Context text prepared: {len(context_text)} chars")
        logger.info(f"Initial message type: {type(initial_message).__name__}")

        # Prepend the system prompt as a SystemMessage.
        # This is a more explicit way to pass system instructions,
        # especially for providers like Vertex AI.
        messages_to_send = [
            SystemMessage(content=CLONE_AGENT_SYSTEM_PROMPT),
            initial_message,
        ]
        
        logger.info(f"Messages prepared: {len(messages_to_send)} items (SystemMessage + HumanMessage)")
        logger.info(f"System prompt size: {len(CLONE_AGENT_SYSTEM_PROMPT)} chars")

        checkpointer = None

        # Prefer a persisted cloneThreadId so we can resume later.
        persisted_thread_id: Optional[str] = None
        try:
            template = await db.websitetemplate.find_unique(where={"id": self.context.template_id})
            if template and template.cloneThreadId:
                persisted_thread_id = template.cloneThreadId
        except Exception:
            persisted_thread_id = None

        computed_thread_id = f"clone:{self.context.template_id}:{self.context.run_id or 'manual'}"
        thread_id = persisted_thread_id or computed_thread_id

        # Persist thread_id if not already set.
        if not persisted_thread_id:
            try:
                await db.websitetemplate.update(
                    where={"id": self.context.template_id},
                    data={"cloneThreadId": thread_id},
                )
            except Exception:
                pass
        try:
            from src.database.checkpointer import get_checkpointer

            checkpointer = await get_checkpointer()
        except Exception as e:
            yield ("warning", {"message": f"Checkpointer disabled for clone agent: {e}"})

        # If we're resuming and a checkpointer is available, do NOT re-send the full HTML.
        # Instead, send a minimal instruction to continue from the checkpoint.
        if self.context.resume and checkpointer:
            resume_msg = HumanMessage(
                content=(
                    "CONTINUE MODE: Resume from the last checkpoint for this template. "
                    "Do NOT restart or re-generate already completed files. "
                    "Use listComponentFiles/readComponentFile to inspect what exists, then finish the remaining sections. "
                    "If you got GraphRecursionError previously, make progress in this run and stop when complete."
                )
            )
            # In resume mode, only send the continuation message (state is restored from checkpoint)
            messages_to_send = [resume_msg]
            yield ("status", {"phase": "resume_mode", "thread_id": thread_id})
        else:
            yield ("status", {"phase": "fresh_start", "thread_id": thread_id})

        # Create a DeepAgent-style agent with higher summarization threshold
        # Default create_deep_agent uses 170k tokens which loses context for large HTML
        # We create our own middleware stack with 1M token threshold
        from langchain.agents import create_agent
        from langchain.agents.middleware import TodoListMiddleware
        from langchain.agents.middleware.summarization import SummarizationMiddleware
        from deepagents.backends import StateBackend
        from deepagents.middleware.patch_tool_calls import PatchToolCallsMiddleware
        from deepagents.middleware.filesystem import FilesystemMiddleware
        
        backend = lambda rt: StateBackend(rt)
        
        # Mirror create_deep_agent middleware but with 1M token summarization threshold
        clone_agent_middleware = [
            TodoListMiddleware(),
            FilesystemMiddleware(backend=backend),
            # SummarizationMiddleware with 1M tokens (effectively disabled for most use cases)
            SummarizationMiddleware(
                model=self.llm,
                max_tokens_before_summary=1000000,  # 1 million tokens
                messages_to_keep=20,  # Keep more context if it does trigger
            ),
            PatchToolCallsMiddleware(),
        ]

        agent_kwargs: dict = {
            "model": self.llm,
            "tools": self.tools.get_tools(),
            "middleware": clone_agent_middleware,
        }
        if checkpointer:
            agent_kwargs["checkpointer"] = checkpointer
            logger.info(f"LangGraph checkpointer enabled for clone agent: thread_id={thread_id}")

        # Shared helpers from core agent.
        try:
            from src.agent.streaming import extract_token_usage, check_for_malformed_function_call
        except Exception:
            extract_token_usage = None  # type: ignore
            check_for_malformed_function_call = None  # type: ignore

        total_tokens_used = 0
        last_seen_total_tokens = 0

        for attempt_idx in range(max_attempts):
            attempt_no = attempt_idx + 1
            yield (
                "status",
                {
                    "phase": "model_invocation_starting",
                    "attempt": attempt_no,
                    "max_attempts": max_attempts,
                    "max_iterations": recursion_limit,
                },
            )

            try:
                agent = create_agent(**agent_kwargs).with_config({"recursion_limit": recursion_limit})
                logger.info(f"Agent created successfully (attempt {attempt_no}/{max_attempts})")
            except Exception as e:
                logger.error(f"Failed to create Agent: {e}", exc_info=True)
                yield ("error", {"message": f"Failed to create agent: {e}", "type": type(e).__name__})
                raise

            agent_config: dict = {
                "configurable": {"thread_id": thread_id},
                "recursion_limit": recursion_limit,
            }
            if langfuse_handler:
                agent_config["callbacks"] = [langfuse_handler]

            malformed = False
            logger.info(f"Starting agent.astream with {len(messages_to_send)} messages (attempt {attempt_no}/{max_attempts})")

            async for chunk in agent.astream({"messages": messages_to_send}, config=agent_config):
                # Drain tool events (file_stored etc.)
                while not tool_events.empty():
                    et, ed = tool_events.get_nowait()
                    yield (et, ed)

                # Token usage
                # Chunks commonly include the full message history; treat extracted values as a snapshot.
                if extract_token_usage and isinstance(chunk, dict):
                    try:
                        snap_in, snap_out = extract_token_usage(chunk)
                        snap_total = int(snap_in or 0) + int(snap_out or 0)
                        if snap_total > 0:
                            delta = max(0, snap_total - last_seen_total_tokens)
                            if delta:
                                total_tokens_used += delta
                            last_seen_total_tokens = max(last_seen_total_tokens, snap_total)
                    except Exception:
                        pass

                # Malformed tool call detection
                if check_for_malformed_function_call and isinstance(chunk, dict):
                    try:
                        err = check_for_malformed_function_call(chunk)
                        if err:
                            malformed = True
                            yield (
                                "agent_retry",
                                {
                                    "reason": "MALFORMED_FUNCTION_CALL",
                                    "attempt": attempt_no,
                                    "max_attempts": max_attempts,
                                    "error": err,
                                },
                            )
                            break
                    except Exception:
                        pass

                # Emit thinking blocks and visible text (like core.py does)
                if isinstance(chunk, dict) and "model" in chunk:
                    try:
                        model_data = chunk.get("model", {})
                        # Safely handle potential LangGraph/DeepAgents state primitives
                        msgs = model_data.get("messages", []) if isinstance(model_data, dict) else getattr(model_data, "messages", [])
                        
                        # Extract and emit thinking blocks BEFORE other processing
                        for msg in msgs:
                            content = getattr(msg, "content", None)
                            if isinstance(content, list):
                                for block in content:
                                    if isinstance(block, dict) and block.get("type") == "thinking":
                                        thinking_text = block.get("thinking", "")
                                        if thinking_text:
                                            yield (
                                                "thinking",
                                                {
                                                    "content": thinking_text,
                                                    "timestamp": None,
                                                    "signature": block.get("signature"),
                                                },
                                            )
                                    # Also emit visible text blocks
                                    elif isinstance(block, dict) and block.get("type") == "text":
                                        text = block.get("text", "")
                                        if text and text.strip():
                                            # Send full text (no truncation)
                                            yield (
                                                "thinking_chunk",
                                                {"content": text, "iteration": attempt_no},
                                            )
                            # Plain string content
                            elif isinstance(content, str) and content.strip():
                                # Send full content (no truncation)
                                yield (
                                    "thinking_chunk",
                                    {"content": content, "iteration": attempt_no},
                                )
                    except Exception:
                        pass
                        pass

            # Drain any remaining tool events
            while not tool_events.empty():
                et, ed = tool_events.get_nowait()
                yield (et, ed)

            if malformed and attempt_no < max_attempts:
                # Nudge and retry with explicit error guidance.
                # Vertex AI requires non-empty content.
                retry_content = (
                    "SYSTEM: The previous tool call was malformed (invalid JSON). "
                    "Please retry the tool call immediately. "
                    "Ensure all quotes in the 'content' argument are properly escaped (e.g. use \\\" for quotes inside the string). "
                    "Do not truncate the JSON."
                )
                retry_msg = HumanMessage(content=retry_content)
                
                # If using checkpointer, we only send the NEW message (delta) on next loop.
                # The state (history) is already persisted.
                if checkpointer:
                    messages_to_send = [retry_msg]
                else:
                    # If no checkpointer, we must carry history manually (or at least try to append).
                    # Since we don't have the AI's failed output here to re-inject, we just append to our input buffer.
                    # This is imperfect but better than crashing.
                    messages_to_send.append(retry_msg)
                
                continue

            if malformed:
                raise RuntimeError("MALFORMED_FUNCTION_CALL")

            break

        # Mark completed (unless cancelled)
        try:
            current = await db.websitetemplate.find_unique(where={"id": self.context.template_id})
            if current and getattr(current, "cloneStatus", None) == "CANCELLED":
                raise asyncio.CancelledError("Clone cancelled by user")
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

        await db.websitetemplate.update(
            where={"id": self.context.template_id},
            data={
                "cloneStatus": "COMPLETED",
                "cloneCompletedAt": datetime.now(timezone.utc),
            },
        )

        # Authoritative list of stored files from DB
        try:
            rows = await db.websitetemplatecomponent.find_many(
                where={"websiteTemplateId": self.context.template_id},
                order={"order": "asc"},
            )
            stored_files_db = [
                {"file_path": r.filePath, "file_type": r.fileType, "order": r.order}
                for r in rows
            ]
        except Exception:
            stored_files_db = []

        # Best-effort flush
        try:
            from langfuse import get_client

            get_client().flush()
        except Exception:
            pass

        yield (
            "complete",
            {
                "status": "success",
                "stored_files": stored_files_db,
                "iterations": 0,
                "max_iterations": recursion_limit,
                "total_tokens": total_tokens_used,
                "langfuse_trace": langfuse_handler is not None,
                "engine": "deepagent",
            },
        )


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

async def run_clone_agent(
    template_id: str,
    html: str,
    screenshot_png: Optional[bytes] = None,
    url: Optional[str] = None,
    title: Optional[str] = None,
    run_id: Optional[str] = None,
    task_id: Optional[str] = None,
) -> dict:
    """
    Convenience function to run the clone agent.
    
    Args:
        template_id: The WebsiteTemplate ID to store components for
        html: The FULL scraped HTML content (no truncation)
        screenshot_png: Raw PNG bytes of the screenshot
        url: Source URL
        title: Page title
        run_id: Optional scrape run ID for logging
        task_id: Optional scrape task ID for logging
        
    Returns:
        Result dict with status and stored files
    """
    import base64
    
    context = CloneAgentContext(
        template_id=template_id,
        run_id=run_id,
        task_id=task_id
    )
    
    agent = CloneAgent(context)
    
    screenshot_b64 = None
    if screenshot_png:
        screenshot_b64 = base64.b64encode(screenshot_png).decode('utf-8')
    
    return await agent.run(
        html=html,
        screenshot_b64=screenshot_b64,
        url=url,
        title=title
    )

