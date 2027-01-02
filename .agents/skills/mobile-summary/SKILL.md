---
name: mobile-summary
description: >-
  Returns an ultra-concise, bullets-only summary of the single most recent
  change or commit for reading on mobile. Trigger when the user asks for
  "mobile-summary", "summary", "tldr", "last change", "recap", or "bullets only".
---

# Mobile Summary (Last Change Only)

Summarize **only the most recent change / commit / edit**—never earlier history—using **bullets only** for a small phone screen:

1. **No intro, no outro, no headings, no tables.**
2. **4 to 6 short bullets max** (1 crisp line each).
3. Lead each bullet with an **action verb** (`Added`, `Fixed`, `Updated`, `Removed`, `Tested`, `Pushed`).
4. Include only key **file links**, **numbers** (e.g., `52 passed`), and **commit hashes** from that last change.
5. Never repeat code blocks or long explanations unless explicitly asked.
