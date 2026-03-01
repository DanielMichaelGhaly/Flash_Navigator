"""
Flash Navigator — Action Schema
================================
Pydantic models representing every grounded action the Gemini agent can emit.
These map 1:1 to the function declarations sent to the model, ensuring
type-safe parsing and validation of the agent's tool-call responses.

The agent references DOM elements by accessibility *role* + *name* — never
raw XY coordinates — ensuring every action is verifiable and debuggable.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal, Optional, Union

from pydantic import BaseModel, Field


# ── Action Type Enum ─────────────────────────────────────────────────────

class ActionType(str, Enum):
    """All possible action types the agent can emit."""
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    NAVIGATE = "navigate"
    WAIT = "wait"
    DONE = "done"
    GO_BACK = "go_back"
    SELECT_OPTION = "select_option"


# ── Individual Action Models ─────────────────────────────────────────────

class ClickAction(BaseModel):
    """Click an interactive element identified by its accessibility role/name."""
    action: Literal["click"] = "click"
    role: str = Field(..., description="ARIA role of the target element (e.g. 'button', 'link', 'textbox').")
    name: str = Field(..., description="Accessible name of the target element (visible label or aria-label).")
    description: str = Field("", description="Brief explanation of why this click is performed.")


class TypeAction(BaseModel):
    """Type text into an input element identified by its accessibility role/name."""
    action: Literal["type"] = "type"
    role: str = Field(..., description="ARIA role of the target input (e.g. 'textbox', 'combobox', 'searchbox').")
    name: str = Field(..., description="Accessible name of the target input.")
    text: str = Field(..., description="The text to type into the input.")
    clear_first: bool = Field(True, description="Whether to clear existing text before typing.")
    press_enter: bool = Field(False, description="Whether to press Enter after typing.")
    description: str = Field("", description="Brief explanation of this typing action.")


class ScrollAction(BaseModel):
    """Scroll the page in a given direction."""
    action: Literal["scroll"] = "scroll"
    direction: Literal["up", "down", "left", "right"] = Field(
        ..., description="Direction to scroll."
    )
    amount: int = Field(3, description="Number of scroll increments (1 = small, 5 = large).")
    description: str = Field("", description="Brief explanation of why scrolling is needed.")


class NavigateAction(BaseModel):
    """Navigate the browser to a specific URL."""
    action: Literal["navigate"] = "navigate"
    url: str = Field(..., description="The full URL to navigate to (must include https://).")
    description: str = Field("", description="Brief explanation of this navigation.")


class WaitAction(BaseModel):
    """Wait for a specified duration (e.g. for page load or animation)."""
    action: Literal["wait"] = "wait"
    seconds: float = Field(2.0, description="Number of seconds to wait.", ge=0.5, le=10.0)
    reason: str = Field("", description="Why the wait is necessary.")


class DoneAction(BaseModel):
    """Signal that the user's request has been fully completed."""
    action: Literal["done"] = "done"
    summary: str = Field(..., description="A concise summary of what was accomplished for TTS narration.")
    success: bool = Field(True, description="Whether the task was completed successfully.")


class GoBackAction(BaseModel):
    """Navigate the browser back to the previous page."""
    action: Literal["go_back"] = "go_back"
    description: str = Field("", description="Brief explanation of why going back.")


class SelectOptionAction(BaseModel):
    """Select an option from a dropdown/select element."""
    action: Literal["select_option"] = "select_option"
    role: str = Field("combobox", description="ARIA role of the select element.")
    name: str = Field(..., description="Accessible name of the select element.")
    option: str = Field(..., description="The visible text of the option to select.")
    description: str = Field("", description="Brief explanation of this selection.")


# ── Union Type (the agent can return any one of these) ───────────────────

ActionSchema = Union[
    ClickAction,
    TypeAction,
    ScrollAction,
    NavigateAction,
    WaitAction,
    DoneAction,
    GoBackAction,
    SelectOptionAction,
]

# ── Helper: parse a raw dict (from Gemini function call) into ActionSchema ─

def parse_action(action_name: str, args: dict) -> ActionSchema:
    """Parse a Gemini function-call response into a typed ActionSchema.

    Args:
        action_name: The function name returned by the model (e.g. 'click_element').
        args: The argument dict returned by the model.

    Returns:
        A validated ActionSchema instance.

    Raises:
        ValueError: If the action_name is not recognized.
    """
    _PARSERS = {
        "click_element": ClickAction,
        "type_text": TypeAction,
        "scroll_page": ScrollAction,
        "navigate_to_url": NavigateAction,
        "wait": WaitAction,
        "mark_done": DoneAction,
        "go_back": GoBackAction,
        "select_option": SelectOptionAction,
    }
    parser = _PARSERS.get(action_name)
    if parser is None:
        raise ValueError(
            f"Unknown action '{action_name}'. "
            f"Expected one of: {list(_PARSERS.keys())}"
        )
    return parser(**args)
