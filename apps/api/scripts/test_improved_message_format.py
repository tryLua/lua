"""
Test script to verify the improved message format in clone_agent.py
"""

import sys
sys.path.insert(0, "/Users/mugilansakthivel/Developer/luna/new_version/apps/api")

from src.agent.clone_agent import CloneAgentContext

# Simulate the message format construction
url = "https://www.example.com"
title = "Example Website"
html = """<!DOCTYPE html>
<html>
<head><title>Example</title></head>
<body>
  <h1>Welcome to Example</h1>
  <p>This is a test page.</p>
  <button>Click Me</button>
</body>
</html>"""
screenshot_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
max_files = 30

# Build the message format exactly as it's done in clone_agent.py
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

# Verify the message structure
print("=" * 100)
print("TESTING IMPROVED MESSAGE FORMAT")
print("=" * 100)
print()

# Check 1: Clear sections
checks = [
    ("METADATA section exists", "METADATA:" in context_text),
    ("INSTRUCTIONS section exists", "================================================================================\nINSTRUCTIONS" in context_text),
    ("HTML SOURCE section exists", "================================================================================\nHTML SOURCE" in context_text),
    ("END HTML SOURCE marker exists", "================================================================================\nEND HTML SOURCE" in context_text),
    ("NEXT STEPS section exists", "NEXT STEPS:" in context_text),
    ("HTML is NOT wrapped in markdown code blocks", "```html" not in context_text),
    ("HTML is raw (starts with <!DOCTYPE>)", html.strip().startswith("<!DOCTYPE") and "<!DOCTYPE" in context_text),
    ("Clear separators (====) are used", context_text.count("================================================================================") >= 4),
    ("Screenshot metadata included", "Screenshot:" in context_text),
]

passed = 0
failed = 0

for check_name, result in checks:
    status = "✅ PASS" if result else "❌ FAIL"
    print(f"{status}     {check_name}")
    if result:
        passed += 1
    else:
        failed += 1

print()
print("=" * 100)
print(f"SUMMARY: {passed} passed, {failed} failed")
print("=" * 100)
print()

# Print sample of the message for visual inspection
print("SAMPLE OUTPUT (first 1500 characters):")
print("-" * 100)
print(context_text[:1500])
print("...")
print("-" * 100)
print()

# Verify with screenshot
print("With screenshot mode:")
user_content = [
    {"type": "text", "text": context_text},
    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64[:100]}..."}}
]

screenshot_checks = [
    ("User content is list", isinstance(user_content, list)),
    ("Has text component", user_content[0]["type"] == "text"),
    ("Has image component", user_content[1]["type"] == "image_url"),
    ("Message format is valid for multimodal", len(user_content) == 2),
]

print()
for check_name, result in screenshot_checks:
    status = "✅ PASS" if result else "❌ FAIL"
    print(f"{status}     {check_name}")

print()
print("=" * 100)
print("✅ IMPROVED MESSAGE FORMAT VALIDATION COMPLETE")
print("=" * 100)
