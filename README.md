# Playwright Robot: Scenarios, AI (Gemini), and HTTP API

This repo automates browser flows with Playwright for Python in two ways:
- Scenario mode: run declarative YAML steps.
- AI mode: send a plain‑English goal; Gemini plans the steps.
Optionally, expose both as an HTTP API (FastAPI).

## 0) Prerequisites

- Python 3.10+ and Playwright browsers
- macOS/Linux or Windows (PowerShell)
- Optional: Google Gemini API key (for AI mode)

Install:
```bash
pip install -r requirements.txt
python -m playwright install
```

Folder highlights:
- `robot_playwright_docs.py` — main runner (scenarios + AI)
- `scenarios/` — sample scenarios (SauceDemo etc.)
- `ai/` — AI planner code (Gemini), action schema
- `api/` — FastAPI service wrapper
- `artifacts/` — traces/screenshots on failure

Artifacts:
- Enable with `--trace on --screenshot-on-fail`
- View a trace: `playwright show-trace artifacts/trace_XXXX.zip`

---

## 1) Scenario Mode (YAML)

Run a prebuilt flow with stable selectors (no AI or API keys needed).

Example: SauceDemo login + add backpack + checkout
```bash
python robot_playwright_docs.py --scenario scenarios/saucedemo_login.yml --headless
```

Scenario variables (edit inside `scenarios/saucedemo_login.yml`):
```yaml
vars:
  username: "standard_user"
  password: "secret_sauce"
  first_name: "Janet"
  last_name: "Tester"
  postal_code: "95014"
  product: "Sauce Labs Backpack"
```
- Site: https://www.saucedemo.com
- Demo credentials: `standard_user` / `secret_sauce`
- Output: prints a final “Success!” message on completion.

Another example (Demo Web Shop, requires your own account):
- File: `scenarios/demowebshop_login.yml`
- Set env vars before running:
  - `DEMO_EMAIL`, `DEMO_PASSWORD`

---

## 2) AI Mode (Gemini)

Let the LLM plan steps from a plain‑English goal. Requires a Google API key.

Get a Gemini key:
- Create at Google AI Studio (API Keys): https://aistudio.google.com/app/apikey
- Free tier has monthly limits; higher usage is paid.

Set key (do not commit it):
```bash
# macOS/Linux
export GOOGLE_API_KEY="YOUR_GEMINI_KEY"
# Windows PowerShell
setx GOOGLE_API_KEY "YOUR_GEMINI_KEY"
$env:GOOGLE_API_KEY="YOUR_GEMINI_KEY"
```

Pick a supported model (examples that commonly work):
- `gemini-2.5-flash`
- `gemini-2.5-flash-8b-latest`
If unsure, list what your key supports:
```python
python - << 'PY'
import os, google.generativeai as genai
genai.configure(api_key=os.environ["GOOGLE_API_KEY"])
print("\n".join(m.name for m in genai.list_models()
  if "generateContent" in getattr(m, "supported_generation_methods", [])))
PY
```

Run AI examples:
- Login and open cart:
```bash
python robot_playwright_docs.py --ai \
  --goal "Log in with standard_user/secret_sauce and open the cart" \
  --start-url https://www.saucedemo.com \
  --model gemini:gemini-2.5-flash \
  --max-steps 10 --allowed-hosts saucedemo.com --headed
```

- Full checkout:
```bash
python robot_playwright_docs.py --ai \
  --goal "Log in with standard_user/secret_sauce; add 'Sauce Labs Backpack'; checkout with first name Janet, last name Tester, postal 95014; finish on the Complete page." \
  --start-url https://www.saucedemo.com \
  --model gemini:gemini-2.5-flash \
  --max-steps 25 --allowed-hosts saucedemo.com --headed --trace on --screenshot-on-fail
```

Troubleshooting:
- “Model not found (404)”: use one from your model list (see snippet above).
- “Done:true with no actions”: re‑run with a more specific goal; the planner is tuned to avoid empty plans.
- JSON code fences: the planner strips them automatically in our implementation.

---

## 3) HTTP API (FastAPI)

Start a small service so you can trigger runs remotely (curl/Postman/CI).

Set env vars:
```bash
export API_KEY="devkey"                 # your service key (any string)
export GOOGLE_API_KEY="YOUR_GEMINI_KEY" # only needed for AI endpoint
```

Run the API:
```bash
uvicorn api.main:app --reload --port 8000
```

Endpoints:
- POST `/run/scenario`
  - Body:
    ```json
    { "scenario_path": "scenarios/saucedemo_login.yml", "headed": false, "timeout_ms": 15000 }
    ```
- POST `/run/ai`
  - Body:
    ```json
    {
      "goal": "Log in and open the cart",
      "start_url": "https://www.saucedemo.com",
      "model": "gemini:gemini-2.5-flash",
      "max_steps": 20,
      "allowed_hosts": ["saucedemo.com"],
      "headed": true
    }
    ```
- GET `/jobs/{job_id}`

Example requests:
```bash
# Scenario run
curl -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"scenario_path":"scenarios/saucedemo_login.yml","headed":false}' \
  http://localhost:8000/run/scenario

# AI run
curl -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"goal":"Log in and open the cart","start_url":"https://www.saucedemo.com","model":"gemini:gemini-2.5-flash","allowed_hosts":["saucedemo.com"],"headed":true}' \
  http://localhost:8000/run/ai

# Poll job status
curl -H "X-API-Key: $API_KEY" http://localhost:8000/jobs/<JOB_ID>
```

Security:
- Simple header auth `X-API-Key` (set `API_KEY`).
- Domain guard: `allowed_hosts` blocks navigation outside your allowlist.

---

## Quick Reference

Common flags (CLI):
- `--headed` / `--headless` — show browser or not
- `--timeout` — default per‑step timeout (ms)
- `--trace on` `--screenshot-on-fail` — save artifacts on failures
- `--max-steps` — cap AI loop
- `--allowed-hosts` — safety allowlist for AI navigation

Demo credentials (SauceDemo):
- Username: `standard_user`
- Password: `secret_sauce`
- Site: https://www.saucedemo.com

