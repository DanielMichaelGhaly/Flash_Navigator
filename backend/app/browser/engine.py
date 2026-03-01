"""
Flash Navigator — Playwright Browser Engine
=============================================
Manages the async Playwright browser lifecycle.  A SINGLE browser instance
is shared across all sessions; each session gets its own BrowserContext
(isolated cookies, storage, viewport) for multi-session concurrency.

On Cloud Run this runs headless Chromium with sandbox flags appropriate
for a containerized environment.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)

from app.utils.config import Settings, get_settings

logger = logging.getLogger("flash_navigator.browser.engine")


class BrowserEngine:
    """Singleton-ish manager for the shared Playwright browser.

    Usage:
        engine = BrowserEngine(settings)
        await engine.start()

        # Per-session:
        ctx, page = await engine.new_session()
        screenshot = await engine.screenshot(page)
        ...
        await engine.close_session(ctx)

        # On shutdown:
        await engine.stop()
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._playwright: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._lock = asyncio.Lock()  # guards start/stop

    # ── Lifecycle ────────────────────────────────────────────────────────

    async def start(self) -> None:
        """Launch the shared Chromium browser instance."""
        async with self._lock:
            if self._browser and self._browser.is_connected():
                return  # already running

            logger.info("Starting Playwright Chromium (headless=%s)…", self._settings.browser_headless)
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self._settings.browser_headless,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",  # Cloud Run /dev/shm is small
                    "--disable-gpu",
                    "--disable-extensions",
                    "--disable-background-timer-throttling",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-renderer-backgrounding",
                ],
            )
            logger.info("Chromium launched — PID=%s", self._browser.contexts)

    async def stop(self) -> None:
        """Shut down the browser and Playwright."""
        async with self._lock:
            if self._browser:
                await self._browser.close()
                self._browser = None
            if self._playwright:
                await self._playwright.stop()
                self._playwright = None
            logger.info("Playwright stopped.")

    @property
    def is_running(self) -> bool:
        return self._browser is not None and self._browser.is_connected()

    # ── Session Management ───────────────────────────────────────────────

    async def new_session(self) -> tuple[BrowserContext, Page]:
        """Create an isolated browser context + page for a new user session.

        Returns:
            (context, page) tuple — caller must close the context when done.
        """
        if not self.is_running:
            await self.start()

        context = await self._browser.new_context(  # type: ignore[union-attr]
            viewport={
                "width": self._settings.browser_viewport_width,
                "height": self._settings.browser_viewport_height,
            },
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            java_script_enabled=True,
            ignore_https_errors=True,
        )

        page = await context.new_page()

        # Navigate to a blank start page
        await page.goto("about:blank")

        logger.info("New browser session created (contexts=%d)", len(self._browser.contexts))  # type: ignore[union-attr]
        return context, page

    async def close_session(self, context: BrowserContext) -> None:
        """Close a specific session's browser context and all its pages."""
        try:
            await context.close()
            logger.info(
                "Browser session closed (remaining=%d)",
                len(self._browser.contexts) if self._browser else 0,
            )
        except Exception as e:
            logger.warning("Error closing browser context: %s", e)

    # ── Page Interaction Helpers ─────────────────────────────────────────

    async def screenshot(self, page: Page, quality: int = 60) -> bytes:
        """Capture a JPEG screenshot of the current page viewport.

        Args:
            page: The Playwright Page to screenshot.
            quality: JPEG quality (0–100). Default 60 balances size/clarity.

        Returns:
            JPEG image bytes.
        """
        return await page.screenshot(
            type="jpeg",
            quality=quality,
            full_page=False,  # viewport only — matches what the user sees
        )

    async def accessibility_snapshot(self, page: Page) -> dict | None:
        """Get the accessibility tree of the current page.

        Returns:
            The raw accessibility snapshot dict, or None on error.
        """
        try:
            snapshot = await page.accessibility.snapshot()  # type: ignore[union-attr]
            return snapshot
        except Exception as e:
            logger.warning("Failed to get accessibility snapshot: %s", e)
            return None
