# TECH_STACK.md
**References:** [VISION.md](./VISION.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [PLAN.md](./PLAN.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

## Stack
* **Runtime:** Python 3.14, Flask (REST API + lightweight Jinja/HTMX advisor & client portal)
* **Orchestration:** LangChain, LangGraph (stateful cyclic agent graph)
* **Observability & Evals:** LangSmith (tracing, datasets, custom evaluators)
* **Models (via OpenRouter API):**
  * `openai/gpt-5o-mini`: Quant-friendly HNW engineer concierge, multi-asset pitch, syndicate IOI capture
  * `typesafe/jev` (or OpenAI-compatible JEV endpoint): Unstructured chat/notes -> strict Pydantic (`Choice`, `Noul`, `Score`)
* **Data/ML:** `mlxtend` / `pandas` (Market Basket Apriori/FP-Growth on US HNW multi-asset product co-adoption), SQLite

## Antigravity Agent Rules (Quota Saver)
* Read ONLY tagged `.md` files. Never run repo-wide scans.
* Maintain `MOCK_MODE=true` in `.env` so unit tests and UI demos run without burning OpenRouter credits.
