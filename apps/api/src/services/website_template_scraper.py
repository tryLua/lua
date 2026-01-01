import logging
from dataclasses import dataclass
from typing import Optional

from playwright.async_api import Browser
from playwright.async_api import BrowserContext
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)


@dataclass
class ScrapeResult:
    url: str
    title: Optional[str]
    html: str
    screenshot_png: Optional[bytes]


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
    ) -> ScrapeResult:
        if not self._context:
            raise RuntimeError("ScrapeSession not initialized")

        page = await self._context.new_page()
        try:
            await page.goto(url, wait_until=wait_until, timeout=timeout_ms)
            title = None
            try:
                title = await page.title()
            except Exception:
                title = None

            html = await page.content()
            screenshot_png: Optional[bytes] = None
            if take_screenshot:
                try:
                    screenshot_png = await page.screenshot(full_page=True, type="png")
                except Exception as e:
                    logger.warning("Screenshot failed for %s: %s", url, e)
                    screenshot_png = None

            return ScrapeResult(url=url, title=title, html=html, screenshot_png=screenshot_png)

        except PlaywrightTimeoutError as e:
            raise RuntimeError(f"Timeout fetching {url}: {e}")
        except PlaywrightError as e:
            raise RuntimeError(f"Playwright error fetching {url}: {e}")
        finally:
            try:
                await page.close()
            except Exception:
                pass
