# RENDER.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [PLAN.md](./PLAN.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

## Target Platform
* **Host:** Render Free Tier Web Service (Python runtime, 512 MB RAM, `autoDeploy: false` — trigger manually when ready to save build minutes)

## Required Repo Artifacts
1. **`requirements.txt`:** Must include `gunicorn` alongside `flask`, `langchain`, `langgraph`, `langsmith`, and lightweight data libs (`pandas`/`mlxtend` only—no heavy ML packages).
2. **`render.yaml` (Blueprint):**
   ```yaml
   services:
     - type: web
       name: apexwealth-ai
       branch: initialCut
       autoDeploy: false
       runtime: python
       plan: free
       buildCommand: pip install -r requirements.txt
       startCommand: gunicorn app:app --workers 1 --threads 2 --timeout 120
       envVars:
         - key: PYTHON_VERSION
           value: 3.14.0
         - key: MOCK_MODE
           value: "false"
         - key: CHAT_MODEL
           value: openai/gpt-4o-mini
         - key: JEV_MODEL
           value: openai/gpt-4o-mini
         - key: OPENROUTER_API_KEY
           sync: false
         - key: LANGCHAIN_TRACING_V2
           value: "true"
         - key: LANGCHAIN_API_KEY
           sync: false
         - key: LANGCHAIN_WORKSPACE_ID
           sync: false
         - key: LANGCHAIN_ENDPOINT
           value: https://aws.api.smith.langchain.com
         - key: LANGCHAIN_PROJECT
           value: apexwealth-ai
   ```
   > For AWS-hosted LangSmith (`aws.smith.langchain.com`), use `https://aws.api.smith.langchain.com`. Use `https://api.smith.langchain.com` (US) or `https://eu.api.smith.langchain.com` (EU) otherwise. Set `LANGCHAIN_WORKSPACE_ID` in Render if using an org-scoped key.
3. **`app.py` Startup & Health Requirements:**
   * Bind to `os.environ.get("PORT", 5000)` when run locally; expose WSGI `app` object at module top level for Gunicorn.
   * Auto-seed SQLite database and MarketBasketAnalysis rules on startup if missing (handles Render's ephemeral disk on redeploys).
   * Expose `GET /health` returning `{"status": "ok"}` (HTTP 200) for Render health checks.

## Free-Tier Constraints (Antigravity Rules)
* **512 MB RAM Cap:** Keep synthetic transaction history <= 3,000 rows and use 1 Gunicorn worker (`--workers 1 --threads 2`) to prevent out-of-memory crashes.
* **Cold Starts:** Set `--timeout 120` so multi-node LangGraph + OpenRouter + JEV requests do not time out on wake-up.
