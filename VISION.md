# VISION.md
**Project:** ApexWealth AI — Multi-Asset Advisory & Portfolio Bundling Engine
**Domain:** US Asset & Wealth Management for High-Net-Worth (HNW) Tech Engineers (Firm-Agnostic)
**Goal:** Grow Assets Under Management (AUM), transaction flow, and advisory fee revenue by converting new engineering prospects (Engage) and driving cross-asset adoption and external asset transfers across existing client portfolios (More Orders).

## Supported Multi-Asset Shelf (19 Categories)
* **Public Markets & Cash:** Equities, Mutual Funds, Exchange-Traded Funds (ETFs), Fixed Income (Corporate Bond & Treasury), Foreign Exchange (Forex), and Cash Management (Treasury Money Market / CDs).
* **Derivatives & Yield Enhancement:** Listed Options, Over-the-Counter (OTC) Derivatives, and Structured Products.
* **Alternatives & Asset Consolidation:** Hedge Funds, Private Equity, Private Credit, and Venture Capital (New & Alt-Transfer).
* **Real Assets & Digital:** Real Estate (REITs), Commodities & Precious Metals, and Regulated Spot Digital Assets (BTC/ETH ETFs).
* **Tax & Estate Wrappers:** Donor-Advised Funds (DAFs), 529s, and Mega Backdoor Roth coordination.
* **Primary Markets:** Syndicate Indications of Interest (IOIs) across Equity Syndicates and Fixed Income Syndicates.

## Core AI Features
1. **Unstructured Wealth & Liquidity Parsing (`JEV`):** Converts raw client chats, portfolio statements, and liquidity notes into typed `Noul` (liquidity triggers, tax sensitivity, existing off-platform holdings, accredited/qualified purchaser status), `Choice` (risk profile & asset class eligibility), and `Score` (transfer/order propensity `0.0–1.0`).
2. **Cross-Asset Market Basket Analysis (`MarketBasketAnalysis + JEV`):** Combines historical multi-asset co-adoption patterns (e.g., *Concentrated Equity + Listed Options/OTC Hedging + Fixed Income*, *Private Equity Transfer + Structured Notes*, *Fixed Income Syndicate IOI + Forex Hedging*) with `JEV` intent scores to recommend relevant instruments, transfers, or active syndicate offerings.
3. **New Prospect "Engage" Concierge (`LangGraph + GPT-5o mini`):** Analytical, jargon-free conversational onboarding tailored to HNW engineers that identifies idle cash, concentrated positions, or external Hedge Fund/PE holdings eligible for seamless transfer and builds a multi-asset allocation proposal.
4. **Suitability & Compliance Guardrails (`LangSmith`):** Pre-flight PII/account redaction, strict SEC/FINRA & accreditation eligibility gates (e.g., blocking OTC derivatives, PE/Hedge Funds, or Syndicate IOIs for unverified investors; blocking performance guarantees or unauthorized fee waivers), and automated LangSmith trajectory + suitability evaluations.

## Implemented A2A Upgrades
Implemented on top of the existing `a2a/0.2` layer ([A2A.md](./A2A.md)) and LangGraph workflow (`agent/graph.py`), with zero extra daemons or frameworks:

| Upgrade | Status | Implementation |
| :--- | :--- | :--- |
| **JEV Supervisor A2A Router** | ✅ Done | `route_specialists_jev()` in `agent/a2a.py` returns typed `RoutingDecision` with `choice_probs`, `urgency_score`, and escalation flag. |
| **Append-Only JEV Audit Trail** | ✅ Done | `services/jev_audit.py` logs full probability distributions, confidence, input projection, and model version to `data/jev_audit.jsonl`. |
| **Deterministic Portfolio Quant Layer** | ✅ Done | `services/portfolio_quant.py` computes drift, concentration breaches, TLH lots, restricted-list checks, and rebalance proposals in pure Python. |
| **Iterative Quant ↔ Compliance Loop** | ✅ Done | `quant_rebalancer` ↔ `quant_compliance` nodes in `agent/graph.py` validate proposals (up to 2 passes) before HITL (`input-required`). |
| **Mock IPS Profiles & Market Events** | ✅ Done | `data/ips_profiles.json` (3 client profiles) + `data/market_events.json` (`evt-vol-spike-2027-01`). |
| **Typed A2A Handoff Artifacts** | ✅ Done | `A2AHandoff` in `agent/schemas.py` + `build_a2a_handoffs()` emit structured JSON handoffs (`handoffs`, `rebalance_proposal`, `jev_audit_ids`). |

## Cross-References
* Architecture & Stack: [TECH_STACK.md](./TECH_STACK.md)
* Functional Specs: [REQUIREMENTS.md](./REQUIREMENTS.md)
* A2A Protocol & Skills: [A2A.md](./A2A.md)
* Build Sequence: [PLAN.md](./PLAN.md)
* Deployment: [RENDER.md](./RENDER.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)
