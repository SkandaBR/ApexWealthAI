# A2A.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [PLAN.md](./PLAN.md) | [RENDER.md](./RENDER.md) | [WIKI.md](./WIKI.md) | [Demo.md](./Demo.md)

In-process **Agent-to-Agent (`a2a/0.2`)** protocol layer (`agent/a2a.py`, `app.py`) enabling external agents and the Advisor Workbench to discover specialist skills, run compliance-gated rebalancing tasks, and escalate exceptions to a human advisor.

## Unified Flow
```mermaid
flowchart LR
  EXT["External Agent / Advisor UI"] --> CARD["GET /.well-known/agent.json"]
  EXT --> POST["POST /a2a/tasks<br/>(+ optional ips_profile_id, event_id)"]
  POST --> JEV["route_specialists_jev()<br/>choice_probs + JSONL trace"]
  JEV --> S["7 Specialist Skills<br/>→ typed A2AHandoff[]"]
  S --> Q["Quant ↔ Compliance Loop<br/>(max 2 passes)"]
  Q --> CR["Prose compliance_reviewer<br/>(1-pass rewrite)"]
  CR --> DB["SQLite: a2a_tasks"]
  DB --> ST["completed · input-required · failed"]
  ST --> RES["POST /a2a/tasks/&lt;id&gt;/resolve<br/>(advisor/compliance RBAC)"]
```

## Specialist Sub-Agents (`agent/a2a.py`)
| Skill ID | Scope | Key Tags |
| :--- | :--- | :--- |
| `regulatory_compliance` | HKMA SA-2 outsourcing, PDPO confidentiality, Seventh Schedule, SEC/FINRA suitability, 25 bps fee cap | `hkma`, `sa-2`, `pdpo`, `compliance` |
| `tax_rsu_analyst` | RSU/ISO vesting, collars, TLH loss-lot review (30-day wash-sale), 10b5-1 schedules | `rsu`, `tax`, `tlh`, `collar` |
| `transfer_ops` | ACATS (3–5 business days) & Alt-Transfer GP/LP consent checklists (15–45 business days) | `acats`, `alt-transfer`, `pe`, `hf` |
| `syndicate_desk` | Open Equity / Fixed Income Syndicate IOI windows, minimums, and advisor escalations | `ipo`, `syndicate`, `ioi` |
| `portfolio_risk` | Single-stock concentration, drift breaches, volatility shocks, and hedging overlays | `risk`, `drift`, `otc`, `fx` |
| `alternatives_dd` | PE/VC/Private Credit/HF lockups, J-curve drag, capital calls, and liquidity gates | `pe`, `vc`, `private-credit`, `lockup` |
| `digital_real_assets` | Inflation-linked REITs, gold/commodities, and Accredited+ regulated spot BTC/ETH ETFs | `reit`, `gold`, `btc`, `eth` |

## HTTP Endpoints (`app.py`)
| Endpoint | Purpose |
| :--- | :--- |
| `GET /.well-known/agent.json` | Publishes the `a2a/0.2` AgentCard (`capabilities`, 7 skills) |
| `POST /a2a/tasks` | Runs the LangGraph pipeline (accepts optional `ips_profile_id`/`event_id`, enforces IAM tier check) & persists task |
| `GET /a2a/tasks` · `GET /a2a/tasks/<id>` | Lists recent tasks or fetches one task's status, artifacts, and guardrail events |
| `POST /a2a/tasks/<id>/resolve` | RBAC (`advisor`/`compliance`/`admin`) approves (`→ completed`) or rejects (`→ failed`) `input-required` escalations |
| `GET /api/ips-profiles` · `GET /api/market-events` | Mock client IPS profiles (`data/ips_profiles.json`) and market volatility shocks (`data/market_events.json`) |
| `POST /api/rebalance` | Deterministic drift/TLH/trade proposal + hard IPS compliance check (`services/portfolio_quant.py`) |
| `GET /api/jev-audit` | Recent `System One` routing/intent records from `data/runtime/jev_audit.jsonl` (`services/jev_audit.py`) |

## Task Lifecycle & Artifacts
| State | Trigger |
| :--- | :--- |
| `completed` | Grounded response + specialist handoffs passed all hard gates |
| `input-required` | Out-of-KB fallback, fee waiver `> 25 bps`, or unresolved hard IPS/restricted-list breach |
| `failed` | Blocked by `guardrail_in` (prompt injection or bypass attempt) |

**Standard Artifacts:** `advisory_response`, `citations`, `specialist_notes`, `recommendations`.  
**Added when IPS/Event attached:** `handoffs` (`A2AHandoff[]`: `from_agent`, `to_agent`, `payload`, `confidence`, `needs_escalation`), `rebalance_proposal`, and `jev_audit_ids`.

## Scope Note (Render 512 MB Friendly)
* Routing, handoffs, quant math, and JSONL tracing run in-process with zero extra daemons or message brokers. `streaming` and `pushNotifications` remain `false`.
