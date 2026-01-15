import logging
import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urljoin

from playwright.async_api import Browser
from playwright.async_api import BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


# =============================================================================
# DATA URL STRIPPING PATTERNS
# =============================================================================
#
# We want to REMOVE large base64-encoded images/videos (bloat, storage waste)
# but PRESERVE small decorative SVG patterns (URL-encoded, typically <2KB).
#
# Examples to REMOVE:
#   - data:image/png;base64,iVBORw0KGgo... (large photo)
#   - data:video/mp4;base64,AAAAIGZ0e... (video)
#
# Examples to PRESERVE:
#   - data:image/svg+xml,%3Csvg...%3E (URL-encoded SVG pattern, small)
#   - data:image/svg+xml;charset=utf-8,%3Csvg... (decorative border/pattern)
#

# Match ONLY base64-encoded data URLs (image/video), NOT URL-encoded SVGs
# The key is ";base64," - URL-encoded SVGs use ",%3C" or ",<" directly
_DATA_URL_RE = re.compile(
    r"data:(?:image|video)/[^;]+;base64,[A-Za-z0-9+/=\s]+",
    flags=re.IGNORECASE,
)

# For CSS url() - only strip BASE64 data URLs, preserve URL-encoded SVGs
# This specifically targets: url("data:image/...;base64,...")
_DATA_URL_IN_CSS_RE = re.compile(
    r"url\(\s*(['\"]?)data:(?:image|video)/[^;]+;base64,[^)]+\1\s*\)",
    flags=re.IGNORECASE,
)

_MEDIA_URL_IN_CSS_RE = re.compile(
    r"url\(\s*(['\"]?)([^)]+?\.(?:png|jpe?g|gif|webp|svg|avif|mp4|webm|mov))(?:\?[^)]*)?\1\s*\)",
    flags=re.IGNORECASE,
)

_CSS_URL_RE = re.compile(
    r"url\(\s*(?P<q>['\"]?)(?P<u>[^'\"\)]+)(?P=q)\s*\)",
    flags=re.IGNORECASE,
)

_CSS_IMPORT_RE = re.compile(
    r"@import\s+(?:url\()?\s*(?P<q>['\"])(?P<u>[^'\"]+)(?P=q)\s*\)?\s*(?:[^;]*?)\s*;",
    flags=re.IGNORECASE,
)


def _strip_base64_data_from_html(html: str) -> str:
    """Remove large base64-encoded images/videos from HTML while PRESERVING small decorative SVG patterns.

    This strips:
    - data:image/png;base64,... (large photos)
    - data:video/mp4;base64,... (videos)
    - url("data:image/jpeg;base64,...") in CSS
    - Large SVG patterns (>750 chars) to save AI tokens

    This PRESERVES:
    - Small URL-encoded SVG patterns (<750 chars) for decorative borders/stripes

    The distinction is ";base64," vs URL-encoded content, plus size limit.
    """
    if not html:
        return html

    # Strip base64-encoded data URLs in attributes (preserves URL-encoded SVGs)
    html = _DATA_URL_RE.sub("", html)

    # Strip base64 data URLs in CSS url() (preserves URL-encoded SVGs)
    html = _DATA_URL_IN_CSS_RE.sub('url("")', html)
    
    # Strip large SVG data URLs that exceed size limit
    def _strip_large_svg(match: re.Match) -> str:
        url_content = match.group(0)
        # If it's a small SVG pattern, keep it
        if len(url_content) <= _MAX_SVG_PATTERN_SIZE:
            return url_content
        # Large SVG - strip it
        return 'url("")'
    
    # Find and strip large SVG data URLs in CSS
    html = re.sub(
        r"url\(\s*(['\"]?)data:image/svg\+xml[^)]+\1\s*\)",
        _strip_large_svg,
        html,
        flags=re.IGNORECASE,
    )
    
    return html


# Max size for preserved SVG patterns (~3x a small 6x6 decorative pattern)
# Larger SVGs get stripped to save AI tokens
_MAX_SVG_PATTERN_SIZE = 750


def _is_small_svg_pattern(value: str) -> bool:
    """Check if value contains a small inline SVG pattern worth preserving.
    
    Small decorative SVGs (borders, stripes, dots) are kept.
    Large SVGs (icons, illustrations) are stripped to save tokens.
    """
    lower = value.lower()
    
    # Must be an SVG data URL
    if "data:image/svg+xml" not in lower and "%3csvg" not in lower:
        return False
    
    # Check size - only preserve small patterns
    return len(value) <= _MAX_SVG_PATTERN_SIZE


def _strip_media_from_html(html: str) -> str:
    """Remove media elements/URLs from captured HTML.

    Goal: keep layout + typography + colors, but drop images/videos.
    Base64 is stripped elsewhere (always).
    
    PRESERVES: Small inline SVG data URLs (<750 chars) for decorative patterns.
    STRIPS: Large SVGs, external URLs, base64 images.
    """
    if not html:
        return html

    # Remove whole media containers first.
    html = re.sub(r"<picture\b[\s\S]*?</picture\s*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"<video\b[\s\S]*?</video\s*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"<audio\b[\s\S]*?</audio\s*>", "", html, flags=re.IGNORECASE)

    # Remove standalone tags.
    html = re.sub(r"<img\b[^>]*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"<source\b[^>]*>", "", html, flags=re.IGNORECASE)

    # Strip CSS media URLs (non-data URLs) but keep other CSS.
    html = _MEDIA_URL_IN_CSS_RE.sub('url("")', html)
    
    # Strip external URLs and large SVGs in background-image.
    # Only preserve small decorative SVG patterns.
    def _replace_background_image(match: re.Match) -> str:
        full_match = match.group(0)
        value = match.group(1) if match.lastindex else ""
        
        # Only preserve small SVG patterns
        if _is_small_svg_pattern(value):
            return full_match
            
        # Strip everything else (external URLs, large SVGs)
        return "background-image: none;"
    
    html = re.sub(
        r"background-image\s*:\s*([^;]+);?",
        _replace_background_image,
        html,
        flags=re.IGNORECASE,
    )

    return html


@dataclass
class ScrapeResult:
    url: str
    title: Optional[str]
    html: str
    screenshot_png: Optional[bytes]
    css_text: Optional[str] = None

    @property
    def css(self) -> Optional[str]:
        # Backwards compatibility: older scripts referenced `.css`.
        return self.css_text


class ScrapeSession:
    """Reusable Playwright session for scraping multiple URLs."""

    def __init__(self, *, headless: bool = True):
        self.headless = headless
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    async def __aenter__(self) -> "ScrapeSession":
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=self.headless)
        self._context = await self._browser.new_context()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        try:
            if self._context:
                await self._context.close()
        finally:
            try:
                if self._browser:
                    await self._browser.close()
            finally:
                if self._playwright:
                    await self._playwright.stop()

    async def scrape(
        self,
        url: str,
        *,
        timeout_ms: int = 45_000,
        wait_until: str = "networkidle",
        take_screenshot: bool = True,
        strip_media: bool = False,
        dismiss_popups: bool = True,
        auto_scroll: bool = True,
        auto_scroll_step_px: int = 800,
        auto_scroll_pause_ms: int = 200,
    ) -> ScrapeResult:
        if not self._context:
            raise RuntimeError("ScrapeSession not initialized")

        raw_url = (url or "").strip()
        if not raw_url:
            raise RuntimeError("Invalid URL")

        parsed = urlparse(raw_url)
        if not parsed.scheme:
            raw_url = f"https://{raw_url}"
            parsed = urlparse(raw_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise RuntimeError(f"Invalid URL: {url}")

        page = await self._context.new_page()
        try:
            await page.goto(raw_url, wait_until=wait_until, timeout=timeout_ms)

            # Best-effort: dismiss popups/overlays and scroll to trigger lazy load & scroll animations.
            if dismiss_popups:
                try:
                    await self._dismiss_overlays(page)
                except Exception:
                    pass
            if auto_scroll:
                try:
                    await self._auto_scroll(page, step_px=auto_scroll_step_px, pause_ms=auto_scroll_pause_ms)
                except Exception:
                    pass

            # Capture CSS after cleanup/scroll so we include late-inserted styles.
            css_text = await self._collect_page_css(page)
            title = None
            try:
                title = await page.title()
            except Exception:
                title = None

            html = await page.content()

            # Ensure a <base href="..."> exists in the returned HTML so iframe srcDoc previews
            # can resolve relative assets (fonts, images, scripts, etc.).
            try:
                html = self._inline_base_href_into_html(html, page.url)
            except Exception:
                pass

            # Inline captured CSS to ensure iframe srcDoc previews render correctly.
            if css_text:
                html = self._inline_css_into_html(html, css_text)

            # Always strip base64 inline assets.
            html = _strip_base64_data_from_html(html)
            if strip_media:
                html = _strip_media_from_html(html)

            # Keep a sanitized copy of CSS for downstream (optional).
            css_text = self._sanitize_css(css_text or "", strip_media=strip_media) if css_text else None
            screenshot_png: Optional[bytes] = None
            if take_screenshot:
                try:
                    screenshot_png = await page.screenshot(full_page=True, type="png")
                except Exception as e:
                    logger.warning("Screenshot failed for %s: %s", url, e)
                    screenshot_png = None

            return ScrapeResult(url=raw_url, title=title, html=html, screenshot_png=screenshot_png, css_text=css_text)

        except PlaywrightTimeoutError as e:
            raise RuntimeError(f"Timeout fetching {raw_url}: {e}")
        except PlaywrightError as e:
            raise RuntimeError(f"Playwright error fetching {raw_url}: {e}")
        finally:
            try:
                await page.close()
            except Exception:
                pass

    async def _collect_page_css(self, page) -> str:
        """Collect CSS from <style> tags + external stylesheets.

        For srcDoc previews, external <link rel=stylesheet> often fails to apply due to
        CSP/CORS/blocked subresources. Inlining gives much higher fidelity.
        """
        if not self._context:
            return ""

        inline_styles = []
        sheet_rules = []
        hrefs = []

        try:
            inline_styles = await page.evaluate(
                """() => Array.from(document.querySelectorAll('style')).map(s => s.textContent || '')"""
            )
        except Exception:
            inline_styles = []

        try:
            # Include hrefs resolved by the browser (absolute URLs).
            hrefs = await page.evaluate(
                """() => Array.from(document.querySelectorAll('link[rel="stylesheet"][href]')).map(l => l.href)"""
            )
        except Exception:
            hrefs = []

        try:
            # Try to read cssRules (works for same-origin / accessible sheets).
            sheet_rules = await page.evaluate(
                """() => {
  const out = [];
  for (const ss of Array.from(document.styleSheets || [])) {
    try {
      const rules = ss.cssRules;
      if (!rules) continue;
      let text = '';
      for (const r of Array.from(rules)) {
        if (r && r.cssText) text += r.cssText + '\n';
      }
      if (text.trim()) out.push(text);
    } catch (e) {
      // Ignore SecurityError/CORS stylesheets.
    }
  }
  return out;
}"""
            )
        except Exception:
            sheet_rules = []

        chunks: list[str] = []
        for x in (inline_styles or []):
            if isinstance(x, str) and x.strip():
                chunks.append(x)
        for x in (sheet_rules or []):
            if isinstance(x, str) and x.strip():
                chunks.append(x)

        # Fetch linked stylesheets via Playwright request (bypasses browser CORS restrictions).
        for href in (hrefs or []):
            if not isinstance(href, str) or not href.strip():
                continue
            css_url = href.strip()
            try:
                text = await self._fetch_css_with_imports(css_url, max_depth=3)
                if text and text.strip():
                    # Rewrite relative asset URLs using the stylesheet URL as base.
                    chunks.append(self._rewrite_css_urls(text, base_url=css_url))
            except Exception:
                continue

        # Rewrite URLs for inline/styleSheet-derived CSS using page URL as base.
        page_base = getattr(page, "url", None) or ""
        if page_base:
            rewritten: list[str] = []
            for c in chunks:
                if not isinstance(c, str) or not c.strip():
                    continue
                rewritten.append(self._rewrite_css_urls(c, base_url=page_base))
            chunks = rewritten

        # De-dupe while preserving order.
        seen: set[str] = set()
        deduped: list[str] = []
        for c in chunks:
            key = c.strip()
            if not key or key in seen:
                continue
            seen.add(key)
            deduped.append(c)

        css = "\n\n".join(deduped).strip()
        # Safety cap: avoid multi-megabyte payloads.
        if len(css) > 5_000_000:
            css = css[:5_000_000]
        return css

    async def _dismiss_overlays(self, page) -> None:
        """Best-effort close for common modals, cookie banners, notifications."""

        # ESC often closes dialogs.
        try:
            await page.keyboard.press("Escape")
        except Exception:
            pass

        # Click common close buttons.
        close_selectors = [
            "button[aria-label*='close' i]",
            "button[title*='close' i]",
            "[role='dialog'] button[aria-label*='close' i]",
            "[data-testid*='close' i]",
            "[data-test*='close' i]",
            ".close",
            ".modal-close",
            "button:has-text('Close')",
            "button:has-text('No thanks')",
            "button:has-text('No Thanks')",
            "button:has-text('Dismiss')",
            "button:has-text('×')",
        ]
        for sel in close_selectors:
            try:
                loc = page.locator(sel)
                if await loc.count():
                    await loc.first.click(timeout=1000)
            except Exception:
                continue

        # Cookie banners: prefer reject/decline/close over accept.
        cookie_selectors = [
            "button:has-text('Reject')",
            "button:has-text('Decline')",
            "button:has-text('Deny')",
            "button:has-text('Manage')",
            "button:has-text('Preferences')",
            "button:has-text('Got it')",
        ]
        for sel in cookie_selectors:
            try:
                loc = page.locator(sel)
                if await loc.count():
                    await loc.first.click(timeout=1000)
            except Exception:
                continue

        # As a last resort, hide big fixed overlays.
        try:
            await page.evaluate(
                """() => {
  const vw = Math.max(document.documentElement.clientWidth || 0, window.innerWidth || 0);
  const vh = Math.max(document.documentElement.clientHeight || 0, window.innerHeight || 0);
  const candidates = Array.from(document.querySelectorAll('*'));
  for (const el of candidates) {
    try {
      const style = window.getComputedStyle(el);
      if (!style) continue;
      if (style.position !== 'fixed' && style.position !== 'sticky') continue;
      const z = parseInt(style.zIndex || '0', 10);
      if (!Number.isFinite(z) || z < 50) continue;
      const r = el.getBoundingClientRect();
      const area = Math.max(0, r.width) * Math.max(0, r.height);
      const screen = vw * vh;
      if (screen > 0 && area / screen >= 0.25) {
        el.style.setProperty('display', 'none', 'important');
        el.style.setProperty('visibility', 'hidden', 'important');
        el.style.setProperty('pointer-events', 'none', 'important');
      }
    } catch (e) {}
  }
}"""
            )
        except Exception:
            pass

    async def _auto_scroll(self, page, *, step_px: int, pause_ms: int) -> None:
        """Scroll down to trigger lazy-load/scroll animations, then return to top."""
        step_px = max(200, int(step_px))
        pause_ms = max(50, int(pause_ms))

        try:
            await page.evaluate(
                """async ({ stepPx, pauseMs }) => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const maxSteps = 200;
  let lastY = -1;
  for (let i = 0; i < maxSteps; i++) {
    const y = window.scrollY || document.documentElement.scrollTop || 0;
    const h = document.documentElement.scrollHeight || 0;
    const vh = window.innerHeight || document.documentElement.clientHeight || 0;
    if (y === lastY) break;
    lastY = y;
    if (y + vh >= h - 4) break;
    window.scrollBy(0, stepPx);
    await sleep(pauseMs);
  }
  await sleep(pauseMs);
  window.scrollTo(0, 0);
  await sleep(pauseMs);
}""",
                {"stepPx": step_px, "pauseMs": pause_ms},
            )
        except Exception:
            return

    async def _fetch_css_with_imports(self, css_url: str, *, max_depth: int = 2) -> str:
        """Fetch a CSS file and recursively inline @import dependencies."""
        if not self._context:
            return ""

        visited: set[str] = set()

        async def fetch_one(url: str, depth: int) -> str:
            if not url or url in visited:
                return ""
            visited.add(url)
            resp = await self._context.request.get(url, timeout=15_000)
            if not resp.ok:
                return ""
            css = (await resp.text()) or ""
            if not css:
                return ""

            # Resolve and inline @import statements.
            if depth <= 0:
                return css

            def replace_import(m: re.Match) -> str:
                imported = (m.group("u") or "").strip()
                if not imported:
                    return ""
                abs_url = urljoin(url, imported)
                # Placeholder marker; actual content fetched async below.
                return f"/*__LUA_IMPORT__:{abs_url}__*/"

            css_with_markers = _CSS_IMPORT_RE.sub(replace_import, css)
            imports = re.findall(r"/\*__LUA_IMPORT__:(.+?)__\*/", css_with_markers)

            if not imports:
                return css_with_markers

            fetched: dict[str, str] = {}
            for imp in imports:
                try:
                    fetched[imp] = await fetch_one(imp, depth - 1)
                except Exception:
                    fetched[imp] = ""

            out = css_with_markers
            for imp, body in fetched.items():
                out = out.replace(f"/*__LUA_IMPORT__:{imp}__*/", body or "")
            return out

        return (await fetch_one(css_url, max_depth)).strip()

    def _rewrite_css_urls(self, css_text: str, *, base_url: str) -> str:
        """Rewrite relative url(...) references to absolute URLs."""

        def repl(m: re.Match) -> str:
            raw = (m.group("u") or "").strip()
            q = m.group("q") or ""

            if not raw:
                return m.group(0)
            lower = raw.lower()
            # Leave absolute and special schemes untouched.
            if lower.startswith(("http://", "https://", "data:", "blob:", "about:")):
                return m.group(0)
            if lower.startswith("//"):
                return m.group(0)
            if lower.startswith("#"):
                return m.group(0)

            abs_url = urljoin(base_url, raw)
            return f"url({q}{abs_url}{q})"

        return _CSS_URL_RE.sub(repl, css_text or "")

    def _sanitize_css(self, css_text: str, *, strip_media: bool) -> str:
        css = css_text or ""
        if not css:
            return ""
        # Strip base64 data URLs (preserves URL-encoded SVGs).
        css = _DATA_URL_IN_CSS_RE.sub('url("")', css)
        
        # Strip large SVG data URLs
        def _strip_large_svg(match: re.Match) -> str:
            url_content = match.group(0)
            if len(url_content) <= _MAX_SVG_PATTERN_SIZE:
                return url_content
            return 'url("")'
        
        css = re.sub(
            r"url\(\s*(['\"]?)data:image/svg\+xml[^)]+\1\s*\)",
            _strip_large_svg,
            css,
            flags=re.IGNORECASE,
        )
        
        if strip_media:
            css = _MEDIA_URL_IN_CSS_RE.sub('url("")', css)
            
            # Strip external URLs and large SVGs in background-image.
            # Only preserve small decorative SVG patterns.
            def _replace_bg_image(match: re.Match) -> str:
                full_match = match.group(0)
                value = match.group(1) if match.lastindex else ""
                
                # Only preserve small SVG patterns
                if _is_small_svg_pattern(value):
                    return full_match
                    
                # Strip everything else
                return "background-image: none;"
            
            css = re.sub(
                r"background-image\s*:\s*([^;]+);?",
                _replace_bg_image,
                css,
                flags=re.IGNORECASE,
            )
        # Prevent accidental HTML breaking.
        css = css.replace("</style", "<\\/style")
        return css

    def _inline_css_into_html(self, html: str, css_text: str) -> str:
        if not html:
            return html
        css = self._sanitize_css(css_text, strip_media=False)
        if not css:
            return html

        style_tag = f"<style id=\"__lua_scraped_css__\">\n{css}\n</style>\n"

        # Insert before </head> if present; otherwise prepend.
        m = re.search(r"</head\s*>", html, flags=re.IGNORECASE)
        if m:
            idx = m.start()
            return html[:idx] + style_tag + html[idx:]
        return style_tag + html

    def _inline_base_href_into_html(self, html: str, base_href: str) -> str:
        if not html or not base_href:
            return html

        # If a base tag already exists, replace its href.
        if re.search(r"<base\b", html, flags=re.IGNORECASE):
            return re.sub(
                r"<base\b[^>]*>",
                f"<base href=\"{base_href}\">",
                html,
                count=1,
                flags=re.IGNORECASE,
            )

        base_tag = f"<base href=\"{base_href}\">\n"
        m = re.search(r"<head\b[^>]*>", html, flags=re.IGNORECASE)
        if m:
            idx = m.end()
            return html[:idx] + "\n" + base_tag + html[idx:]

        # Fallback: insert before </head> if present.
        m2 = re.search(r"</head\s*>", html, flags=re.IGNORECASE)
        if m2:
            idx = m2.start()
            return html[:idx] + base_tag + html[idx:]

        return base_tag + html
