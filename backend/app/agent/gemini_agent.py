"""
Flash Navigator — Gemini 2.5 Flash Multimodal Agent
=====================================================
Core agent that takes a browser screenshot + pruned accessibility tree,
sends them to Gemini 2.5 Flash with function-calling enabled (mode=ANY),
and returns a validated, grounded ActionSchema.

This is the "Visual Precision" heart of the system — the model *sees*
the page and *reasons* about which element to interact with next.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from google import genai
from google.genai import types

from app.agent.action_schema import ActionSchema, parse_action
from app.agent.prompts import SYSTEM_PROMPT, build_action_prompt
from app.utils.config import Settings, get_settings
from app.utils.retry import with_retry

logger = logging.getLogger("flash_navigator.agent")


# ── Tool (Function) Declarations ─────────────────────────────────────────
# These are sent to Gemini so it knows what actions it can take.
# We use manual JSON schemas for maximum control over descriptions.

TOOL_DECLARATIONS = [
    {
        "name": "click_element",
        "description": (
            "Click an interactive element on the page. "
            "Identify the element by its accessibility role and name from the tree."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "ARIA role (e.g. 'button', 'link', 'textbox', 'menuitem').",
                },
                "name": {
                    "type": "string",
                    "description": "Accessible name (visible label or aria-label).",
                },
                "description": {
                    "type": "string",
                    "description": "Brief explanation of why this click is performed.",
                },
            },
            "required": ["role", "name"],
        },
    },
    {
        "name": "type_text",
        "description": (
            "Type text into an input field. "
            "Identify the input by its accessibility role and name."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "ARIA role (e.g. 'textbox', 'combobox', 'searchbox').",
                },
                "name": {
                    "type": "string",
                    "description": "Accessible name of the input field.",
                },
                "text": {
                    "type": "string",
                    "description": "The text to type.",
                },
                "clear_first": {
                    "type": "boolean",
                    "description": "Clear existing text before typing. Default true.",
                },
                "press_enter": {
                    "type": "boolean",
                    "description": "Press Enter after typing. Default false.",
                },
                "description": {
                    "type": "string",
                    "description": "Brief explanation of this action.",
                },
            },
            "required": ["role", "name", "text"],
        },
    },
    {
        "name": "scroll_page",
        "description": "Scroll the page in a given direction to reveal more content.",
        "parameters": {
            "type": "object",
            "properties": {
                "direction": {
                    "type": "string",
                    "enum": ["up", "down", "left", "right"],
                    "description": "Scroll direction.",
                },
                "amount": {
                    "type": "integer",
                    "description": "Scroll increments (1=small, 5=large). Default 3.",
                },
                "description": {
                    "type": "string",
                    "description": "Why scrolling is needed.",
                },
            },
            "required": ["direction"],
        },
    },
    {
        "name": "navigate_to_url",
        "description": (
            "Navigate the browser to a specific URL. "
            "Use this for direct navigation when the destination is obvious."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Full URL including https://.",
                },
                "description": {
                    "type": "string",
                    "description": "Brief explanation of this navigation.",
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "wait",
        "description": "Wait for a page to finish loading or for an animation to complete.",
        "parameters": {
            "type": "object",
            "properties": {
                "seconds": {
                    "type": "number",
                    "description": "Seconds to wait (0.5–10).",
                },
                "reason": {
                    "type": "string",
                    "description": "Why the wait is necessary.",
                },
            },
            "required": ["seconds"],
        },
    },
    {
        "name": "go_back",
        "description": "Navigate the browser back to the previous page.",
        "parameters": {
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": "Why going back.",
                },
            },
        },
    },
    {
        "name": "select_option",
        "description": "Select an option from a dropdown or select element.",
        "parameters": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "description": "ARIA role of the select element.",
                },
                "name": {
                    "type": "string",
                    "description": "Accessible name of the select element.",
                },
                "option": {
                    "type": "string",
                    "description": "Visible text of the option to select.",
                },
                "description": {
                    "type": "string",
                    "description": "Brief explanation.",
                },
            },
            "required": ["name", "option"],
        },
    },
    {
        "name": "mark_done",
        "description": (
            "Signal that the user's request is fully completed (or cannot be completed). "
            "Always provide a summary suitable for voice narration."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "string",
                    "description": "Concise summary of what was accomplished, for TTS.",
                },
                "success": {
                    "type": "boolean",
                    "description": "True if task completed successfully, false otherwise.",
                },
            },
            "required": ["summary"],
        },
    },
]


class GeminiAgent:
    """Multimodal agent that plans browser actions using Gemini 2.5 Flash.

    The agent receives a screenshot + accessibility tree, reasons about the
    current page state, and returns exactly one grounded ActionSchema per call.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client = genai.Client(api_key=self._settings.google_api_key)

        # Pre-build the tool config (reused across calls)
        self._tools = types.Tool(function_declarations=TOOL_DECLARATIONS)
        self._tool_config = types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="ANY",  # Force the model to always call a tool
            )
        )

        logger.info(
            "GeminiAgent initialized — model=%s, tools=%d",
            self._settings.gemini_model,
            len(TOOL_DECLARATIONS),
        )

    @with_retry(max_attempts=3, base_delay=1.0)
    async def plan_next_action(
        self,
        screenshot: bytes,
        accessibility_tree: dict | str,
        user_intent: str,
        step_number: int = 1,
        previous_actions: list[str] | None = None,
        error_context: str | None = None,
    ) -> ActionSchema:
        """Analyze the current page and decide the next browser action.

        This is the "Visual Precision" core — the model sees the screenshot,
        reads the accessibility tree, and returns a grounded action.

        Args:
            screenshot: JPEG bytes of the current browser viewport.
            accessibility_tree: Pruned a11y tree (dict or JSON string).
            user_intent: The user's original spoken command (transcribed).
            step_number: Current step number (1-based).
            previous_actions: Descriptions of actions already taken.
            error_context: Error message if the previous action failed.

        Returns:
            A validated ActionSchema instance.

        Raises:
            ValueError: If the model's response can't be parsed.
            google.api_core.exceptions.*: On transient API errors (retried).
        """
        # Serialize the accessibility tree if it's a dict
        if isinstance(accessibility_tree, dict):
            a11y_str = json.dumps(accessibility_tree, indent=2, ensure_ascii=False)
        else:
            a11y_str = accessibility_tree

        # Build the text prompt
        text_prompt = build_action_prompt(
            user_intent=user_intent,
            accessibility_tree=a11y_str,
            step_number=step_number,
            previous_actions=previous_actions,
            error_context=error_context,
        )

        # Build the multimodal contents: [system_instruction, screenshot, text]
        config = types.GenerateContentConfig(
            tools=[self._tools],
            tool_config=self._tool_config,
            system_instruction=SYSTEM_PROMPT,
            temperature=1.0,  # Gemini default — don't lower (causes looping)
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True  # We dispatch manually for control
            ),
        )

        contents = [
            # Screenshot as inline image
            types.Part.from_bytes(data=screenshot, mime_type="image/jpeg"),
            # Text prompt with a11y tree and user intent
            text_prompt,
        ]

        logger.debug(
            "Calling Gemini — step=%d, intent='%s', a11y_tree_len=%d",
            step_number, user_intent[:50], len(a11y_str),
        )

        # Call Gemini 2.5 Flash
        response = self._client.models.generate_content(
            model=self._settings.gemini_model,
            contents=contents,
            config=config,
        )

        # Parse the function call from the response
        if not response.function_calls:
            # Fallback: if the model returned text instead of a tool call,
            # treat it as a "done" action with the text as summary
            text = response.text or "I'm not sure what to do next."
            logger.warning("Gemini returned text instead of tool call: %s", text[:100])
            return parse_action("mark_done", {"summary": text, "success": False})

        # Take the first function call (we enforce one-at-a-time in the prompt)
        fc = response.function_calls[0]
        logger.info("Gemini action: %s(%s)", fc.name, json.dumps(fc.args)[:200])

        # Parse into a validated ActionSchema
        action = parse_action(fc.name, fc.args)
        return action
