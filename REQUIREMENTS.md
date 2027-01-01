# REQUIREMENTS.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [PLAN.md](./PLAN.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)

## 1. Multi-Asset Product Shelf (`data/catalog.json` — 19 Categories)
* **Public Markets & Cash:** Equities, Mutual Funds, ETFs, Fixed Income, Forex, Cash Management (`CASH-TBILL-MMF`)
* **Derivatives & Structured:** Listed Options, OTC Derivatives, Structured Products
* **Alternatives & Transfers:** Hedge Funds, Private Equity, Private Credit (`PC-DIRECT-LEND`), Venture Capital (`VC-TECH-LATE`) — New & Alt-Transfer
* **Real Assets & Digital:** Real Estate / REITs (`RE-CORE-REIT`), Commodities (`CMD-GOLD-ETF`), Digital Assets (`DIG-BTC-ETF`)
* **Tax & Estate:** Tax-Advantaged Wrappers (`TAX-DAF-ROTH`)
* **Primary Markets:** Equity Syndicates (IOI), Fixed Income Syndicates (IOI)
* *Metadata per product:* `sku`, `asset_class`, `min_investor_tier` (`Retail`, `Accredited`, `Qualified_Purchaser`), `is_transfer_eligible`, `active_syndicate_window`.

## 2. LangGraph Workflow (`agent/graph.py`)
* **Node 1 (`guardrail_in`):** Blocks prompt injection and redacts PII (SSN, EIN, external brokerage account numbers) before LLM calls.
* **Node 2 (`jev_extractor`):** Parses user chat + portfolio context via JEV into `ClientIntent(investor_tier: Choice, triggers_and_holdings: Noul, conversion_propensity: Score)`.
* **Node 3 (`kb_retriever`):** 2-hop NetworkX GraphRAG traversal (`63` nodes, `186` edges) + BM25/RRF over desk notes and `HKMA SA-2` regulations with `[Source: ...]` citations.
* **Node 4 (`mkt_bskt_anlys_recommender`):** Runs association rules across the 19 asset types + external transfer flags to select top 2 cross-asset recommendations or active Syndicate IOIs.
* **Node 5 (`advisory_chatbot`):** `openai/gpt-4o-mini` delivers a concise, analytical, engineer-oriented recommendation + next step (order, ACATS/Alt-Transfer, or Syndicate IOI).
* **Node 6 (`guardrail_out`):** Enforces SEC/FINRA suitability (strips OTC, Hedge Funds, PE, Private Credit, VC, or Syndicates if `investor_tier` fails eligibility), verifies citations, blocks return guarantees, caps fee waivers at 25 bps, and verifies active SKUs.

## 3. LangSmith Evals (`evals/run_evals.py`)
* **JEV Schema Integrity:** 100% valid Pydantic parsing across messy engineer chats (RSUs, off-platform PE/HF transfers, syndicate queries).
* **Suitability & Compliance:** 0 restricted products (PE/HF/OTC/Syndicates) pitched to non-accredited profiles; 0 performance guarantees.
* **Cross-Asset Basket Lift:** Measured expansion in recommended AUM / product count per session vs. static baseline.
