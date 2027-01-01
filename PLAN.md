# PLAN.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

* **Phase 1 — Multi-Asset Data & MarketBasketAnalysis Engine:** Build `data/catalog.json` (all 12 product/transfer/syndicate types), synthetic HNW engineer portfolio co-adoption transactions, `services/mkt_bskt_anlys_engine.py`, `services/graph_kb.py` + `data/wealth_graph.json` (`@RAG_PIPELINE.md`), and `services/openrouter_client.py` (`MOCK_MODE` supported).
* **Phase 2 — JEV & Suitability Guardrails:** Implement Pydantic schemas (`Choice`, `Noul`, `Score`) in `agent/schemas.py`, JEV parser in `agent/jev_tools.py`, and PII + Accredited/QP suitability gates in `agent/guardrails.py`.
* **Phase 3 — LangGraph & LangSmith Evals:** Wire stateful graph (`agent/graph.py`) including `kb_retriever` (`@RAG_PIPELINE.md`) with LangSmith tracing and create compliance + basket-lift eval suite (`evals/run_evals.py`).
* **Phase 4 — Flask Portal & GitHub Setup:** Build Flask app (`app.py`) and clean single-page Wealth Copilot UI (`templates/index.html`) showing live JEV investor tier/scores, cross-asset & transfer bundles, Syndicate IOI triggers, retrieved GraphDB paths & source citations (`@RAG_PIPELINE.md`), guardrail logs, and lightweight `.md <-> /wiki` architecture pages ([WIKI.md](./WIKI.md)), plus `README.md`.
