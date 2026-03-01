"""
Flash Navigator — DOM / Accessibility Tree Parser
===================================================
Takes the raw Playwright accessibility snapshot and prunes it down to
only the interactive elements the Gemini agent needs to reason about.
This keeps the prompt within token limits (~4K tokens of JSON) while
preserving enough structure for grounded element identification.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("flash_navigator.browser.dom_parser")

# Roles we keep — these are the interactive/navigable elements
# that the agent can meaningfully act on.
INTERACTIVE_ROLES = frozenset({
    "button",
    "link",
    "textbox",
    "searchbox",
    "combobox",
    "checkbox",
    "radio",
    "menuitem",
    "menuitemcheckbox",
    "menuitemradio",
    "tab",
    "option",
    "switch",
    "slider",
    "spinbutton",
    "treeitem",
})

# Structural roles we keep to preserve hierarchy context
STRUCTURAL_ROLES = frozenset({
    "heading",
    "navigation",
    "main",
    "banner",
    "dialog",
    "alertdialog",
    "menu",
    "menubar",
    "tablist",
    "toolbar",
    "list",
    "listitem",
    "img",  # images may have alt text useful for context
})

# Maximum JSON character count before we start truncating
MAX_TREE_CHARS = 12_000  # ~3–4K tokens for Gemini


class DOMParser:
    """Prunes and serializes the Playwright accessibility tree for Gemini."""

    @staticmethod
    def prune(snapshot: dict | None) -> list[dict[str, Any]]:
        """Recursively walk the a11y tree and keep only relevant nodes.

        Args:
            snapshot: Raw output from page.accessibility.snapshot().

        Returns:
            A flat-ish list of pruned nodes with role, name, and children.
        """
        if not snapshot:
            return []

        results: list[dict[str, Any]] = []
        DOMParser._walk(snapshot, results, depth=0)
        return results

    @staticmethod
    def _walk(
        node: dict[str, Any],
        results: list[dict[str, Any]],
        depth: int,
    ) -> None:
        """Recursive tree walker that filters by role relevance."""
        role = node.get("role", "")
        name = node.get("name", "").strip()
        children = node.get("children", [])

        is_interactive = role in INTERACTIVE_ROLES
        is_structural = role in STRUCTURAL_ROLES
        has_name = bool(name)

        if is_interactive and has_name:
            # Always keep interactive elements with a name
            pruned: dict[str, Any] = {
                "role": role,
                "name": name,
            }
            # Add useful attributes if present
            if node.get("value"):
                pruned["value"] = node["value"]
            if node.get("checked") is not None:
                pruned["checked"] = node["checked"]
            if node.get("disabled"):
                pruned["disabled"] = True
            if node.get("expanded") is not None:
                pruned["expanded"] = node["expanded"]
            if node.get("level"):
                pruned["level"] = node["level"]

            # Include interactive children (e.g., options inside a combobox)
            child_results: list[dict] = []
            for child in children:
                DOMParser._walk(child, child_results, depth + 1)
            if child_results:
                pruned["children"] = child_results

            results.append(pruned)

        elif is_structural and has_name:
            # Keep structural elements for context, recurse into children
            pruned = {"role": role, "name": name}
            child_results = []
            for child in children:
                DOMParser._walk(child, child_results, depth + 1)
            if child_results:
                pruned["children"] = child_results
            results.append(pruned)

        else:
            # Not relevant, but recurse into children (they might be)
            for child in children:
                DOMParser._walk(child, results, depth + 1)

    @staticmethod
    def serialize(pruned_nodes: list[dict[str, Any]]) -> str:
        """Convert pruned nodes to a JSON string, truncating if too long.

        Args:
            pruned_nodes: Output from prune().

        Returns:
            JSON string within MAX_TREE_CHARS.
        """
        full_json = json.dumps(pruned_nodes, indent=2, ensure_ascii=False)

        if len(full_json) <= MAX_TREE_CHARS:
            return full_json

        # Progressive truncation: remove children of structural nodes
        logger.info(
            "A11y tree too long (%d chars), truncating to %d…",
            len(full_json), MAX_TREE_CHARS,
        )

        # Strategy: flatten — remove nested children, keep top-level elements
        flattened = DOMParser._flatten(pruned_nodes)
        flat_json = json.dumps(flattened, indent=2, ensure_ascii=False)

        if len(flat_json) <= MAX_TREE_CHARS:
            return flat_json

        # Last resort: take the first N elements that fit
        truncated: list[dict] = []
        running_len = 2  # for "[]"
        for node in flattened:
            node_str = json.dumps(node, ensure_ascii=False)
            if running_len + len(node_str) + 2 > MAX_TREE_CHARS:
                break
            truncated.append(node)
            running_len += len(node_str) + 2  # comma + space

        logger.warning(
            "A11y tree heavily truncated: %d → %d elements",
            len(flattened), len(truncated),
        )
        return json.dumps(truncated, indent=2, ensure_ascii=False)

    @staticmethod
    def _flatten(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Flatten a nested tree into a single-level list."""
        flat: list[dict[str, Any]] = []
        for node in nodes:
            children = node.pop("children", [])
            flat.append(node)
            if children:
                flat.extend(DOMParser._flatten(children))
        return flat

    @staticmethod
    def get_page_summary(pruned_nodes: list[dict[str, Any]]) -> str:
        """Generate a one-line summary of the page's interactive elements.

        Useful for logging and status updates.
        """
        counts: dict[str, int] = {}
        for node in DOMParser._flatten([n.copy() for n in pruned_nodes]):
            role = node.get("role", "unknown")
            counts[role] = counts.get(role, 0) + 1

        parts = [f"{count} {role}s" for role, count in sorted(counts.items())]
        return f"Page has: {', '.join(parts)}" if parts else "Page appears empty"
