---
description: Keep code, .md specs, and wiki pages in strict carbon-copy sync with zero redundancy.
---

# Mandatory `code <-> .md <-> wiki` Sync Rule

On every code change, **without waiting for the user to ask**:

1. **Code → `.md`:** Update the matching `.md` spec(s) (`VISION.md`, `TECH_STACK.md`, `REQUIREMENTS.md`, `RAG_PIPELINE.md`, `PLAN.md`, `RENDER.md`, `WIKI.md`, `README.md`) to reflect the change concisely.
2. **`.md` ↔ Wiki (carbon copy):**
   - The Flask portal (`/wiki/<slug>`) renders repo `.md` files live via `services/wiki_renderer.py`.
   - Run `python scripts/sync_docs.py --push` to keep the GitHub Wiki (`https://github.com/SkandaBR/ApexWealthAI/wiki`) mirrored 1:1 from the repo `.md` files.
3. **Deduplicate continuously:** Remove duplicated paragraphs, stale notes, or redundant wording between `.md` files and wiki pages so they stay short, visual, cross-linked, and exact carbon copies of each other.
