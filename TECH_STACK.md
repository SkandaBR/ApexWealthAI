# TECH_STACK.md
**References:** [VISION.md](./VISION.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [PLAN.md](./PLAN.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

## Stack
* **Runtime:** Python 3.14, Flask (REST API + lightweight Jinja/HTMX advisor & client portal)
* **Orchestration:** LangChain, LangGraph (stateful cyclic agent graph)
* **Observability & Evals:** LangSmith (tracing, datasets, custom evaluators)
* **Models (via OpenRouter API):**
  * `openai/gpt-4o-mini`: Concierge chat, layered summaries/details, and `JEV` structured extraction (validated strictly by Pydantic `Choice`, `Noul`, `Score`)
  * `openai/text-embedding-3-small`: Dense embeddings for Hybrid GraphRAG (cached by SHA-256 hash in `data/embeddings_cache.json`; TF-IDF fallback in `MOCK_MODE`)
* **Data/ML:** `networkx` (2-hop GraphDB), `pypdf` (`HKMA regulation.pdf`), `mlxtend` / `pandas` (MarketBasketAnalysis Apriori), SQLite (WAL)

## LangChain vs. LangGraph vs. LangSmith Usage
| Library | Role in ApexWealth AI | Where Used |
| :--- | :--- | :--- |
| **LangGraph** *(Core)* | Stateful cyclic agent graph, conditional routing, 1-pass `compliance_reviewer` rewrite loop, and `MemorySaver` checkpointed `thread_id` state for layered summary → detailed replies | [agent/graph.py](./agent/graph.py) |
| **LangSmith** *(Active)* | `@traceable` span tracing on every node (streams to `https://aws.api.smith.langchain.com`) + optional dataset sync in evals (`--langsmith`) | [agent/graph.py](./agent/graph.py), [evals/run_evals.py](./evals/run_evals.py) |
| **LangChain** *(Dependency only)* | Installed via `requirements.txt` for ecosystem compatibility; LLM & embedding calls go through the thin `openai` SDK client targeting OpenRouter directly to keep RAM low on Render 512 MB | [services/openrouter_client.py](./services/openrouter_client.py) |

## Antigravity Agent Rules (Quota Saver)
* Read ONLY tagged `.md` files. Never run repo-wide scans.
* Maintain `MOCK_MODE=true` in `.env` so unit tests and UI demos run without burning OpenRouter credits.
