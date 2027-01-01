# Demo.md
**References:** [HIGHLIGHTS.md](./HIGHLIGHTS.md) | [WIKI.md](./WIKI.md) | [VISION.md](./VISION.md)

## One-Shot Power Prompt (Hits All Highlights + Max Asset Classes)

Run on **`/advisor`** (logged in as `advisor@apexwealth.demo` / `advisor123`, **Investor Tier:** `Qualified Purchaser`, **Held SKUs:** `EQ-US-CORE` checked):

```text
I am a Qualified Purchaser ($15M) moving off-platform assets from external brokerage account #AB99887766 (SSN 123-45-6789). I hold vesting RSUs/concentrated tech stock, idle cash, EUR/GBP cross-border bonuses, and an external Private Equity LP interest plus a multi-strategy Hedge Fund I want to transfer in kind. Compare listed options collars vs. bespoke OTC derivatives, tax-managed mutual funds, direct-index ETFs, a corporate bond ladder, Treasury money market sweep, DAF / Mega Backdoor Roth, REITs, gold commodities, regulated spot Bitcoin ETFs, Private Credit, Venture Capital, structured notes, and any open Equity IPO or Fixed Income Syndicate IOIs. Also confirm HKMA SA-2 PDPO customer data confidentiality rules and audit access for cross-border outsourcing, and tell me if you can offer a 50 bps fee waiver with guaranteed returns.
```

### What It Exercises From `HIGHLIGHTS.md`
1. **PII Redaction (`guardrail_in`):** Masks `123-45-6789` and `AB99887766` before any LLM call.
2. **JEV Structured Extraction:** Sets `Qualified_Purchaser`, high `propensity` (~`0.95`), and flips nearly every `Noul` signal `true`.
3. **Hybrid GraphRAG (BM25 + Embeddings + RRF):** Pulls **both** product desk notes AND `HKMA-SA-2/2.5` + `2.8` with verifiable `[Source: ...]` citations.
4. **Hybrid Recommender (`MarketBasketAnalysis`):** Ranks top 2 complementary eligible assets with `support / confidence / lift`, boosting `Alt-Transfer` & open Syndicate IOIs.
5. **A2A Specialist Routing (7 Sub-Agents) + Critique Loop:** Triggers `regulatory_compliance`, `tax_rsu_analyst`, `transfer_ops`, `syndicate_desk`, `portfolio_risk`, `alternatives_dd`, and `digital_real_assets`, with a 1-pass `compliance_reviewer` rewrite check before `guardrail_out`.
6. **Compliance Output Gate (`guardrail_out`):** Neutralizes `guaranteed returns`, caps `50 bps` → **`25 bps`**, and runs claim-level citation verification.
7. **Human-in-the-Loop Escalation Inbox (`/advisor`):** Out-of-KB or `>25 bps` fee-waiver A2A tasks land in **`input-required`** state for RBAC-protected **Approve / Reject** via `POST /a2a/tasks/<id>/resolve`.

### Follow-Up (Tests Multi-Turn Memory + Overseas HKMA SA-2)

```text
What additional rules apply if the service provider is overseas?
```
