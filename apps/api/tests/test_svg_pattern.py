"""Unit tests for preserving small SVG patterns while stripping large/base64 media.

Runs with built-in unittest:
    python3 -m unittest tests.test_svg_pattern
"""

import unittest

from src.services.website_template_scraper import (
        ScrapeSession,
        _MAX_SVG_PATTERN_SIZE,
        _is_small_svg_pattern,
        _strip_base64_data_from_html,
        _strip_media_from_html,
)


SVG_SMALL_URL = (
    'url("data:image/svg+xml,%3Csvg%20xmlns%3D\'http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg\'%20'
    "width%3D'6'%20height%3D'6'%20viewBox%3D'0%200%206%206'%3E%3Cg%20fill-rule%3D'evenodd'%3E"
    "%3Cpath%20d%3D'M5%200h1L0%206V5zM6%205v1H5z'%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E\")"
)


def _make_large_svg_url() -> str:
    # Inject a large payload *inside* the url(...) so the sanitizer sees it.
    injected = "X" * (_MAX_SVG_PATTERN_SIZE + 50)
    assert SVG_SMALL_URL.endswith('")')
    return SVG_SMALL_URL[:-2] + injected + '")'


SVG_LARGE_URL = _make_large_svg_url()

BASE64_PNG = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


class TestSvgPatternPreservation(unittest.TestCase):
    def test_is_small_svg_pattern_respects_size_limit(self) -> None:
        self.assertLessEqual(len(SVG_SMALL_URL), _MAX_SVG_PATTERN_SIZE)
        self.assertGreater(len(SVG_LARGE_URL), _MAX_SVG_PATTERN_SIZE)
        self.assertTrue(_is_small_svg_pattern(SVG_SMALL_URL))
        self.assertFalse(_is_small_svg_pattern(SVG_LARGE_URL))

    def test_strip_media_from_html_preserves_small_svg_background_image(self) -> None:
        html = f'<div style="background-image: {SVG_SMALL_URL};">x</div>'
        out = _strip_media_from_html(html)
        self.assertIn(SVG_SMALL_URL, out)

    def test_strip_media_from_html_strips_large_svg_background_image(self) -> None:
        html = f'<div style="background-image: {SVG_LARGE_URL};">x</div>'
        out = _strip_media_from_html(html)
        self.assertIn("background-image: none;", out)
        self.assertNotIn("data:image/svg+xml", out.lower())

    def test_strip_base64_data_from_html_removes_base64_assets(self) -> None:
        html = f'<div style="background-image: url(\"{BASE64_PNG}\");">x</div>'
        out = _strip_base64_data_from_html(html)
        self.assertNotIn("base64,", out.lower())
        self.assertNotIn("data:image/png", out.lower())

    def test_sanitize_css_preserves_small_svg_and_strips_large_svg(self) -> None:
        session = ScrapeSession(headless=True)

        css_small = f".x{{background-image: {SVG_SMALL_URL};}}"
        out_small = session._sanitize_css(css_small, strip_media=True)
        self.assertIn(SVG_SMALL_URL, out_small)

        css_large = f".x{{background-image: {SVG_LARGE_URL};}}"
        out_large = session._sanitize_css(css_large, strip_media=True)
        self.assertIn("background-image: none;", out_large)
        self.assertNotIn("data:image/svg+xml", out_large.lower())

        css_base64 = f".x{{background-image: url(\"{BASE64_PNG}\");}}"
        out_base64 = session._sanitize_css(css_base64, strip_media=True)
        self.assertNotIn("base64,", out_base64.lower())


if __name__ == "__main__":
    unittest.main()
