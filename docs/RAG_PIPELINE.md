# RAG_PIPELINE.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [PLAN.md](./PLAN.md) | [RENDER.md](./RENDER.md)

## Purpose
Ground all HNW investor conversations in a verifiable multi-asset knowledge base using a lightweight **GraphRAG (GraphDB + Semantic Retrieval)** pipeline so the chatbot cites exact product rules, tax/liquidity mechanics, transfer workflows, and active syndicate terms without hallucinating.

## Architecture (Render 512 MB RAM Safe)
1. **GraphDB Layer (`services/graph_kb.py`):**
   * Use **NetworkX (`nx.DiGraph`)** serialized to `data/wealth_graph.json` (zero external DB daemon needed; <15 MB RAM footprint).
   * **Nodes:** `AssetClass` (all 12 shelf items), `InvestorTier` (`Retail`, `Accredited`, `Qualified_Purchaser`), `LifeTrigger` (`IPO_Lockup_Expiry`, `RSU_Vest`, `Concentrated_Stock`, `Idle_Cash`, `External_PE_HF_Holdings`), `ProductSKU`, and `SyndicateDeal`.
   * **Edges:** `ELIGIBLE_FOR`, `HEDGES_AGAINST`, `COMMONLY_BUNDLED_WITH`, `TRANSFERABLE_VIA` (ACATS / LP Assignment), and `OPEN_SYNDICATE_WINDOW`.
2. **Hybrid Retrieval (`services/rag_retriever.py`):**
   * **Step 1 (Entity & Intent Anchor):** Take `JEV` extracted entities (`Noul` triggers, `Choice` investor tier) + user query.
   * **Step 2 (2-Hop Graph Traversal):** Traverse `wealth_graph.json` from matched `LifeTrigger` and `InvestorTier` nodes to retrieve eligible `ProductSKU`s, `HEDGES_AGAINST` pairs, and `TRANSFERABLE_VIA` paths.
   * **Step 3 (Vector/Lexical Grounding):** Rank retrieved knowledge chunks (term sheets, SEC Reg BI, FINRA 2111/2210, EBA Outsourcing, ESMA MiFID II Suitability, `HKMA SA-2`, transfer steps, syndicate IOIs) using **BM25 + Reciprocal Rank Fusion (RRF)** paired with OpenRouter embeddings (`openai/text-embedding-3-small`), **`hnswlib` cosine HNSW** (`services/hnsw_index.py`, persisted in `data/runtime/hnsw.index`, exact-cosine fallback), or TF-IDF fallback in `MOCK_MODE`.
   * **Step 4 (Multi-Turn Memory, Layered Replies & Verification):** Persists session state via LangGraph `MemorySaver` (`thread_id`) so replies default to a concise **summary** (<120 words) and expand to a **detailed** breakdown on *"more details"* without re-running retrieval; verifies `[Source: ...]` citations in `guardrail_out` (`verify_citations`); and routes specialist sub-agents (`regulatory_compliance`, `tax_rsu_analyst`, `transfer_ops`, `syndicate_desk`) exposed via A2A (`/.well-known/agent.json`, `/a2a/tasks`).
3. **LangGraph Integration (`agent/graph.py`):**
   * Insert `kb_retriever` node between `jev_extractor` and `mkt_bskt_anlys_recommender` so both `mkt_bskt_anlys_recommender` and `advisory_chatbot` receive grounded `retrieved_context` with `[Source: SKU/DocID]` citations.

## Two-Phase Operating Modes (Index vs. Real-Time Query)
| Mode | Command / Entry | What It Does | Visibility Output |
| :--- | :--- | :--- | :--- |
| **Index Mode** *(offline / auto-seed)* | `python -m services.pdf_ingest` & `python -m scripts.reindex_rag` | Extracts `HKMA SA-2` (`data/regulatory_chunks.json`) + multi-regulator PDFs (`HK`, `EU`, `US` → `data/multi_regulatory_chunks.json`), builds `data/wealth_graph.json`, caches embeddings in `data/runtime/embeddings_cache.json`, and persists `data/runtime/hnsw.index`. | `regulatory_chunks`, `graph_nodes`, `graph_edges`, `embed_cache_hits`, `newly_embedded` |
| **Real-Time Query Mode** *(per chat turn)* | `GraphRAGRetriever.retrieve()` | Loads `wealth_graph.json` once into RAM; embeds **only the 1 live query** + any cache misses; runs 2-hop tier-gated traversal → **BM25 + RRF** → citation check. | `retrieval_method`, `index_mode`, `embedding_cache_hits/misses`, `retrieval_latency_ms` (shown live in `/advisor` card badge) |

## Proactive Conversation Triggers (Engage & Grounded Exploration)
Instruct `advisory_chatbot` (`gpt-5o-mini`) to detect curiosity or portfolio gaps and proactively invite grounded exploration using knowledge-base prompts such as:
* **Liquidity / RSU Trigger:** *"Would you like to walk through how an OTC zero-cost collar or listed options overlay compares against a 10b5-1 diversification schedule in our product desk notes?"*
* **Off-Platform Alternatives Trigger:** *"We support in-kind Hedge Fund transfers and secondary/custodial Private Equity LP transfers—want to check eligibility and transfer timelines for your existing funds?"*
* **Yield / Primary Market Trigger:** *"There is an active Fixed Income / Equity Syndicate window open for Qualified Purchasers—would you like me to pull the indicative terms and minimum allocation rules from our syndicate desk?"*
* **Cross-Asset Hedging Trigger:** *"If you hold international equity or multi-currency exposure, I can pull our Forex forward hedging and Structured Note downside-protection specs to compare."*

## Guardrails & Evals (`evals/run_evals.py`)
* **Strict Grounding:** Every product term, minimum investment, lockup period, or syndicate window quoted by `advisory_chatbot` must trace back to a retrieved GraphDB node or KB chunk.
* **Fallback Rule:** If a query falls outside `data/wealth_graph.json`, explicitly state that desk terms are unavailable and offer to connect a licensed advisor.

## RAGAS Optimization Status (Implemented)
1. **Multi-regulator `jurisdiction` retrieval (`services/rag_retriever.py`):** `detect_jurisdiction()` + `retrieve_regulations()` search `data/multi_regulatory_chunks.json` with `HK`/`EU`/`US` pre-filtering (`BM25 + TF-IDF RRF`) while keeping `wealth_graph.json` lightweight.
2. **Boilerplate cleaning & deduplication (`services/pdf_ingest.py`):** `_is_boilerplate_or_toc()`, paragraph/sentence-boundary splitting, and normalized SHA-256 deduplication across all 6 canonical PDFs.
3. **12-question golden RAGAS-proxy eval set (`evals/run_evals.py --ragas`):** `evaluate_ragas_golden()` scores **Context Recall, Context Precision, Answer Relevancy, and Faithfulness** across `HK`, `EU`, and `US`.
