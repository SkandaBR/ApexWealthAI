# HIGHLIGHTS.md
**References:** [VISION.md](./VISION.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [Demo.md](./Demo.md)

```mermaid
flowchart LR
  S1["System One: JEV<br/>Intent · Routing · Trace"] --> Q["Deterministic Quant<br/>Drift · TLH · IPS Math"]
  Q --> A2A["A2A (7 Specialists)<br/>Typed JSON Handoffs"]
  A2A --> RAG["Hybrid GraphRAG<br/>BM25 + Dense + RRF"]
  RAG --> S2["System Two: Copilot<br/>Grounded Citations + HITL"]
```

* **Stateful LangGraph + System One (`JEV`):** Guardrails → typed `Choice` / `Noul` / `Score` extraction & specialist routing (logged to `data/runtime/jev_audit.jsonl`) → GraphRAG → iterative Quant ↔ Compliance loop → MarketBasketAnalysis → layered summary/detail replies (`MemorySaver`).
* **Deterministic Quant Layer:** Pure-Python drift, concentration cap, tax-loss harvesting (TLH), restricted-list, turnover, and cash-floor checks across 3 HNW engineer IPS profiles (`data/ips_profiles.json`) and market shock events (`data/market_events.json`)—zero LLM arithmetic.
* **Hybrid GraphRAG (`hnswlib` + Multi-Regulator):** 2-hop NetworkX traversal (`63` nodes, `186` edges) + BM25 + cached OpenRouter embeddings (`data/runtime/embeddings_cache.json`) queried via **`hnswlib` HNSW** (`services/hnsw_index.py`, exact-cosine/TF-IDF fallback) fused with RRF across `HK`, `EU`, and `US` regulatory PDFs.
* **Hybrid Recommender (19 Asset Classes + IOIs):** Association rules (`support / confidence / lift`) + deterministic SEC/FINRA tier gates + live JEV intent boosts—explainable and cold-start friendly.
* **IAM + A2A (`a2a/0.2`) + HITL:** Separate Investor (`/`) and RBAC Advisor (`/advisor`) views with `/.well-known/agent.json`, `/a2a/tasks` (supporting `ips_profile_id`/`event_id`), typed `A2AHandoff` artifacts, and RBAC `/resolve` escalation inbox.
