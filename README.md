# ApexWealth AI

Multi-Asset Advisory & Portfolio Bundling Engine for US High-Net-Worth (HNW) tech engineers.

Built with **Python 3.14**, **Flask**, **LangGraph**, **LangSmith**, **OpenRouter** (`openai/gpt-5o-mini` + `typesafe/jev`), **Pydantic**, **pandas/mlxtend**, and **SQLite**.

## Features
- **12-Category Multi-Asset Shelf (`data/catalog.json`):** Equities, Mutual Funds, ETFs, Fixed Income, Forex, Listed Options, OTC Derivatives, Structured Products, Hedge Funds (New & Transfer), Private Equity (New & Transfer), Equity Syndicates (IOI), and Fixed Income Syndicates (IOI).
- **JEV Structured Intent Extraction (`agent/schemas.py`, `agent/jev_tools.py`):** Converts unstructured engineer chat into strict Pydantic `Choice`, `Noul`, and `Score` fields inside `ClientIntent`.
- **Cross-Asset MarketBasketAnalysis Engine (`services/mkt_bskt_anlys_engine.py`):** Association rules across synthetic multi-asset co-adoption transactions with investor-tier eligibility gating and transfer/syndicate boosts.
- **5-Node LangGraph Workflow (`agent/graph.py`):**
  1. `guardrail_in` — blocks prompt injection and redacts SSN, EIN, and external brokerage account numbers.
  2. `jev_extractor` — extracts typed `ClientIntent`.
  3. `mkt_bskt_anlys_recommender` — selects top 2 cross-asset recommendations, transfers, or active Syndicate IOIs.
  4. `advisory_chatbot` — concise, engineer-friendly response (`openai/gpt-5o-mini` or deterministic `MOCK_MODE`).
  5. `guardrail_out` — validates active SKUs, enforces `Retail` / `Accredited` / `Qualified_Purchaser` suitability, blocks return guarantees, and caps fee waivers at **25 bps**.
- **Single-Page Wealth Copilot Portal & Wiki (`app.py`, `templates/`):** Live JEV tier & propensity meter, cross-asset & HF/PE transfer cards, interactive Syndicate IOI submission buttons, retrieved GraphDB paths/citations, compliance guardrail audit log, and lightweight `.md ↔ /wiki` visual architecture pages ([WIKI.md](./WIKI.md)).
- **Evaluation Suite (`evals/run_evals.py`):** Verifies JEV schema integrity, suitability compliance, zero PII leaks, injection blocking, and cross-asset basket lift vs. static baseline.

## Quickstart

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment (defaults to MOCK_MODE=true; no API credits needed)
Copy-Item .env.example .env

# 3. Run unit & integration tests
pytest -v

# 4. Run evaluation suite
python -m evals.run_evals

# 5. Start the Flask Wealth Copilot portal
python app.py
```

Open `http://127.0.0.1:5000`.

## API Endpoints
- `GET /` — Single-page Wealth Copilot UI with visual pipeline strip & wiki cross-links
- `GET /wiki` — Lightweight architecture Wiki hub
- `GET /wiki/<slug>` — Live rendered `.md` child page (`vision`, `tech-stack`, `requirements`, `rag-pipeline`, `plan`, `render`, `wiki`)
- `GET /api/wiki` — JSON list of wiki pages
- `GET /health` — Render health check (`{"status": "ok"}`)
- `GET /api/health` — Status, active models, `mock_mode`, catalog & rule counts
- `GET /api/catalog?tier=<Tier>` — Multi-asset product catalog (optionally filtered by investor tier)
- `GET /api/syndicates?tier=<Tier>` — Open eligible Syndicate IOI offerings
- `POST /api/chat` — Run one turn through the LangGraph advisor pipeline
- `POST /api/ioi` — Submit a simulated Syndicate IOI (enforces tier suitability and minimum IOI)
- `GET /api/iois` — List recently submitted Syndicate IOIs
- `GET /api/evals` — Return evaluation metrics report

## Demo Accounts & Prompts
See the full tabular **Demo Prompts & Expected Behavior** matrix in [WIKI.md](./WIKI.md) (rendered live at `/wiki/wiki`).

| Role | Email | Password | Default Route |
| :--- | :--- | :--- | :--- |
| Investor (`Accredited`) | `investor@apexwealth.demo` | `investor123` | `/` |
| Wealth Advisor | `advisor@apexwealth.demo` | `advisor123` | `/advisor` |
| Compliance Officer | `compliance@apexwealth.demo` | `compliance123` | `/advisor` |

## Live Mode (OpenRouter & LangSmith)
In `.env`:
- Set `MOCK_MODE=false` and provide `OPENROUTER_API_KEY` to call live OpenRouter models.
- Optionally set `LANGCHAIN_TRACING_V2=true` and `LANGCHAIN_API_KEY` for LangSmith tracing.
- Run `python -m evals.run_evals --live --langsmith` to evaluate live responses and sync the dataset.
