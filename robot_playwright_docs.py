import argparse
import os
import re
import sys
import time
import json
import pathlib
from typing import Any, Dict, List, Optional

import yaml
from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError,
    expect,
)

ARTIFACTS_DIR = "artifacts"


def ensure_artifacts_dir() -> str:
    path = pathlib.Path(ARTIFACTS_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def render_template(template: str, variables: Dict[str, Any]) -> str:
    def replace_token(match: re.Match) -> str:
        token = match.group(1)
        if token.startswith("env."):
            env_key = token.split(".", 1)[1]
            return os.environ.get(env_key, "")
        if token.startswith("vars."):
            var_key = token.split(".", 1)[1]
            return str(variables.get(var_key, ""))
        return match.group(0)

    return re.sub(r"\$\{([^}]+)\}", replace_token, template)


def load_scenario(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generic Playwright Robot Driver (Config-driven)")
    parser.add_argument("--scenario", help="Path to YAML/JSON scenario file")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--headed", action="store_true", help="Run in headed mode")
    group.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--timeout", type=int, default=15000, help="Default per-step timeout in ms")
    parser.add_argument("--trace", choices=["on", "off"], default="off", help="Enable Playwright tracing")
    parser.add_argument("--screenshot-on-fail", action="store_true", help="Capture screenshot on failure")
    # AI mode
    parser.add_argument("--ai", action="store_true", help="Enable AI planning mode (MCP + LLM)")
    parser.add_argument("--goal", help="Natural language goal for AI mode")
    parser.add_argument("--start-url", help="Optional start URL for AI mode")
    parser.add_argument("--max-steps", type=int, default=20, help="Max AI planning loops")
    # parser.add_argument("--model", default="openai:gpt-4o-mini", help="LLM provider:model")
    parser.add_argument("--model", default="gemini:gemini-1.5-flash", help="LLM provider:model")
    parser.add_argument("--allowed-hosts", default="", help="Comma-separated allow-listed hosts")
    return parser.parse_args()


class StepExecutionError(Exception):
    pass


def to_ms(value: Optional[int], default_ms: int) -> int:
    return int(value) if value is not None else int(default_ms)


def log(msg: str) -> None:
    print(msg, flush=True)


def run_steps(page, scenario: Dict[str, Any], default_timeout_ms: int) -> Dict[str, Any]:
    # Initialize variables from scenario vars (support env substitution)
    raw_vars = scenario.get("vars", {}) or {}
    variables: Dict[str, Any] = {}
    for k, v in raw_vars.items():
        if isinstance(v, str):
            variables[k] = render_template(v, variables)
        else:
            variables[k] = v

    steps: List[Dict[str, Any]] = scenario.get("steps", [])

    for idx, step in enumerate(steps, start=1):
        action = step.get("action")
        if not action:
            raise StepExecutionError(f"Step {idx} missing 'action'")

        # Render dynamic values for all string fields in the step
        step_rendered = {}
        for k, v in step.items():
            if isinstance(v, str):
                step_rendered[k] = render_template(v, {**variables})
            else:
                step_rendered[k] = v

        timeout_ms = to_ms(step_rendered.get("timeout_ms"), default_timeout_ms)
        log(f"[{idx}/{len(steps)}] {action} :: {json.dumps({k: v for k, v in step_rendered.items() if k != 'action'})}")

        try:
            if action == "navigate":
                url = step_rendered["url"]
                page.goto(url, timeout=timeout_ms)

            elif action == "wait_for":
                selector = step_rendered.get("selector")
                url_contains = step_rendered.get("url_contains")
                url_regex = step_rendered.get("url_regex")
                title_contains = step_rendered.get("title_contains")
                if selector:
                    page.locator(selector).wait_for(state="visible", timeout=timeout_ms)
                elif url_regex:
                    try:
                        pattern = re.compile(url_regex)
                    except re.error as rx:
                        raise StepExecutionError(f"Invalid url_regex: {rx}")
                    page.wait_for_url(pattern, timeout=timeout_ms)
                elif url_contains:
                    pattern = re.compile(".*" + re.escape(url_contains) + ".*")
                    page.wait_for_url(pattern, timeout=timeout_ms)
                elif title_contains:
                    end = time.time() + (timeout_ms / 1000.0)
                    while time.time() < end:
                        if title_contains in page.title():
                            break
                        time.sleep(0.1)
                    else:
                        raise PlaywrightTimeoutError(f"Title did not contain '{title_contains}' in {timeout_ms}ms")
                else:
                    raise StepExecutionError("wait_for requires 'selector' or 'url_contains' or 'url_regex' or 'title_contains'")

            elif action == "click":
                selector = step_rendered["selector"]
                page.locator(selector).click(timeout=timeout_ms)

            elif action == "type":
                selector = step_rendered["selector"]
                text = step_rendered.get("text", "")
                clear_first = bool(step_rendered.get("clear_first", True))
                locator = page.locator(selector)
                locator.wait_for(state="visible", timeout=timeout_ms)
                if clear_first:
                    locator.fill("", timeout=timeout_ms)
                locator.type(text, timeout=timeout_ms)

            elif action == "press":
                selector = step_rendered.get("selector")
                key = step_rendered["key"]
                if selector:
                    page.locator(selector).press(key, timeout=timeout_ms)
                else:
                    page.keyboard.press(key)

            elif action == "select_option":
                selector = step_rendered["selector"]
                value = step_rendered.get("value")
                label = step_rendered.get("label")
                locator = page.locator(selector)
                if value is not None:
                    locator.select_option(value=str(value))
                elif label is not None:
                    locator.select_option(label=str(label))
                else:
                    raise StepExecutionError("select_option requires 'value' or 'label'")

            elif action == "check":
                selector = step_rendered["selector"]
                locator = page.locator(selector)
                locator.check(timeout=timeout_ms)

            elif action == "uncheck":
                selector = step_rendered["selector"]
                locator = page.locator(selector)
                locator.uncheck(timeout=timeout_ms)

            elif action == "upload_files":
                selector = step_rendered["selector"]
                files = step_rendered.get("paths") or []
                page.locator(selector).set_input_files(files)

            elif action == "expect_visible":
                selector = step_rendered["selector"]
                expect(page.locator(selector)).to_be_visible(timeout=timeout_ms)

            elif action == "expect_text":
                selector = step_rendered["selector"]
                contains = step_rendered.get("contains")
                if contains is None:
                    raise StepExecutionError("expect_text requires 'contains'")
                expect(page.locator(selector)).to_contain_text(contains, timeout=timeout_ms)

            elif action == "extract_text":
                selector = step_rendered["selector"]
                var_name = step_rendered["var"]
                text_content = page.locator(selector).inner_text(timeout=timeout_ms)
                variables[var_name] = text_content.strip()

            elif action == "set_var":
                var_name = step_rendered["var"]
                value = step_rendered.get("value", "")
                if isinstance(value, str):
                    value = render_template(value, variables)
                variables[var_name] = value

            elif action == "generate_email":
                var_name = step_rendered.get("var", "email")
                domain = step_rendered.get("domain", "example.com")
                prefix = step_rendered.get("prefix", "user")
                ts = int(time.time() * 1000)
                variables[var_name] = f"{prefix}+{ts}@{domain}"

            elif action == "sleep":
                ms = int(step_rendered.get("ms", 250))
                time.sleep(ms / 1000.0)

            else:
                raise StepExecutionError(f"Unknown action '{action}'")

        except (PlaywrightTimeoutError, PlaywrightError, AssertionError) as e:
            raise StepExecutionError(f"Step {idx} '{action}' failed: {e}") from e

    return variables


def host_allowed(url: str, allowed_hosts: List[str]) -> bool:
    try:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
    except Exception:
        return False
    return any(host.endswith(h.strip()) for h in allowed_hosts if h.strip())


def run_ai_mode(page, goal: str, model: str, max_steps: int, allowed_hosts: List[str]) -> None:
    from mcp_client import get_page_state
    from ai.planner_llm import plan_actions

    for i in range(max_steps):
        state = get_page_state(page)
        log(f"[AI] Observation #{i+1}: {state.get('url')}")
        plan = plan_actions(goal=goal, page_state=state, model=model)
        if plan.done:
            print("Success! AI reported done.")
            return
        # Map AI actions to our steps
        steps: List[Dict[str, Any]] = []
        for a in plan.actions:
            t = a.get("type") if isinstance(a, dict) else getattr(a, "type", None)
            payload = a if isinstance(a, dict) else a.model_dump()
            if t == "navigate":
                url = payload.get("url", "")
                if not host_allowed(url, allowed_hosts):
                    raise StepExecutionError(f"Blocked navigate to host not allowed: {url}")
                steps.append({"action": "navigate", "url": url})
            elif t == "click_by_role":
                # Resolve via fallback: if selector suggested, prefer it; else use text as locator
                name = payload.get("name")
                # naive resolution: button with text
                if name:
                    steps.append({"action": "click", "selector": f"button:has-text(\"{name}\")"})
            elif t == "click":
                steps.append({"action": "click", "selector": payload.get("selector")})
            elif t == "type":
                steps.append({
                    "action": "type",
                    "selector": payload.get("selector"),
                    "text": payload.get("text", ""),
                    "clear_first": payload.get("clear_first", True),
                })
            elif t == "wait_for":
                step = {"action": "wait_for"}
                for k in ("selector", "url_contains", "url_regex", "title_contains"):
                    if payload.get(k) is not None:
                        step[k] = payload.get(k)
                steps.append(step)
            elif t == "expect_text":
                steps.append({
                    "action": "expect_text",
                    "selector": payload.get("selector"),
                    "contains": payload.get("contains", ""),
                })
            elif t == "extract_text":
                steps.append({
                    "action": "extract_text",
                    "selector": payload.get("selector"),
                    "var": payload.get("var", "extracted"),
                })
        scenario = {"steps": steps}
        run_steps(page, scenario, default_timeout_ms=15000)
    raise StepExecutionError("AI mode exceeded max steps without success")


def main() -> int:
    args = parse_args()
    headless = not args.headed if not args.headless else True

    ensure_artifacts_dir()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context()

        if args.trace == "on":
            context.tracing.start(screenshots=True, snapshots=True, sources=True)

        page = context.new_page()
        try:
            if args.ai:
                if not args.goal:
                    raise StepExecutionError("--goal is required in --ai mode")
                if args.start_url:
                    page.goto(args.start_url, timeout=args.timeout)
                allowed_hosts = [h.strip() for h in (args.allowed_hosts or "").split(",") if h.strip()]
                if args.start_url and allowed_hosts and not host_allowed(args.start_url, allowed_hosts):
                    raise StepExecutionError("Start URL host not in --allowed-hosts")
                run_ai_mode(page, goal=args.goal, model=args.model, max_steps=args.max_steps, allowed_hosts=allowed_hosts)
                print("Success! AI flow completed.")
                return 0

            if not args.scenario:
                raise StepExecutionError("--scenario is required when not in --ai mode")

            # Load scenario (YAML or JSON)
            if args.scenario.lower().endswith(".json"):
                with open(args.scenario, "r", encoding="utf-8") as f:
                    scenario = json.load(f)
            else:
                scenario = load_scenario(args.scenario)

            variables = run_steps(page, scenario, default_timeout_ms=args.timeout)
            template = scenario.get("output", {}).get("template", "Success!")
            rendered = render_template(template, variables)
            print(rendered)
            return 0
        except StepExecutionError as e:
            if args.screenshot_on_fail:
                ts = int(time.time() * 1000)
                screenshot_path = os.path.join(ARTIFACTS_DIR, f"failure_{ts}.png")
                try:
                    page.screenshot(path=screenshot_path, full_page=True)
                    log(f"Saved failure screenshot to {screenshot_path}")
                except Exception:
                    pass
            print(f"Failure: {e}")
            return 1
        finally:
            if args.trace == "on":
                ts = int(time.time() * 1000)
                trace_path = os.path.join(ARTIFACTS_DIR, f"trace_{ts}.zip")
                try:
                    context.tracing.stop(path=trace_path)
                    log(f"Saved trace to {trace_path}")
                except Exception:
                    pass
            context.close()
            browser.close()


if __name__ == "__main__":
    sys.exit(main())
