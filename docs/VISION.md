# VISION.md
**References:** [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [PLAN.md](./PLAN.md) | [HIGHLIGHTS.md](./HIGHLIGHTS.md) | [Demo.md](./Demo.md)

**ApexWealth AI** is a compliance-first, multi-agent wealth advisory and portfolio rebalancing engine for US High-Net-Worth (HNW) tech engineers. It combines **System One** fast typed decisions (`JEV`), **deterministic exact math** (drift, TLH, IPS limits), **Agent-to-Agent (`a2a/0.2`)** specialist collaboration, and **System Two** grounded narrative synthesis.

## Unified Architecture
```mermaid
flowchart LR
  U["Engineer / External Agent"] --> GI["guardrail_in<br/>(PII + Injection)"]
  GI --> JEV["JEV System One<br/>(Intent + Router + JSONL Trace)"]
  JEV --> KB["GraphRAG + 7 A2A Specialists<br/>(HKMA SA-2 + Desk Notes)"]
  KB --> Q["Quant Rebalancer<br/>(Drift / TLH / Restricted List)"]
  Q <-->|"up to 2 passes"| QC["Hard IPS Compliance Gate"]
  QC --> MBA["MarketBasketAnalysis<br/>(19 Asset Classes + IOIs)"]
  MBA --> LLM["Advisory Copilot (System Two)"]
  LLM --> GO["guardrail_out + HITL Gate"]
```

## Multi-Asset Shelf (19 Categories)
* **Public Markets & Cash:** Equities, Mutual Funds, ETFs, Fixed Income, Forex, Cash Management (`CASH-TBILL-MMF`).
* **Derivatives & Yield Enhancement:** Listed Options, OTC Derivatives, Structured Products.
* **Alternatives & Consolidation:** Hedge Funds, Private Equity, Private Credit, Venture Capital (New & Alt-Transfer).
* **Real Assets & Digital:** REITs, Commodities & Metals, Regulated Spot BTC/ETH ETFs.
* **Tax & Estate Wrappers:** DAFs, 529s, Mega Backdoor Roth coordination.
* **Primary Markets:** Equity & Fixed Income Syndicate IOIs.

## Core Capabilities
1. **System One Decisions (`JEV`):** Converts unstructured chats into strict Pydantic `Choice`, `Noul`, and `Score` fields, routes A2A specialists with probability distributions (`choice_probs`), and records every decision in an immutable JSONL trace (`data/runtime/jev_audit.jsonl`).
2. **Deterministic Portfolio Quant:** Pure-Python drift, single-stock concentration, tax-loss harvesting (TLH), restricted-list, turnover, and cash-floor math (`services/portfolio_quant.py`) backed by client IPS profiles (`data/ips_profiles.json`) and market volatility events (`data/market_events.json`).
3. **Cross-Asset Recommendations:** Hybrid MarketBasketAnalysis + knowledge-graph eligibility + JEV propensity boosts across transfers and open Syndicate IOIs.
4. **Compliance-First A2A & HITL:** 7 specialist sub-agents emit typed `A2AHandoff` artifacts; iterative Quant ↔ Compliance validation and `>25 bps` / out-of-KB exceptions escalate cleanly to the RBAC Advisor Inbox (`input-required`).
