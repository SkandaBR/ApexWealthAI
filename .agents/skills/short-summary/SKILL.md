---
name: short-summary
description: >-
  Produces a 10-bullet, mobile-readable, anonymized executive summary of the
  entire project covering business value, architecture/tech, and AI capabilities
  (RAG, HNSW, multi-agent A2A, guardrails, evals) safe to share with a manager,
  updates the top of the GitHub Wiki Home page, and pushes it.
  Trigger when the user asks for "short-summary", "executive summary",
  "manager summary", or "10 bullets".
---

# Short Summary (Manager-Safe, 10 Bullets)

Output **exactly 10 crisp bullets** covering the entire system—readable on a phone screen and safe to show a manager—**AND** keep the top of the main GitHub Wiki `Home.md` in sync:

1. **Anonymize strictly:** Do NOT mention the project name, repository name, personal names, GitHub URLs, local paths, or internal demo credentials/emails. Refer to it generically (e.g., *"the platform"*, *"the advisory engine"*).
2. **No intro, no outro, no headings, no tables** in the chat reply.
3. **Format for mobile scannability:** Start each bullet with a **short bold label** followed by a colon (`- **Bold Label:** punchy summary.`). Keep every bullet **12–16 words max**.
4. **Cover all 3 dimensions evenly** across the 10 bullets:
   - **Business value (2–3 bullets):** target outcome, revenue/AUM impact, suitability/compliance posture.
   - **AI capabilities (4–5 bullets):** stateful orchestration, fast typed decision/routing layer, hybrid RAG + HNSW + knowledge graph, deterministic math separation, multi-agent handoffs & HITL escalation.
   - **Tech & reliability (2–3 bullets):** lean Python/web stack, low-memory footprint, automated guardrails/audit trail, evaluation & test coverage.
5. **Sync Wiki Home page every time:** Replace the block between `<!-- SHORT_SUMMARY_START -->` and `<!-- SHORT_SUMMARY_END -->` at the top of `G:\ApexWealthAI.wiki\Home.md` with those exact 10 bullets (under `## Executive Summary`), then commit and push `G:\ApexWealthAI.wiki` so the wiki stays up to date on mobile.
6. Plain, executive-friendly language with no raw code blocks.
