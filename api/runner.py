from __future__ import annotations
from typing import Any, Dict, List
from playwright.sync_api import sync_playwright
from robot_playwright_docs import run_steps, ensure_artifacts_dir, render_template, run_ai_mode


def run_scenario_job(scenario_path: str, headed: bool, timeout_ms: int) -> Dict[str, Any]:
    import yaml
    ensure_artifacts_dir()
    with open(scenario_path, "r", encoding="utf-8") as f:
        scenario = yaml.safe_load(f)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        context = browser.new_context()
        page = context.new_page()
        try:
            variables = run_steps(page, scenario, default_timeout_ms=timeout_ms)
            message = render_template(scenario.get("output", {}).get("template", "Success!"), variables)
            return {"message": message}
        finally:
            context.close()
            browser.close()


def run_ai_job(goal: str, start_url: str | None, model: str, max_steps: int, allowed_hosts: List[str], headed: bool) -> Dict[str, Any]:
    ensure_artifacts_dir()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        context = browser.new_context()
        page = context.new_page()
        try:
            if start_url:
                page.goto(start_url)
            run_ai_mode(page, goal=goal, model=model, max_steps=max_steps, allowed_hosts=allowed_hosts)
            return {"message": "Success!"}
        finally:
            context.close()
            browser.close()
