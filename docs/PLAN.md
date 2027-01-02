# PLAN.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

```mermaid
flowchart LR
  P1["Phase 1<br/>Data & MBA Engine"] --> P2["Phase 2<br/>JEV & Guardrails"]
  P2 --> P3["Phase 3<br/>LangGraph & GraphRAG"]
  P3 --> P4["Phase 4<br/>Portal, IAM & Wiki"]
  P4 --> P5["Phase 5<br/>A2A, Quant & Trace"]
```

* **Phase 1 — Data & MarketBasketAnalysis:** 19-category `data/catalog.json`, synthetic co-adoption transactions, `services/mkt_bskt_anlys_engine.py`, `services/graph_kb.py`, and `services/openrouter_client.py` (`MOCK_MODE` supported).
* **Phase 2 — JEV & Guardrails:** Pydantic `Choice` / `Noul` / `Score` (`agent/schemas.py`), `agent/jev_tools.py`, and PII / suitability / 25 bps fee-cap gates (`agent/guardrails.py`).
* **Phase 3 — LangGraph & GraphRAG:** Stateful workflow (`agent/graph.py`), 2-hop NetworkX + BM25/RRF (`HKMA SA-2`), LangSmith tracing, and `evals/run_evals.py`.
* **Phase 4 — Portal, IAM & Wiki:** Flask API (`app.py`), Investor (`/`) & RBAC Advisor (`/advisor`) views, live `.md ↔ /wiki` renderer, and Render Blueprint.
* **Phase 5 — A2A Rebalancing & System-One Trace:** `a2a/0.2` protocol with 7 specialist skills (`agent/a2a.py`), `route_specialists_jev()`, typed `A2AHandoff` artifacts, `data/ips_profiles.json` + `data/market_events.json`, deterministic `services/portfolio_quant.py` (`quant_rebalancer ↔ quant_compliance` loop), append-only `data/runtime/jev_audit.jsonl`, and Advisor UI + HTTP wiring.
