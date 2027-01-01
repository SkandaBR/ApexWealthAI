# A2A.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [REQUIREMENTS.md](./REQUIREMENTS.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [PLAN.md](./PLAN.md) | [RENDER.md](./RENDER.md) | [WIKI.md](./WIKI.md)

Lightweight **Agent-to-Agent (`a2a/0.2`)** protocol layer (`agent/a2a.py`, wired in `app.py`) enabling external apps/agents to discover ApexWealth AI's specialist skills, run structured tasks, and escalate exceptions to a human advisor.

## Flow
```mermaid
flowchart LR
  EXT["External Agent / CRM"] --> CARD["GET /.well-known/agent.json<br/>AgentCard (a2a/0.2)"]
  EXT --> POST["POST /a2a/tasks"]
  POST --> G["LangGraph + GraphRAG"]
  G --> R["route_specialists()"]
  R --> S1["regulatory_compliance"]
  R --> S2["tax_rsu_analyst"]
  R --> S3["transfer_ops"]
  R --> S4["syndicate_desk"]
  R --> S5["portfolio_risk"]
  R --> S6["alternatives_dd"]
  R --> S7["digital_real_assets"]
  G --> CR["compliance_reviewer<br/>1-pass critique loop"]
  G --> DB["SQLite: a2a_tasks"]
  DB --> ST["completed · input-required · failed"]
  ST --> RES["POST /a2a/tasks/&lt;id&gt;/resolve<br/>(advisor/compliance RBAC)"]
```

## Specialist Sub-Agents (`agent/a2a.py`)
| Skill ID | Scope | Key Tags |
| :--- | :--- | :--- |
| `regulatory_compliance` | HKMA SA-2 outsourcing, PDPO confidentiality, Seventh Schedule accountability, overseas outsourcing, SEC/FINRA tier suitability, 25 bps fee cap | `hkma`, `sa-2`, `pdpo`, `compliance`, `audit` |
| `tax_rsu_analyst` | RSU/ISO vesting, concentrated stock collars, direct-index tax-loss harvesting, 10b5-1 schedules | `rsu`, `tax`, `collar`, `etf` |
| `transfer_ops` | ACATS (3–5 business days) and Alt-Transfer GP/LP consent checklists (15–45 business days) | `acats`, `alt-transfer`, `pe`, `hedge-fund` |
| `syndicate_desk` | Open Equity / Fixed Income Syndicate IOI windows, minimums, and human-advisor escalations | `ipo`, `syndicate`, `ioi`, `escalation` |
| `portfolio_risk` | Single-stock concentration, correlation, currency risk, and downside-hedging overlays | `risk`, `collar`, `otc`, `fx`, `hedging` |
| `alternatives_dd` | Due diligence on PE/VC/Private Credit/HF lockups, J-curve drag, capital calls, and liquidity gates | `pe`, `vc`, `private-credit`, `hedge-fund`, `lockup` |
| `digital_real_assets` | Inflation-linked REITs, gold/commodities hedges, and Accredited+ regulated spot BTC/ETH ETFs | `reit`, `gold`, `commodities`, `crypto`, `btc` |

## HTTP Endpoints (`app.py`)
| Endpoint | Purpose |
| :--- | :--- |
| `GET /.well-known/agent.json` | Publishes the `a2a/0.2` AgentCard (`capabilities`, input/output modes, 7 skills) |
| `POST /a2a/tasks` | Executes a turn via the LangGraph pipeline (enforces IAM tier check for signed-in investors) and persists the task in SQLite `a2a_tasks` |
| `GET /a2a/tasks` | Lists the 20 most recent A2A tasks |
| `GET /a2a/tasks/<task_id>` | Fetches a persisted task's status, artifacts, and guardrail events |
| `POST /a2a/tasks/<task_id>/resolve` | RBAC (`advisor`/`compliance`/`admin`) approves (`→ completed`) or rejects (`→ failed`) an `input-required` escalation |

## Task Lifecycle States
| State | Trigger |
| :--- | :--- |
| `completed` | Grounded response produced with specialist notes and citations |
| `input-required` | Escalated to human advisor queue (out-of-KB fallback or fee-waiver request > `25 bps`, e.g. `30–60 bps`) |
| `failed` | Blocked by `guardrail_in` (prompt injection or compliance bypass attempt) |

## Task Artifacts
Each stored task returns `artifacts`: `advisory_response`, `citations`, `specialist_notes`, and `recommendations`, alongside `specialists_invoked` and `guardrail_events`.

## Scope Note (Render 512 MB Friendly)
* Specialist routing (`route_specialists` + `run_specialist_notes`) runs in-process with zero extra daemons or message brokers.
* `capabilities.streaming` and `pushNotifications` are currently `false`.
