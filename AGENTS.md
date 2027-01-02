---
description: Keep code, .md specs, and wiki pages in strict carbon-copy sync with zero redundancy.
---

# Mandatory `code <-> .md <-> wiki` Sync Rule

On every code change, **without waiting for the user to ask**:

1. **Code → `docs/*.md`:** Update the matching spec(s) in `docs/` (`VISION.md`, `HIGHLIGHTS.md`, `TECH_STACK.md`, `REQUIREMENTS.md`, `A2A.md`, `RAG_PIPELINE.md`, `PLAN.md`, `RENDER.md`, `WIKI.md`, `Demo.md`) and root `README.md` to reflect the change concisely.
2. **`docs/*.md` ↔ Wiki (carbon copy):**
   - The Flask portal (`/wiki/<slug>`) renders `docs/*.md` live via `services/wiki_renderer.py`.
   - Run `python scripts/sync_docs.py --push` to keep the GitHub Wiki (`https://github.com/SkandaBR/ApexWealthAI/wiki`) mirrored 1:1 from `docs/*.md`.
3. **Deduplicate continuously:** Remove duplicated paragraphs, stale notes, or redundant wording between `docs/*.md` files and wiki pages so they stay short, visual, cross-linked, and exact carbon copies of each other.
