# REQUIREMENTS.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [PLAN.md](./PLAN.md)

## 1. Multi-Asset Shelf (`data/catalog.json` — 19 Categories)
* **Public & Cash:** Equities, Mutual Funds, ETFs, Fixed Income, Forex, Cash Management (`CASH-TBILL-MMF`)
* **Derivatives & Structured:** Listed Options, OTC Derivatives, Structured Products
* **Alternatives & Transfers:** Hedge Funds, Private Equity, Private Credit (`PC-DIRECT-LEND`), Venture Capital (`VC-TECH-LATE`)
* **Real Assets, Tax & Digital:** REITs (`RE-CORE-REIT`), Gold/Commodities (`CMD-GOLD-ETF`), Spot BTC/ETH ETFs (`DIG-BTC-ETF`), DAF/529/Mega Backdoor Roth (`TAX-DAF-ROTH`)
* **Primary Markets:** Equity & Fixed Income Syndicate IOIs
* *Metadata:* `sku`, `asset_class`, `min_investor_tier` (`Retail` | `Accredited` | `Qualified_Purchaser`), `is_transfer_eligible`, `active_syndicate_window`.

## 2. Stateful Workflow (`agent/graph.py`)
```mermaid
flowchart LR
  IN["guardrail_in"] --> JEV["jev_extractor"]
  JEV --> KB["kb_retriever<br/>(GraphRAG + JEV Router)"]
  KB -->|"IPS attached"| Q["quant_rebalancer"]
  Q <-->|"max 2 passes"| QC["quant_compliance"]
  QC --> MBA["mkt_bskt_anlys_recommender"]
  KB -->|"no IPS"| MBA
  MBA --> LLM["advisory_chatbot"]
  LLM <-->|"max 1 pass"| CR["compliance_reviewer"]
  CR --> OUT["guardrail_out"]
```

| Stage | Responsibility |
| :--- | :--- |
| **`guardrail_in`** | Blocks prompt injection and redacts SSN, EIN, and external account numbers before LLM calls. |
| **`jev_extractor`** | Parses chat into typed `ClientIntent(Choice, Noul, Score)` and logs to `data/jev_audit.jsonl`. |
| **`kb_retriever`** | 2-hop NetworkX GraphRAG + BM25/RRF (`HKMA SA-2` + desk notes); `route_specialists_jev()` selects from 7 A2A skills with `choice_probs`. |
| **`quant_rebalancer` ↔ `quant_compliance`** | Computes drift, concentration, TLH, and trades from `data/ips_profiles.json` + `data/market_events.json`; enforces restricted list, single-stock cap, turnover, and cash floor. |
| **`mkt_bskt_anlys_recommender`** | Ranks top 2 eligible cross-asset moves, transfers, or active Syndicate IOIs. |
| **`advisory_chatbot` ↔ `compliance_reviewer`** | Grounded `openai/gpt-4o-mini` reply (summary → detail) with 1-pass citation/guarantee/fee-cap critique. |
| **`guardrail_out`** | Final SEC/FINRA tier gate, citation check, **25 bps** fee-waiver cap, and HITL escalation (`input-required`). |

## 3. Verification & Evals (`pytest`, `evals/run_evals.py`)
* **JEV Schema & Routing Trace:** 100% valid Pydantic parsing, full `choice_probs` logged per routing decision.
* **Quant & Hard IPS Gates:** Exact drift/TLH math, zero restricted-list or cap violations passed without escalation.
* **Suitability & Security:** 0 ineligible products pitched, 0 PII leaks, 0 return guarantees, 0 ungrounded citations.
* **Basket Lift:** Measured expansion in recommended AUM / product count vs. static baseline.
