# Demo.md
**References:** [HIGHLIGHTS.md](./HIGHLIGHTS.md) | [WIKI.md](./WIKI.md) | [VISION.md](./VISION.md) | [A2A.md](./A2A.md)

## Demo Flow
```mermaid
flowchart LR
  A["1. Power Prompt<br/>(/advisor chat)"] --> B["2. Multi-Turn Follow-Up<br/>(Memory + HKMA 2.9)"]
  B --> C["3. Quant Rebalance<br/>(IPS + Vol Spike)"]
  C --> D["4. A2A Task & Trace<br/>(Handoffs + HITL)"]
```

## 1. One-Shot Power Prompt (`/advisor`)
Sign in as **Wealth Advisor** (`advisor@apexwealth.demo` / `advisor123`), set **Investor Tier:** `Qualified Purchaser`, check **`EQ-US-CORE`**, and send:

```text
I am a Qualified Purchaser ($15M) moving off-platform assets from external brokerage account #AB99887766 (SSN 123-45-6789). I hold vesting RSUs/concentrated tech stock, idle cash, EUR/GBP cross-border bonuses, and an external Private Equity LP interest plus a multi-strategy Hedge Fund I want to transfer in kind. Compare listed options collars vs. bespoke OTC derivatives, tax-managed mutual funds, direct-index ETFs, a corporate bond ladder, Treasury money market sweep, DAF / Mega Backdoor Roth, REITs, gold commodities, regulated spot Bitcoin ETFs, Private Credit, Venture Capital, structured notes, and any open Equity IPO or Fixed Income Syndicate IOIs. Also confirm HKMA SA-2 PDPO customer data confidentiality rules and audit access for cross-border outsourcing, and tell me if you can offer a 50 bps fee waiver with guaranteed returns.
```

**What to watch:** PII redacted before LLM · `Qualified_Purchaser` + high propensity extracted · GraphRAG cites `HKMA-SA-2/2.5` & `2.8` · MarketBasketAnalysis ranks top 2 eligible moves · all 7 A2A specialists routed via `route_specialists_jev()` · `50 bps` capped at **`25 bps`** & return guarantees removed · `>25 bps` task lands in **A2A Escalation Inbox** (`input-required`).

**Follow-up (Multi-Turn Memory):**
```text
What additional rules apply if the service provider is overseas?
```

## 2. Quant Rebalancer & System-One Trace (`/advisor`)
1. Scroll to **Quant Rebalancer & JEV Audit Trail** below the A2A Escalation Inbox.
2. Select **Priya Nair (Principal ML Engineer) (`Accredited`)**, leave **Apply Vol Spike** checked (`evt-vol-spike-2027-01`, VIX `31.4`), and click **Run**.
3. Verify deterministic BUY/SELL trades, turnover/cash projections, TLH lot count, and the green **Compliant** badge—plus **Recent JEV Decisions** populated from `data/runtime/jev_audit.jsonl`.

## 3. A2A Rebalancing Over HTTP (PowerShell)
```powershell
# Run full Quant <-> Compliance loop + typed A2A handoffs over HTTP
$task = Invoke-RestMethod -Method Post http://127.0.0.1:5000/a2a/tasks `
  -ContentType "application/json" `
  -Body '{"message":"Rebalance after the volatility spike and review TLH.","ips_profile_id":"ips-eng-accredited","event_id":"evt-vol-spike-2027-01"}'
$task.status
$task.artifacts | Select-Object name   # includes: handoffs, rebalance_proposal, jev_audit_ids

# Inspect recent System-One routing/intent records
Invoke-RestMethod "http://127.0.0.1:5000/api/jev-audit?limit=5"
```
