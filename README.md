# ApexWealth AI

Multi-Asset Advisory & Portfolio Bundling Engine for US High-Net-Worth (HNW) tech engineers.

Built with **Python 3.14**, **Flask**, **LangGraph**, **LangSmith**, **OpenRouter** (`openai/gpt-4o-mini`), **Pydantic**, **NetworkX**, **pandas/mlxtend**, and **SQLite**.

## Features
- **19-Category Multi-Asset Shelf (`data/catalog.json`):** Public Markets & Cash, Derivatives & Structured, Alternatives (HF/PE/Private Credit/VC — New & Alt-Transfer), Real Assets & Digital (REITs, Commodities, Spot BTC/ETH ETFs), Tax Wrappers (DAF/529/Mega Backdoor Roth), and Equity/Fixed Income Syndicates (IOI).
- **JEV Structured Intent Extraction (`agent/schemas.py`, `agent/jev_tools.py`):** Converts unstructured engineer chat into strict Pydantic `Choice`, `Noul`, and `Score` fields inside `ClientIntent`.
- **Cross-Asset MarketBasketAnalysis Engine (`services/mkt_bskt_anlys_engine.py`):** Association rules across synthetic multi-asset co-adoption transactions with investor-tier eligibility gating and transfer/syndicate boosts.
- **6-Node LangGraph Workflow (`agent/graph.py`):**
  1. `guardrail_in` — blocks prompt injection and redacts SSN, EIN, and external brokerage account numbers.
  2. `jev_extractor` — extracts typed `ClientIntent`.
  3. `kb_retriever` — 2-hop NetworkX GraphRAG (`63` nodes, `186` edges) + BM25/RRF over desk notes & `HKMA SA-2` regulations.
  4. `mkt_bskt_anlys_recommender` — selects top 2 cross-asset recommendations, transfers, or active Syndicate IOIs.
  5. `advisory_chatbot` — concise, engineer-friendly response (`openai/gpt-4o-mini` or deterministic `MOCK_MODE`).
  6. `guardrail_out` — validates active SKUs, verifies citations, enforces `Retail` / `Accredited` / `Qualified_Purchaser` suitability, blocks return guarantees, and caps fee waivers at **25 bps**.
- **2-View Portal, IAM/RBAC, A2A & Wiki (`app.py`, `templates/`):** Clean Investor Copilot (`/`), RBAC-protected Advisor/Compliance Workbench (`/advisor`), `a2a/0.2` endpoints ([docs/A2A.md](./docs/A2A.md)), and lightweight `docs/*.md ↔ /wiki` pages ([docs/WIKI.md](./docs/WIKI.md)).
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

# 4b. (Optional) Rebuild GraphRAG index & pre-warm embeddings cache
python -m scripts.reindex_rag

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
- `GET /api/ips-profiles` — List mock client IPS profiles (`data/ips_profiles.json`)
- `GET /api/market-events` — List sample market volatility events (`data/market_events.json`)
- `POST /api/rebalance` — Run deterministic drift, TLH & hard IPS compliance rebalance proposal
- `GET /api/jev-audit` — Read append-only JEV decision audit trail (`data/runtime/jev_audit.jsonl`)
- `GET /api/evals` — Return evaluation metrics report

## Demo Accounts & Prompts
See the full tabular **Demo Prompts & Expected Behavior** matrix in [docs/WIKI.md](./docs/WIKI.md) (rendered live at `/wiki/wiki`) and the guided walkthrough in [docs/Demo.md](./docs/Demo.md).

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
