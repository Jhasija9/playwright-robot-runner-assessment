# ai/planner_llm.py (replace existing content below imports)

import os, re, json
from typing import Any, Dict, List
import google.generativeai as genai
from tenacity import retry, wait_exponential, stop_after_attempt
from pydantic import ValidationError
from ai.actions import Plan

SYSTEM_PROMPT = (
    "You are a web automation planner. Produce ONLY raw JSON matching:\n"
    '{ "actions": [ Action ], "done": boolean }\n\n'
    "Action (one of):\n"
    '1) {"type":"navigate","url":"https://..."}\n'
    '2) {"type":"click_by_role","role":"button","name":"Login"}\n'
    '3) {"type":"click","selector":"CSS"}\n'
    '4) {"type":"type","selector":"CSS","text":"VALUE","clear_first":true}\n'
    '5) {"type":"wait_for","selector":"CSS"} OR {"type":"wait_for","url_contains":"..."}\n'
    '6) {"type":"expect_text","selector":"CSS","contains":"..."}\n'
    '7) {"type":"extract_text","selector":"CSS","var":"NAME"}\n\n'
    "Rules: use exact keys; do not invent new fields; do not return Markdown; no ``` fences."
)

def _extract_json(text: str) -> str:
    m = re.search(r"\{[\s\S]*\}", text or "")
    return m.group(0) if m else (text or "{}")

def _normalize_actions(d: Dict[str, Any]) -> Dict[str, Any]:
    """Coerce common LLM variants into our strict schema."""
    acts: List[Dict[str, Any]] = []
    for a in d.get("actions", []) or []:
        if not isinstance(a, dict):
            continue
        t = a.get("type", "").strip().lower()

        # Common synonyms -> canonical
        if t in {"enter", "input", "fill"}:
            t = "type"
        if t in {"press_button", "press"} and a.get("role") and a.get("name"):
            t = "click_by_role"
        if t in {"wait"}:
            t = "wait_for"

        a["type"] = t

        # Coerce keys
        if t == "type":
            if "text" not in a and "value" in a:
                a["text"] = a.pop("value")
            a.setdefault("clear_first", True)
        if t == "click" and "role" in a and "name" in a and "selector" not in a:
            # Model mixed the two styles; prefer role-based
            a["type"] = "click_by_role"
        if t == "wait_for":
            # Keep only supported keys
            for k in list(a.keys()):
                if k not in {"type", "selector", "url_contains", "url_regex", "title_contains"}:
                    if k not in {"type"}:
                        a.pop(k, None)

        acts.append(a)
    d["actions"] = acts
    d.setdefault("done", False)
    return d

@retry(wait=wait_exponential(multiplier=1, max=8), stop=stop_after_attempt(3))
def plan_actions(goal: str, page_state: Dict[str, Any], model: str = "gemini:gemini-2.5-flash") -> Plan:
    provider, _, model_name = model.partition(":")
    if provider != "gemini":
        raise RuntimeError("Only gemini provider is enabled")
    genai.configure(api_key=os.environ["GOOGLE_API_KEY"])

    gmodel = genai.GenerativeModel(
        model_name=model_name,
        system_instruction=SYSTEM_PROMPT,
        generation_config={"temperature": 0, "response_mime_type": "application/json"},
    )

    user = f"Goal: {goal}\n\nPage state (JSON):\n{page_state}\n\nReturn only JSON."
    resp = gmodel.generate_content([{"role": "user", "parts": [user]}])
    raw = _extract_json(resp.text or "{}")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Sometimes the model still wraps in fences; do a second pass
        raw = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(_extract_json(raw) or "{}")

    data = _normalize_actions(data)
    try:
        return Plan.model_validate(data)
    except ValidationError as ve:
        raise RuntimeError(f"Planner returned invalid plan: {ve}")
