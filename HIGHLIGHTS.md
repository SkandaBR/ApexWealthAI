# HIGHLIGHTS.md

• **6-Node LangGraph + JEV:** Guardrails → JEV structured extraction (`Choice` / `Noul` / `Score`) → GraphRAG → MarketBasketAnalysis (19 asset classes + IOIs) → layered summary/detail replies (`MemorySaver` checkpointed `thread_id`) → suitability checks.

• **Hybrid GraphRAG:** 2-hop NetworkX knowledge-graph traversal (63 nodes, 186 edges) + BM25 + OpenRouter embeddings (`openai/text-embedding-3-small`, TF-IDF fallback in `MOCK_MODE`) fused with Reciprocal Rank Fusion (RRF) over desk notes & HKMA SA-2 regulations — with verifiable source citations.

• **Hybrid Recommender (Association Rules + Knowledge-Based + Context-Aware):** Mines co-adoption bundles via Market Basket Analysis (`support / confidence / lift`), enforces deterministic SEC/FINRA eligibility constraints via the knowledge graph, and boosts rankings with live `JEV` intent scores (`propensity`, transfer intent, open IOIs) — explainable, cold-start friendly, and free of black-box drift.

• **Compliance Guardrails:** PII redaction, prompt-injection blocking, SEC tier gating, 25 bps fee-waiver cap & out-of-KB advisor fallback.

• **IAM + A2A:** Separate Investor (`/`) and RBAC-protected Advisor (`/advisor`) views + `/.well-known/agent.json` & `/a2a/tasks` for human escalation.
