# AWS_PLAN.md
**References:** [VISION.md](./VISION.md) | [TECH_STACK.md](./TECH_STACK.md) | [A2A.md](./A2A.md) | [RENDER.md](./RENDER.md) | [WIKI.md](./WIKI.md)

Zero-spend-first roadmap to integrate AWS with **ApexWealth AI** using an **existing/older AWS account** (assuming no 6/12-month new-account trial).

## Architecture Progression ($0 → Optional Cloud)
```mermaid
flowchart LR
  L["Phase 0: Local ($0)<br/>AWS Emulator (Docker)<br/>boto3 → 127.0.0.1:9297"] --> AF["Phase 1: Always Free ($0)<br/>Budgets · Lambda · DynamoDB<br/>SQS · CloudWatch · Cognito"]
  AF --> OPT["Phase 2: Optional Paid<br/>S3 (audit/PDF) · Bedrock<br/>(strictly behind feature flags)"]
```

## 1. Max You Can Do at $0 (Older Account — No Trial)

### A. Real AWS — Always Free (Never Expires)
| Service | Always Free Allowance | ApexWealth AI Fit |
| :--- | :--- | :--- |
| **AWS Budgets** | First **2 budgets** free | Mandatory **\$0.01 alert** before creating any resource |
| **AWS Lambda** | 1M requests + 400k GB-sec/mo | Serverless Quant rebalance (`portfolio_quant.py`) & A2A webhook via Function URL |
| **Amazon DynamoDB** | 25 GB storage + 25 WCU / 25 RCU | Replace SQLite `a2a_tasks` & append-only JEV audit trail (persistent across restarts) |
| **Amazon SQS** | 1M requests/mo | Async queue for `input-required` HITL advisor escalations |
| **Amazon SNS** | 1M publishes/mo | Email/alert fan-out when an IPS breach escalates |
| **Amazon CloudWatch** | 5 GB logs · 10 metrics · 10 alarms | Operational logs & latency/error alarms alongside LangSmith |
| **Amazon Cognito** | Free tier MAUs (verify current tier cap) | Replace demo password auth (`services/iam.py`) with JWT + RBAC groups |

### B. Avoid on an Old Account (Not Always Free — Costs Money Immediately)
* **Amazon S3**, **API Gateway**, **EC2 / RDS / Aurora**, **NAT Gateway**, **OpenSearch**, and **Amazon Bedrock** (pay-per-token). Keep Flask hosted on **Render free tier** ([RENDER.md](./RENDER.md)) and keep `MOCK_MODE=true` / OpenRouter free models until you intentionally budget spend.

### C. Local AWS Emulator ($0, Zero Bill Risk)
* Use **`aws-emulator`** in Docker on Windows (`127.0.0.1:9297`) to test real `boto3` code (DynamoDB, SQS, S3, Secrets Manager, IAM) with **zero real AWS credentials** and **$0 cost** before enabling any live AWS resource.

## 2. Implementation Phases (Behind Env Feature Flags)
1. **Phase 0 — Adapter & Safety First:** Add `STORAGE_BACKEND=sqlite|dynamodb`, `AUDIT_BACKEND=jsonl|dynamodb`, and `AWS_EMULATOR` toggle (`boto3` clients configured cleanly with optional `endpoint_url`). Default stays `sqlite` + `jsonl` so Render 512 MB and `pytest` keep working at \$0.
2. **Phase 1 — Always Free Cloud Persistence:** Create an AWS Budget (\$0.01 threshold) → provision **DynamoDB** tables (`a2a_tasks`, `jev_audit`) + **SQS** escalation queue + **CloudWatch** log group + optional **Lambda Function URL** running `services/portfolio_quant.py` deterministically.
3. **Phase 2 — Optional Paid Upgrades (Only When Needed):** Move `data/regulations/HKMA regulation.pdf` and immutable audit exports to **S3** (with versioning + lifecycle rules), and swap `openrouter_client.py` to **Amazon Bedrock** Converse API behind `LLM_PROVIDER=openrouter|bedrock`.

## Cost Guardrails Checklist
* Set **2 AWS Budgets** (`$0.01` actual & `$1.00` forecasted) to email your Gmail.
* Never create a **NAT Gateway**, **RDS instance**, or **always-on EC2** for an MVP.
* Keep `USE_AWS=false` by default in `.env` and CI; test all `boto3` code against **AWS Emulator** or mocked clients first.
