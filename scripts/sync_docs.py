"""Automated code <-> .md <-> wiki carbon-copy sync and Antigravity Stop hook.

Usage:
  python scripts/sync_docs.py              # Sync local wiki mirror + report status
  python scripts/sync_docs.py --push       # Also commit & push GitHub Wiki repo
  python scripts/sync_docs.py --hook-stop  # Antigravity Stop hook (JSON stdin/stdout)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
WIKI_MAP: dict[str, str] = {
    "VISION.md": "Vision",
    "TECH_STACK.md": "Tech-Stack",
    "REQUIREMENTS.md": "Requirements",
    "RAG_PIPELINE.md": "RAG-Pipeline",
    "A2A.md": "A2A",
    "PLAN.md": "Plan",
    "RENDER.md": "Render",
    "WIKI.md": "Wiki-Map",
    "HIGHLIGHTS.md": "Highlights",
    "Demo.md": "Demo",
    "AWS_PLAN.md": "AWS-Plan",
    "WALKTHROUGH.md": "Walkthrough",
}
CODE_EXTENSIONS = {".py", ".html", ".yaml", ".yml"}
DOC_FILES = set(WIKI_MAP.keys()) | {"README.md"}


def _rewrite_links(text: str) -> str:
    def _sub(match: re.Match[str]) -> str:
        label, href = match.group(1), match.group(2)
        clean = href.lstrip("./")
        if clean in WIKI_MAP:
            return f"[{label}]({WIKI_MAP[clean]})"
        return match.group(0)

    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _sub, text)


def _normalize_body(text: str) -> str:
    """Trim redundant blank lines while preserving exact semantic content."""
    text = text.replace("\r\n", "\n").strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def _find_wiki_clone() -> Path | None:
    env_dir = os.getenv("WIKI_REPO_DIR", "").strip()
    candidates: list[Path] = []
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.append(ROOT.parent / "ApexWealthAI.wiki")
    for path in candidates:
        if path.exists() and (path / ".git").exists():
            return path
    return None


def sync_wiki_mirror(wiki_dir: Path | None = None, push: bool = False) -> list[str]:
    """Mirror repo .md files 1:1 into the GitHub Wiki clone (carbon copy + rewritten links)."""
    target = wiki_dir or _find_wiki_clone()
    if target is None:
        return []

    updated: list[str] = []
    for src_name, wiki_name in WIKI_MAP.items():
        src_path = DOCS_DIR / src_name
        if not src_path.exists():
            continue
        raw = src_path.read_text(encoding="utf-8")
        mirror = _normalize_body(_rewrite_links(raw)) + "\n"
        dst_path = target / f"{wiki_name}.md"
        if not dst_path.exists() or dst_path.read_text(encoding="utf-8") != mirror:
            dst_path.write_text(mirror, encoding="utf-8")
            updated.append(f"{wiki_name}.md")

    # Keep _Sidebar.md minimal and deduplicated
    sidebar_lines = ["### ApexWealth AI", "* [Home](Home)"]
    for src_name, wiki_name in WIKI_MAP.items():
        label = wiki_name.replace("-", " ")
        sidebar_lines.append(f"* [{label}]({wiki_name})")
    sidebar_lines.extend(["---", "* [GitHub Repo](https://github.com/SkandaBR/ApexWealthAI)"])
    sidebar_text = "\n".join(sidebar_lines) + "\n"
    sidebar_path = target / "_Sidebar.md"
    if not sidebar_path.exists() or sidebar_path.read_text(encoding="utf-8") != sidebar_text:
        sidebar_path.write_text(sidebar_text, encoding="utf-8")
        updated.append("_Sidebar.md")

    if push and updated:
        subprocess.run(["git", "-C", str(target), "add", "-A"], check=False)
        subprocess.run(
            ["git", "-C", str(target), "commit", "-m", "Auto-sync wiki carbon copy with .md"],
            check=False,
        )
        subprocess.run(["git", "-C", str(target), "push"], check=False)

    return updated


def _git_changed_files() -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    files: list[str] = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        files.append(path)
    return files


def _run_hook_stop() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return

    # Never loop when a Stop hook already forced continuation in this turn
    if payload.get("continuationActive"):
        print("{}")
        return

    # Only enforce on normal turn completion
    if payload.get("terminationReason") != "NO_TOOL_CALL":
        print("{}")
        return

    changed = _git_changed_files()
    code_changed = [
        f for f in changed if Path(f).suffix in CODE_EXTENSIONS and not f.startswith("scripts/")
    ]
    docs_changed = [f for f in changed if Path(f).name in DOC_FILES]

    # Always keep the local GitHub Wiki mirror in sync with .md files
    wiki_updated = sync_wiki_mirror(push=False)

    if code_changed and not docs_changed:
        sample = ", ".join(code_changed[:5])
        response = {
            "decision": "continue",
            "reason": (
                f"Auto-sync hook: code changed ({sample}) without updating docs/*.md specs. "
                "Update the relevant docs/*.md file(s), remove any redundancies so .md and wiki "
                "remain a carbon copy, run `python scripts/sync_docs.py --push`, and include the "
                "direct GitHub Wiki link(s) (https://github.com/SkandaBR/ApexWealthAI/wiki) in your reply."
            ),
        }
        print(json.dumps(response))
        return

    if wiki_updated:
        wiki_links = [
            f"https://github.com/SkandaBR/ApexWealthAI/wiki/{Path(name).stem}"
            for name in wiki_updated
            if name != "_Sidebar.md"
        ]
        links_str = ", ".join(wiki_links) if wiki_links else "https://github.com/SkandaBR/ApexWealthAI/wiki"
        response = {
            "decision": "continue",
            "reason": (
                f"Auto-sync hook: updated wiki mirror ({', '.join(wiki_updated)}) from docs/*.md. "
                "Verify zero redundancy, run `python scripts/sync_docs.py --push`, and ALWAYS include "
                f"the updated GitHub Wiki link(s) in your final reply for mobile access: {links_str}"
            ),
        }
        print(json.dumps(response))
        return

    print("{}")


def _fingerprint_docs() -> str:
    h = hashlib.sha256()
    for name in sorted(WIKI_MAP):
        p = DOCS_DIR / name
        if p.exists():
            h.update(name.encode("utf-8"))
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync code <-> .md <-> wiki.")
    parser.add_argument("--push", action="store_true", help="Commit and push wiki changes.")
    parser.add_argument("--hook-stop", action="store_true", help="Run as Antigravity Stop hook.")
    args = parser.parse_args()

    if args.hook_stop:
        _run_hook_stop()
        return

    updated = sync_wiki_mirror(push=args.push)
    print(
        json.dumps(
            {
                "docs_fingerprint": _fingerprint_docs(),
                "wiki_updated": updated,
                "pushed": bool(args.push and updated),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
