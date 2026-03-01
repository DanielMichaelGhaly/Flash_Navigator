"""
Flash Navigator — Action Executor
===================================
Translates validated ActionSchema instances into concrete Playwright calls.
Implements a fallback locator chain (a11y role → text → CSS) and an
element-not-found recovery loop that re-prompts the Gemini agent.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

from app.agent.action_schema import (
    ActionSchema,
    ClickAction,
    TypeAction,
    ScrollAction,
    NavigateAction,
    WaitAction,
    DoneAction,
    GoBackAction,
    SelectOptionAction,
)

logger = logging.getLogger("flash_navigator.browser.executor")

# Default Playwright action timeout (ms) — how long to wait for an element
ELEMENT_TIMEOUT_MS = 5_000  # 5 seconds


class ActionExecutor:
    """Executes ActionSchema actions on a Playwright Page.

    Implements a multi-strategy locator fallback for resilience:
      1. page.get_by_role(role, name=name)   — best: matches a11y tree exactly
      2. page.get_by_text(name)               — fallback: visible text match
      3. page.locator([aria-label="name"])     — fallback: aria-label CSS
    """

    def __init__(self, page: Page) -> None:
        self._page = page

    async def execute(self, action: ActionSchema) -> ExecutionResult:
        """Execute a single action on the page.

        Args:
            action: A validated ActionSchema instance.

        Returns:
            An ExecutionResult with success/failure info.
        """
        try:
            if isinstance(action, ClickAction):
                return await self._click(action)
            elif isinstance(action, TypeAction):
                return await self._type(action)
            elif isinstance(action, ScrollAction):
                return await self._scroll(action)
            elif isinstance(action, NavigateAction):
                return await self._navigate(action)
            elif isinstance(action, WaitAction):
                return await self._wait(action)
            elif isinstance(action, GoBackAction):
                return await self._go_back(action)
            elif isinstance(action, SelectOptionAction):
                return await self._select_option(action)
            elif isinstance(action, DoneAction):
                return ExecutionResult(
                    success=action.success,
                    description=action.summary,
                    is_done=True,
                )
            else:
                return ExecutionResult(
                    success=False,
                    description=f"Unknown action type: {type(action).__name__}",
                )
        except PlaywrightTimeout as e:
            logger.warning("Element timeout: %s", e)
            return ExecutionResult(
                success=False,
                description=f"Timeout: element not found — {e}",
                error=str(e),
            )
        except Exception as e:
            logger.error("Action execution error: %s", e, exc_info=True)
            return ExecutionResult(
                success=False,
                description=f"Error: {e}",
                error=str(e),
            )

    # ── Private Action Handlers ──────────────────────────────────────────

    async def _click(self, action: ClickAction) -> ExecutionResult:
        """Click an element using the fallback locator chain."""
        locator = await self._find_element(action.role, action.name)
        await locator.click(timeout=ELEMENT_TIMEOUT_MS)
        # Wait for potential navigation/loading
        await self._wait_for_stable()
        desc = action.description or f"Clicked {action.role} '{action.name}'"
        logger.info("✓ Click: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _type(self, action: TypeAction) -> ExecutionResult:
        """Type text into an input element."""
        locator = await self._find_element(action.role, action.name)
        if action.clear_first:
            await locator.clear(timeout=ELEMENT_TIMEOUT_MS)
        await locator.fill(action.text, timeout=ELEMENT_TIMEOUT_MS)
        if action.press_enter:
            await locator.press("Enter")
            await self._wait_for_stable()
        desc = action.description or f"Typed '{action.text}' into {action.role} '{action.name}'"
        logger.info("✓ Type: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _scroll(self, action: ScrollAction) -> ExecutionResult:
        """Scroll the page."""
        pixels = action.amount * 300  # 300px per increment
        if action.direction == "down":
            await self._page.mouse.wheel(0, pixels)
        elif action.direction == "up":
            await self._page.mouse.wheel(0, -pixels)
        elif action.direction == "right":
            await self._page.mouse.wheel(pixels, 0)
        elif action.direction == "left":
            await self._page.mouse.wheel(-pixels, 0)
        await asyncio.sleep(0.5)  # let content settle
        desc = action.description or f"Scrolled {action.direction} by {action.amount}"
        logger.info("✓ Scroll: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _navigate(self, action: NavigateAction) -> ExecutionResult:
        """Navigate to a URL."""
        await self._page.goto(action.url, wait_until="domcontentloaded", timeout=15_000)
        await self._wait_for_stable()
        desc = action.description or f"Navigated to {action.url}"
        logger.info("✓ Navigate: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _wait(self, action: WaitAction) -> ExecutionResult:
        """Wait for a specified duration."""
        await asyncio.sleep(action.seconds)
        desc = action.reason or f"Waited {action.seconds}s"
        logger.info("✓ Wait: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _go_back(self, action: GoBackAction) -> ExecutionResult:
        """Navigate back."""
        await self._page.go_back(wait_until="domcontentloaded", timeout=10_000)
        await self._wait_for_stable()
        desc = action.description or "Navigated back to previous page"
        logger.info("✓ GoBack: %s", desc)
        return ExecutionResult(success=True, description=desc)

    async def _select_option(self, action: SelectOptionAction) -> ExecutionResult:
        """Select a dropdown option."""
        locator = await self._find_element(action.role, action.name)
        await locator.select_option(label=action.option, timeout=ELEMENT_TIMEOUT_MS)
        desc = action.description or f"Selected '{action.option}' from {action.name}"
        logger.info("✓ Select: %s", desc)
        return ExecutionResult(success=True, description=desc)

    # ── Element Locator Fallback Chain ───────────────────────────────────

    async def _find_element(self, role: str, name: str):
        """Find an element using a multi-strategy fallback chain.

        Strategy order:
          1. get_by_role(role, name=name, exact=False)  — accessibility match
          2. get_by_text(name, exact=False)              — visible text match
          3. locator([aria-label="name"])                — aria-label CSS
          4. locator matching role attribute              — raw role CSS

        Raises:
            PlaywrightTimeout: If no strategy finds the element.
        """
        page = self._page

        # Strategy 1: Accessibility role + name (preferred — matches a11y tree)
        try:
            locator = page.get_by_role(role, name=name, exact=False)
            count = await locator.count()
            if count > 0:
                logger.debug("Found via get_by_role(%s, name='%s') — %d matches", role, name, count)
                return locator.first
        except Exception:
            pass

        # Strategy 2: Visible text content
        try:
            locator = page.get_by_text(name, exact=False)
            count = await locator.count()
            if count > 0:
                logger.debug("Found via get_by_text('%s') — %d matches", name, count)
                return locator.first
        except Exception:
            pass

        # Strategy 3: aria-label CSS selector
        try:
            locator = page.locator(f'[aria-label="{name}" i]')
            count = await locator.count()
            if count > 0:
                logger.debug("Found via [aria-label='%s'] — %d matches", name, count)
                return locator.first
        except Exception:
            pass

        # Strategy 4: title attribute
        try:
            locator = page.locator(f'[title="{name}" i]')
            count = await locator.count()
            if count > 0:
                logger.debug("Found via [title='%s'] — %d matches", name, count)
                return locator.first
        except Exception:
            pass

        # Nothing found — raise so the retry loop can handle it
        raise PlaywrightTimeout(
            f"Element not found: role='{role}', name='{name}' "
            f"— tried get_by_role, get_by_text, aria-label, title selectors"
        )

    async def _wait_for_stable(self, timeout_ms: int = 3_000) -> None:
        """Wait for the page to reach a relatively stable state after an action.

        This handles post-click navigation, AJAX loads, and route changes.
        """
        try:
            await self._page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
        except PlaywrightTimeout:
            pass  # page might not navigate, that's fine

        # Brief pause for JS frameworks to settle (React, Vue, etc.)
        await asyncio.sleep(0.3)


class ExecutionResult:
    """Result of executing a single browser action."""

    def __init__(
        self,
        success: bool,
        description: str,
        is_done: bool = False,
        error: str | None = None,
    ) -> None:
        self.success = success
        self.description = description
        self.is_done = is_done
        self.error = error

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "description": self.description,
            "is_done": self.is_done,
            "error": self.error,
        }

    def __repr__(self) -> str:
        status = "✓" if self.success else "✗"
        return f"ExecutionResult({status} {self.description})"
