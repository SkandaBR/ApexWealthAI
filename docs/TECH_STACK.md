# TECH_STACK.md
**References:** [VISION.md](./VISION.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [RENDER.md](./RENDER.md)

## Stack
* **Runtime:** Python 3.14, Flask (REST API + Jinja Investor/Advisor portal + live `/wiki`)
* **Orchestration:** LangGraph (stateful cyclic graph, `MemorySaver` checkpointing, Quant ↔ Compliance loop) & LangChain ecosystem
* **Observability & Traceability:** LangSmith (`@traceable` spans + dataset sync) & append-only JEV JSONL decision trace (`data/runtime/jev_audit.jsonl`)
* **Models (via OpenRouter API):**
  * `openai/gpt-4o-mini` — Narrative synthesis (`System Two`), layered summaries, and `JEV` structured extraction (`Choice`, `Noul`, `Score`)
  * `openai/text-embedding-3-small` — Dense GraphRAG embeddings (SHA-256 cached; TF-IDF fallback in `MOCK_MODE`)
* **Deterministic Data & Math:** Pure-Python Quant engine (`services/portfolio_quant.py`), **`hnswlib`** cosine HNSW index (`services/hnsw_index.py`, exact-cosine fallback), `networkx` (2-hop GraphDB), `pypdf` (`data/regulations/*.pdf` — HKMA, EBA, ESMA, SEC, FINRA), `mlxtend` / `pandas` (MarketBasketAnalysis Apriori), SQLite (WAL)

## Layer Separation
```mermaid
flowchart TB
  D["Exact Truth (Pure Python)<br/>portfolio_quant.py · guardrails.py · mkt_bskt_anlys_engine.py"]
  J["System One (Fast Typed Decisions)<br/>jev_tools.py · route_specialists_jev() · jev_audit.py"]
  A["A2A Orchestration (In-Process)<br/>graph.py · a2a.py · A2AHandoff artifacts"]
  G["System Two (Grounded Narrative)<br/>openrouter_client.py · advisory_chatbot"]
  D --> A
  J --> A
  A --> G
```

| Library / Module | Role in ApexWealth AI | File |
| :--- | :--- | :--- |
| **LangGraph** | Stateful cyclic graph, conditional routing, 2-pass Quant ↔ Compliance loop, 1-pass prose critic loop | [agent/graph.py](./agent/graph.py) |
| **LangSmith** | `@traceable` node spans + optional eval dataset sync (`--langsmith`) | [agent/graph.py](./agent/graph.py), [evals/run_evals.py](./evals/run_evals.py) |
| **Quant + JEV** | Drift/TLH/IPS enforcement + typed specialist routing with probability trace | [services/portfolio_quant.py](./services/portfolio_quant.py), [services/jev_audit.py](./services/jev_audit.py) |
| **OpenRouter Client** | Thin `openai` SDK wrapper (keeps RAM well under Render 512 MB limit) | [services/openrouter_client.py](./services/openrouter_client.py) |

## Dev Rule
* Keep `MOCK_MODE=true` in `.env` so unit tests and UI demos run deterministically with zero API cost.
