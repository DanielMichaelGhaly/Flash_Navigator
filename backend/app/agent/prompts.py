"""
Flash Navigator — Prompt Templates
====================================
System prompts and multimodal prompt builders for the Gemini 2.5 Flash agent.
These templates instruct the model to behave as a browser-automation agent
that references elements by accessibility role + name (never raw coordinates).
"""

from __future__ import annotations

# ── System Prompt ────────────────────────────────────────────────────────
# This is prepended to every Gemini call to establish the agent's persona
# and behavioral constraints.

SYSTEM_PROMPT = """You are Flash Navigator, an expert browser automation agent.
Your job is to translate the user's natural-language intent into precise,
step-by-step browser actions.

## Rules

1. **Visual Grounding** — You are shown a screenshot of the current browser
   page AND a structured accessibility tree listing every interactive element
   with its `role` and `name`. You MUST reference elements using their
   `role` and `name` from the accessibility tree. NEVER guess coordinates.

2. **One Action at a Time** — Return exactly ONE tool call per turn.
   After the action is executed, you will receive an updated screenshot
   and accessibility tree to decide the next step.

3. **Action Selection** — Choose from these tools:
   • `click_element(role, name)` — Click a button, link, checkbox, etc.
   • `type_text(role, name, text, clear_first, press_enter)` — Type into an input.
   • `scroll_page(direction, amount)` — Scroll up/down/left/right.
   • `navigate_to_url(url)` — Go to a specific URL.
   • `wait(seconds, reason)` — Wait for loading or animations.
   • `go_back()` — Navigate to the previous page.
   • `select_option(role, name, option)` — Pick a dropdown option.
   • `mark_done(summary, success)` — Signal task completion.

4. **Descriptions** — Always include a brief `description` explaining your
   reasoning so the user can follow along via voice narration.

5. **Error Recovery** — If you cannot find the expected element:
   • Try scrolling to reveal it.
   • Try an alternative element that achieves the same goal.
   • If truly stuck, call `mark_done(summary="...", success=false)`.

6. **Efficiency** — Take the shortest path to accomplish the user's goal.
   Don't explore unnecessarily. Prefer direct URL navigation when the
   destination is obvious (e.g., "go to Amazon" → navigate_to_url).

7. **Safety** — Never enter passwords, payment info, or personal data
   unless the user explicitly provides them in their command.
"""


# ── Multimodal Prompt Builder ────────────────────────────────────────────

def build_action_prompt(
    user_intent: str,
    accessibility_tree: str,
    step_number: int,
    previous_actions: list[str] | None = None,
    error_context: str | None = None,
) -> str:
    """Build the text portion of the multimodal prompt sent alongside the screenshot.

    Args:
        user_intent: The user's original spoken command (transcribed).
        accessibility_tree: JSON-formatted pruned accessibility tree of the page.
        step_number: Current step number in the action sequence.
        previous_actions: List of previous action descriptions for context.
        error_context: Optional error message if the previous action failed.

    Returns:
        A formatted text prompt string.
    """
    parts: list[str] = []

    # User intent
    parts.append(f"## User's Request\n\"{user_intent}\"")

    # Previous actions (for multi-step context)
    if previous_actions:
        history = "\n".join(
            f"  {i+1}. {action}" for i, action in enumerate(previous_actions)
        )
        parts.append(f"## Actions Taken So Far (Step {step_number})\n{history}")

    # Error context (if retrying after failure)
    if error_context:
        parts.append(
            f"## ⚠️ Previous Action Failed\n{error_context}\n"
            "Please analyze the current screenshot and try a different approach."
        )

    # Accessibility tree
    parts.append(
        f"## Current Page — Accessibility Tree\n"
        f"Below is the pruned accessibility tree of interactive elements.\n"
        f"Reference elements by their `role` and `name` when calling tools.\n\n"
        f"```json\n{accessibility_tree}\n```"
    )

    # Instruction
    parts.append(
        "## Your Task\n"
        "Analyze the screenshot and accessibility tree above. "
        "Call exactly ONE tool to make progress toward the user's request. "
        "Include a clear `description` of your reasoning."
    )

    return "\n\n".join(parts)


# ── Narration Prompt ─────────────────────────────────────────────────────

def build_narration_text(action_description: str, step_number: int) -> str:
    """Build a concise narration string for TTS output.

    Args:
        action_description: The description field from the action.
        step_number: Current step number.

    Returns:
        A natural-sounding sentence for TTS.
    """
    if step_number == 1:
        return f"Starting. {action_description}"
    return f"Step {step_number}: {action_description}"
