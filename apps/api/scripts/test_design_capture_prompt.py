"""Smoke test for design_capture prompt + schema validation.

This directly calls the same helper used by the scrape pipeline:
- loads the prompt from src/functions/prompts/design_capture_to_embed.txt
- calls Gemini (if GEMINI_API_KEY is configured)
- extracts JSON and validates it against DesignCaptureEmbedSchema

Usage (from apps/api):
  python3 scripts/test_design_capture_prompt.py

Optional:
  ADMIN_SCRAPE_AI_INPUT_TOKENS=12000 python3 scripts/test_design_capture_prompt.py
"""

import asyncio
import base64
import json
import os
import sys
import struct
import zlib


def _ensure_src_on_path() -> None:
    # Allow `from src...` imports when running as a script.
    here = os.path.dirname(os.path.abspath(__file__))
    api_root = os.path.abspath(os.path.join(here, ".."))
    if api_root not in sys.path:
        sys.path.insert(0, api_root)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    length = struct.pack(">I", len(data))
    crc = zlib.crc32(chunk_type)
    crc = zlib.crc32(data, crc)
    crc_bytes = struct.pack(">I", crc & 0xFFFFFFFF)
    return length + chunk_type + data + crc_bytes


def make_solid_png_rgba(width: int = 256, height: int = 256, rgba: tuple[int, int, int, int] = (255, 255, 255, 255)) -> bytes:
    """Create a valid RGBA PNG in-memory (no external deps)."""
    r, g, b, a = rgba
    # Each scanline starts with filter byte 0, followed by RGBA pixels.
    row = bytes([0]) + bytes([r, g, b, a]) * width
    raw = row * height
    compressed = zlib.compress(raw, level=6)

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8-bit RGBA
    return (
        signature
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


async def main() -> int:
    _ensure_src_on_path()

    from src.config.settings import Config
    from src.services.website_template_scrape_runs import (
        DesignCaptureEmbedSchema,
        _ai_design_capture_metadata,
    )
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import HumanMessage

    if not Config.GEMINI_API_KEY:
        print("Missing GEMINI_API_KEY. Add it to apps/api/.env to run this test.")
        return 2

    os.environ.setdefault("ADMIN_SCRAPE_ENABLE_AI_METADATA", "true")

    html = """
<div class=\"min-h-screen bg-white\">
  <header class=\"mx-auto max-w-5xl px-6 py-8\">
    <div class=\"flex items-center justify-between\">
      <div class=\"text-lg font-semibold text-gray-900\">Acme</div>
      <nav class=\"flex gap-6 text-sm text-gray-600\">
        <a href=\"#\">Features</a>
        <a href=\"#\">Pricing</a>
        <a href=\"#\">Docs</a>
      </nav>
      <button class=\"rounded-full bg-black px-4 py-2 text-sm font-medium text-white\">Get Started</button>
    </div>
  </header>

  <main class=\"mx-auto max-w-5xl px-6 pb-16\">
    <section class=\"rounded-3xl border border-gray-200 bg-white p-10 shadow-sm\">
      <h1 class=\"text-4xl font-bold tracking-tight text-gray-900\">Build faster with a clean UI kit</h1>
      <p class=\"mt-4 max-w-2xl text-base leading-relaxed text-gray-600\">Reusable components, sensible defaults, and polished layout primitives for modern product teams.</p>
      <div class=\"mt-8 flex gap-3\">
        <button class=\"rounded-full bg-black px-5 py-3 text-sm font-semibold text-white\">Start free</button>
        <button class=\"rounded-full border border-gray-300 bg-white px-5 py-3 text-sm font-semibold text-gray-900\">View components</button>
      </div>
    </section>
  </main>
</div>
""".strip()

    screenshot_png = make_solid_png_rgba(256, 256, (255, 255, 255, 255))

    result = await _ai_design_capture_metadata(
        html=html,
        url="https://example.com/",
        title="Example UI",
        screenshot_png=screenshot_png,
    )

    if not result:
        print("No result (empty dict). Attempting a debug call to show the underlying error...")

        try:
            # Reproduce the helper's call but without swallowing exceptions.
            model = ChatGoogleGenerativeAI(
                model=Config.MODEL_NAME or "gemini-2.0-flash",
                google_api_key=Config.GEMINI_API_KEY,
                temperature=0.2,
            )

            prompt_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..",
                "src",
                "functions",
                "prompts",
                "design_capture_to_embed.txt",
            )
            with open(prompt_path, "r", encoding="utf-8") as f:
                system_instruction = f.read()

            user_text = (
                "URL: https://example.com/\n"
                "Title: Example UI\n\n"
                "Generated React + Tailwind code that replicates the screenshot:\n"
                "```\n"
                f"{html}\n"
                "```\n"
            )

            content_parts: list[dict] = [{"type": "text", "text": user_text}]
            content_parts.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/png;base64,{base64.b64encode(screenshot_png).decode('utf-8')}"
                    },
                }
            )

            resp = await model.ainvoke(
                [("system", system_instruction), HumanMessage(content=content_parts)]
            )
            content = getattr(resp, "content", None)
            print("Raw model response content:\n")
            print(content)
        except Exception as e:
            print("Debug call failed with exception:")
            print(repr(e))

        print("\nTroubleshooting checklist:")
        print("- GEMINI_API_KEY valid + has access to the chosen model")
        print("- AI_MODEL_NAME (env) points to a multimodal-capable model if using screenshots")
        print("- Network access from this machine")
        print("- langchain_google_genai package is up to date")
        return 1

    # Validate again here and pretty print.
    parsed = DesignCaptureEmbedSchema.model_validate(result)
    print(json.dumps(parsed.model_dump(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
