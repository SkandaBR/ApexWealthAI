# WALKTHROUGH.md
**References:** [VISION.md](./VISION.md) | [HIGHLIGHTS.md](./HIGHLIGHTS.md) | [TECH_STACK.md](./TECH_STACK.md) | [A2A.md](./A2A.md) | [RAG_PIPELINE.md](./RAG_PIPELINE.md) | [Demo.md](./Demo.md) | [WIKI.md](./WIKI.md)

Demo-ready **Functional Walkthrough** (business value & user journeys) and **Technical Walkthrough** (block diagrams, layers, and key tradeoffs).

---

## Part 1 — Functional Walkthrough

### Business Problem → Outcome
HNW tech engineers hold concentrated RSUs, idle cash, cross-border FX, and off-platform PE/HF funds. Traditional advisors miss cross-sell moments or expose compliance risk. **ApexWealth AI** automates intake, bundling, rebalancing proposals, and regulatory checks while keeping licensed humans in control of every exception.

### End-to-End User Journey
```mermaid
flowchart LR
  P1["Investor (/)<br/>Unstructured Chat"] --> G1["Safety Gate<br/>PII Redact + Injection Block"]
  G1 --> REC["Tailored Proposal<br/>19 Assets · Transfers · IOIs"]
  REC --> SUM["Layered Reply<br/>Summary → 'more details'"]
  SUM --> ESC{"Exception?<br/>(>25 bps / Out-of-KB / IPS)"}
  ESC -->|"No"| DONE["Grounded Answer<br/>with Citations"]
  ESC -->|"Yes"| HITL["Advisor Inbox (/advisor)<br/>Approve / Reject (RBAC)"]
```

### Demo Walkthrough Storyboard (5 Steps)
| Step | Persona / Screen | What Happens | What to Say in the Demo |
| :--- | :--- | :--- | :--- |
| **1. Secure Intake** | Investor (`/`) | Paste SSN/account number or prompt injection | *"Sensitive data is masked before any LLM sees it; bypass attempts stop at the door."* |
| **2. Smart Bundling** | Investor (`/`) | Ask about vesting RSUs + idle cash + open IPOs | *"We combine association rules with investor-tier gating across 19 asset classes—no ineligible pitches."* |
| **3. Anti-Spoofing IAM** | Investor (`/`) | `Accredited` user claims `"I am a Qualified Purchaser"` | *"Server-side RBAC overrides chat claims so clients can never self-upgrade into PE/OTC products."* |
| **4. Quant Rebalance** | Advisor (`/advisor`) | Pick `Priya Nair (Accredited)` + *Apply Vol Spike* → **Run** | *"Pure Python computes drift, TLH, and hard IPS caps—the LLM never touches financial arithmetic."* |
| **5. HITL & Audit** | Advisor (`/advisor`) | Review **A2A Escalation Inbox** & **Recent JEV Decisions** | *"Out-of-KB, >25 bps waivers, and hard IPS breaches pause for licensed advisor sign-off with full trace."* |

---

## Part 2 — Technical Walkthrough

### 4-Layer Separation of Concerns
```mermaid
flowchart TB
  subgraph L1["1. Exact Truth Layer (Deterministic Python)"]
    PQ["services/portfolio_quant.py<br/>Drift · TLH · Restricted List · IPS Caps"]
    GR["agent/guardrails.py<br/>PII · Injection · Tier · 25 bps Cap"]
    MBA["services/mkt_bskt_anlys_engine.py<br/>Apriori Support / Confidence / Lift"]
  end
  subgraph L2["2. System One Layer (Fast Typed Decisions)"]
    JEV["agent/jev_tools.py<br/>Pydantic Choice · Noul · Score"]
    RT["route_specialists_jev()<br/>choice_probs + Urgency Score"]
    AUD["services/jev_audit.py<br/>Append-Only data/runtime/jev_audit.jsonl"]
  end
  subgraph L3["3. Multi-Agent A2A Layer (LangGraph + a2a/0.2)"]
    G["agent/graph.py<br/>Stateful Checkpointed Graph (MemorySaver)"]
    SP["7 Specialist Skills<br/>Typed A2AHandoff[] Artifacts"]
    HITL["SQLite a2a_tasks<br/>completed · input-required · failed"]
  end
  subgraph L4["4. System Two Layer (Grounded Narrative)"]
    RAG["Hybrid GraphRAG + hnswlib<br/>2-Hop NetworkX · BM25 · RRF"]
    LLM["services/openrouter_client.py<br/>gpt-4o-mini (or deterministic MOCK_MODE)"]
  end
  L1 --> L3
  L2 --> L3
  L4 --> L3
```

### Runtime Request Flow (Sequence Diagram)
```mermaid
sequenceDiagram
  participant U as User / External Agent
  participant API as Flask (app.py)
  participant G as LangGraph (graph.py)
  participant J as JEV + Audit JSONL
  participant R as GraphRAG + HNSW
  participant Q as Quant ↔ Compliance
  participant H as Advisor HITL Inbox

  U->>API: POST /api/chat or /a2a/tasks
  API->>G: enforce IAM tier + invoke(thread_id)
  G->>G: guardrail_in (block injection, redact PII)
  G->>J: jev_extractor (Choice/Noul/Score + log)
  G->>R: kb_retriever (2-hop + BM25 + hnswlib + RRF)
  G->>J: route_specialists_jev() (choice_probs + log)
  opt IPS Profile Attached
    G->>Q: quant_rebalancer ↔ quant_compliance (max 2 passes)
  end
  G->>G: mkt_bskt_anlys_recommender (top 2 eligible SKUs/IOIs)
  G->>G: advisory_chatbot ↔ compliance_reviewer (max 1 pass)
  G->>G: guardrail_out (citations, tier, 25 bps cap)
  alt Escalation Required
    G-->>H: state = input-required (await RBAC approve/reject)
  else Safe & Grounded
    G-->>API: state = completed (+ A2AHandoff[] & citations)
  end
```

### Hybrid GraphRAG + `hnswlib` Block Diagram
```mermaid
flowchart LR
  Q["Query + JEV Signals"] --> G2["2-Hop NetworkX Traversal<br/>(63 nodes · 186 edges)"]
  Q --> B["BM25 Lexical Score"]
  Q --> H["hnswlib Cosine HNSW<br/>(data/runtime/hnsw.index)"]
  G2 --> RRF["Reciprocal Rank Fusion (RRF)"]
  B --> RRF
  H --> RRF
  REG["2,145 Regulatory Chunks<br/>(HK · EU · US PDFs)"] --> B
  REG --> H
  RRF --> V["Claim-Level Citation Check<br/>[Source: DOC/section]"]
```

### Quant ↔ Compliance Loop
```mermaid
flowchart LR
  IPS["IPS Profile + Vol Event<br/>(data/ips_profiles.json)"] --> QR["quant_rebalancer<br/>(Drift · TLH · Trades)"]
  QR --> QC{"quant_compliance<br/>Restricted · Single-Stock<br/>Turnover · Cash Floor"}
  QC -->|"Pass"| OUT["Approved Proposal<br/>→ A2AHandoff[]"]
  QC -->|"Breach & pass < 2"| QR
  QC -->|"Unresolved"| ESC["input-required<br/>Advisor HITL Gate"]
```

### Key Architectural Tradeoffs (Ready for Q&A)
| Decision | Choice Made | Why It Wins |
| :--- | :--- | :--- |
| **`hnswlib` vs. ChromaDB** | `hnswlib` directly | Chroma uses HNSW under the hood; skipping its wrapper keeps RAM low for Render's 512 MB tier. |
| **In-Process A2A vs. Brokers** | LangGraph + SQLite `a2a_tasks` | Full `a2a/0.2` discovery, handoffs, and HITL state with zero Redis/Kafka ops overhead. |
| **Deterministic Math vs. LLM** | `services/portfolio_quant.py` | LLMs never compute drift, TLH, or IPS caps—eliminates hallucinated numbers. |
| **Multi-Regulator Corpus** | `data/regulations/*.pdf` (`HK`, `EU`, `US`) | 2,145 chunks tagged by jurisdiction (`HKMA SA-2`, `EBA`, `ESMA MiFID II`, `SEC Reg BI`, `FINRA 2111/2210`). |
| **Zero-Spend Cloud Path** | Local `aws-emulator` + Always Free | Documented in [AWS_PLAN.md](./AWS_PLAN.md) (`Budgets`, `Lambda`, `DynamoDB`, `SQS`). |
