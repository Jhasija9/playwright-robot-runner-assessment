from __future__ import annotations
from typing import Any, Dict, List, Optional

# Placeholder/mimic for an MCP client.


def get_page_state(page) -> Dict[str, Any]:
    """Return a compact page state for the planner.

    Structure:
    {
      "url": str,
      "title": str,
      "elements": [
         {"role": str|None, "name": str|None, "text": str|None, "selector": str|None}
      ]
    }

    Fallback: we gather simple elements by common selectors; replace with MCP server integration.
    """
    state: Dict[str, Any] = {
        "url": page.url,
        "title": page.title() if hasattr(page, "title") else "",
        "elements": [],
    }
    # Collect basic interactive elements as a naive fallback
    selectors = [
        "a", "button", "input", "select", "textarea", "[role]", "[data-test]",
    ]
    # De-duplicate by element handle uniqueness
    seen: set[str] = set()
    for css in selectors:
        for loc in page.locator(css).all():
            try:
                text = loc.inner_text(timeout=200).strip()
            except Exception:
                text = ""
            try:
                role = loc.get_attribute("role")
            except Exception:
                role = None
            try:
                data_test = loc.get_attribute("data-test")
            except Exception:
                data_test = None
            # Compose a best-effort selector
            selector = None
            if data_test:
                selector = f"[data-test=\"{data_test}\"]"
            # Use text as name fallback
            name = text if text else None
            key = f"{selector}:{name}:{role}"
            if key in seen:
                continue
            seen.add(key)
            state["elements"].append({
                "role": role,
                "name": name,
                "text": text,
                "selector": selector,
            })
    return state
