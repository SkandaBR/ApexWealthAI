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

## Cross-References
* Architecture & Stack: [TECH_STACK.md](./TECH_STACK.md)
* Functional Specs: [REQUIREMENTS.md](./REQUIREMENTS.md)
* Build Sequence: [PLAN.md](./PLAN.md)
* Deployment: [RENDER.md](./RENDER.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md)
