# HIGHLIGHTS.md

• **6-Node LangGraph + JEV:** Guardrails → JEV structured extraction (`Choice` / `Noul` / `Score`) → GraphRAG → MarketBasketAnalysis (19 asset classes + IOIs) → layered summary/detail replies (`MemorySaver` checkpointed `thread_id`) → suitability checks.

• **Hybrid GraphRAG (Pre-Indexed Cache + Telemetry):** 2-hop NetworkX traversal (63 nodes, 186 edges) + BM25 + hash-keyed cached OpenRouter embeddings (`openai/text-embedding-3-small`, `data/embeddings_cache.json`, TF-IDF fallback in `MOCK_MODE`) fused with RRF over desk notes & HKMA SA-2 — with live cache hit/miss & latency visibility in `/advisor` and offline `python -m scripts.reindex_rag`.

• **Hybrid Recommender (Association Rules + Knowledge-Based + Context-Aware):** Mines co-adoption bundles via Market Basket Analysis (`support / confidence / lift`), enforces deterministic SEC/FINRA eligibility constraints via the knowledge graph, and boosts rankings with live `JEV` intent scores (`propensity`, transfer intent, open IOIs) — explainable, cold-start friendly, and free of black-box drift.

• **Compliance Guardrails:** PII redaction, prompt-injection blocking, SEC tier gating, 25 bps fee-waiver cap & out-of-KB advisor fallback.

• **IAM + A2A (7 Specialists + Critique Loop):** Separate Investor (`/`) and RBAC-protected Advisor (`/advisor`) views with **A2A Escalation Inbox**, `/.well-known/agent.json`, `/a2a/tasks` (+ RBAC `/resolve`), and a 1-pass `compliance_reviewer` critique loop.
