"""Lightweight .md <-> /wiki renderer (zero extra dependencies, Render 512 MB safe)."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent

# Canonical 1:1 mapping between repository .md files and /wiki/<slug> routes
WIKI_PAGES: list[dict[str, str]] = [
    {
        "slug": "vision",
        "file": "VISION.md",
        "title": "Vision & 19-Asset Shelf",
        "summary": "HNW engineer wealth goals, product shelf, and core AI pillars.",
        "group": "Strategy",
    },
    {
        "slug": "tech-stack",
        "file": "TECH_STACK.md",
        "title": "Tech Stack",
        "summary": "Python 3.14, Flask, LangGraph, OpenRouter, NetworkX, SQLite.",
        "group": "Architecture",
    },
    {
        "slug": "requirements",
        "file": "REQUIREMENTS.md",
        "title": "Requirements & Guardrails",
        "summary": "Product rules, LangGraph nodes, SEC/FINRA gates, and eval metrics.",
        "group": "Architecture",
    },
    {
        "slug": "rag-pipeline",
        "file": "RAG_PIPELINE.md",
        "title": "GraphRAG Pipeline",
        "summary": "NetworkX 2-hop traversal, TF-IDF/embeddings, citations, fallback.",
        "group": "AI & Data",
    },
    {
        "slug": "a2a",
        "file": "A2A.md",
        "title": "A2A Protocol & Specialists",
        "summary": "a2a/0.2 AgentCard, 7 specialist sub-agents, Quant loop & escalation.",
        "group": "AI & Data",
    },
    {
        "slug": "plan",
        "file": "PLAN.md",
        "title": "Build Plan (Phases 1–5)",
        "summary": "Data, JEV/guardrails, LangGraph/evals, Flask & wiki, A2A/Quant.",
        "group": "Delivery",
    },
    {
        "slug": "render",
        "file": "RENDER.md",
        "title": "Render Free-Tier Deploy",
        "summary": "512 MB RAM Blueprint, Gunicorn config, auto-seed, /health.",
        "group": "Operations",
    },
    {
        "slug": "wiki",
        "file": "WIKI.md",
        "title": "Wiki ↔ Markdown Map",
        "summary": "Single-source-of-truth cross-link map for humans and agents.",
        "group": "Navigation",
    },
    {
        "slug": "highlights",
        "file": "HIGHLIGHTS.md",
        "title": "Project Highlights",
        "summary": "Key capabilities, architecture takeaways, and resume/LinkedIn highlights.",
        "group": "Strategy",
    },
    {
        "slug": "demo",
        "file": "Demo.md",
        "title": "Live Demo Script",
        "summary": "Power prompt, multi-turn check, Quant Rebalancer UI, and A2A HTTP call.",
        "group": "Operations",
    },
    {
        "slug": "aws-plan",
        "file": "AWS_PLAN.md",
        "title": "AWS Integration Plan ($0 First)",
        "summary": "Always Free limits, local AWS Emulator, and phased boto3 migration.",
        "group": "Operations",
    },
    {
        "slug": "walkthrough",
        "file": "WALKTHROUGH.md",
        "title": "Functional & Technical Walkthrough",
        "summary": "Demo storyboard, 4-layer block diagrams, sequence flow, and Q&A tradeoffs.",
        "group": "Operations",
    },
]

FILE_TO_SLUG: dict[str, str] = {p["file"]: p["slug"] for p in WIKI_PAGES}
SLUG_TO_PAGE: dict[str, dict[str, str]] = {p["slug"]: p for p in WIKI_PAGES}

# Compact inline SVG architecture diagrams per wiki page (fast, zero JS libs)
PAGE_DIAGRAMS: dict[str, str] = {
    "vision": """
    <svg viewBox="0 0 760 150" class="arch-svg" role="img" aria-label="12-Asset Multi-Asset Shelf">
      <rect x="10" y="18" width="175" height="114" rx="10" class="box accent"/>
      <text x="97" y="42" class="svg-title">Public Markets (5)</text>
      <text x="97" y="64" class="svg-sub">Equities · Mutual Funds</text>
      <text x="97" y="82" class="svg-sub">ETFs · Fixed Income</text>
      <text x="97" y="100" class="svg-sub">Forex (Accredited+)</text>

      <rect x="198" y="18" width="175" height="114" rx="10" class="box warn"/>
      <text x="285" y="42" class="svg-title">Derivatives (3)</text>
      <text x="285" y="64" class="svg-sub">Listed Options</text>
      <text x="285" y="82" class="svg-sub">Structured Notes (Acc+)</text>
      <text x="285" y="100" class="svg-sub">OTC Derivatives (QP)</text>

      <rect x="386" y="18" width="175" height="114" rx="10" class="box ok"/>
      <text x="473" y="42" class="svg-title">Alternatives (2)</text>
      <text x="473" y="68" class="svg-sub">Hedge Funds (QP)</text>
      <text x="473" y="88" class="svg-sub">Private Equity (QP)</text>
      <text x="473" y="108" class="svg-sub">New + Alt-Transfer</text>

      <rect x="574" y="18" width="175" height="114" rx="10" class="box accent"/>
      <text x="661" y="42" class="svg-title">Primary Markets (2)</text>
      <text x="661" y="68" class="svg-sub">Equity Syndicates (IOI)</text>
      <text x="661" y="88" class="svg-sub">Fixed Income Synd. (IOI)</text>
      <text x="661" y="108" class="svg-sub">Accredited+ Windows</text>
    </svg>""",
    "tech-stack": """
    <svg viewBox="0 0 760 120" class="arch-svg" role="img" aria-label="Tech Stack Layers">
      <rect x="10" y="25" width="135" height="70" rx="10" class="box accent"/>
      <text x="77" y="55" class="svg-title">Flask + UI</text>
      <text x="77" y="75" class="svg-sub">Jinja + Wiki + API</text>

      <line x1="145" y1="60" x2="170" y2="60" class="arrow"/>
      <rect x="170" y="25" width="140" height="70" rx="10" class="box ok"/>
      <text x="240" y="55" class="svg-title">LangGraph</text>
      <text x="240" y="75" class="svg-sub">6-Node Agent</text>

      <line x1="310" y1="60" x2="335" y2="60" class="arrow"/>
      <rect x="335" y="25" width="150" height="70" rx="10" class="box warn"/>
      <text x="410" y="55" class="svg-title">OpenRouter</text>
      <text x="410" y="75" class="svg-sub">gpt-5o-mini · JEV</text>

      <line x1="485" y1="60" x2="510" y2="60" class="arrow"/>
      <rect x="510" y="25" width="240" height="70" rx="10" class="box accent"/>
      <text x="630" y="55" class="svg-title">Data &amp; GraphRAG</text>
      <text x="630" y="75" class="svg-sub">NetworkX · pandas · SQLite</text>
    </svg>""",
    "requirements": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="6-Node LangGraph Workflow">
      <rect x="8" y="25" width="108" height="58" rx="8" class="box danger"/>
      <text x="62" y="50" class="svg-title-sm">guardrail_in</text>
      <text x="62" y="68" class="svg-sub-sm">PII + Inject</text>

      <line x1="116" y1="54" x2="132" y2="54" class="arrow"/>
      <rect x="132" y="25" width="108" height="58" rx="8" class="box accent"/>
      <text x="186" y="50" class="svg-title-sm">jev_extractor</text>
      <text x="186" y="68" class="svg-sub-sm">Choice/Noul/Score</text>

      <line x1="240" y1="54" x2="256" y2="54" class="arrow"/>
      <rect x="256" y="25" width="108" height="58" rx="8" class="box ok"/>
      <text x="310" y="50" class="svg-title-sm">kb_retriever</text>
      <text x="310" y="68" class="svg-sub-sm">GraphRAG 2-Hop</text>

      <line x1="364" y1="54" x2="380" y2="54" class="arrow"/>
      <rect x="380" y="25" width="118" height="58" rx="8" class="box accent"/>
      <text x="439" y="50" class="svg-title-sm">mkt_bskt_anlys_recommender</text>
      <text x="439" y="68" class="svg-sub-sm">Top 2 + IOI</text>

      <line x1="498" y1="54" x2="514" y2="54" class="arrow"/>
      <rect x="514" y="25" width="114" height="58" rx="8" class="box warn"/>
      <text x="571" y="50" class="svg-title-sm">advisory_chat</text>
      <text x="571" y="68" class="svg-sub-sm">gpt-5o-mini</text>

      <line x1="628" y1="54" x2="644" y2="54" class="arrow"/>
      <rect x="644" y="25" width="108" height="58" rx="8" class="box danger"/>
      <text x="698" y="50" class="svg-title-sm">guardrail_out</text>
      <text x="698" y="68" class="svg-sub-sm">Tier · 25 bps</text>
    </svg>""",
    "rag-pipeline": """
    <svg viewBox="0 0 760 120" class="arch-svg" role="img" aria-label="GraphRAG 3-Step Hybrid Retrieval">
      <rect x="10" y="22" width="170" height="74" rx="10" class="box accent"/>
      <text x="95" y="50" class="svg-title">1. JEV Anchor</text>
      <text x="95" y="70" class="svg-sub">LifeTrigger + Tier</text>
      <text x="95" y="86" class="svg-sub-sm">Query Intent</text>

      <line x1="180" y1="59" x2="205" y2="59" class="arrow"/>
      <rect x="205" y="22" width="185" height="74" rx="10" class="box ok"/>
      <text x="297" y="50" class="svg-title">2. 2-Hop Traversal</text>
      <text x="297" y="70" class="svg-sub">wealth_graph.json</text>
      <text x="297" y="86" class="svg-sub-sm">36 nodes · 91 edges</text>

      <line x1="390" y1="59" x2="415" y2="59" class="arrow"/>
      <rect x="415" y="22" width="175" height="74" rx="10" class="box warn"/>
      <text x="502" y="50" class="svg-title">3. Hybrid Rank</text>
      <text x="502" y="70" class="svg-sub">OpenRouter Embeds</text>
      <text x="502" y="86" class="svg-sub-sm">or TF-IDF (MOCK)</text>

      <line x1="590" y1="59" x2="615" y2="59" class="arrow"/>
      <rect x="615" y="22" width="135" height="74" rx="10" class="box accent"/>
      <text x="682" y="50" class="svg-title">Citations</text>
      <text x="682" y="70" class="svg-sub">[Source: SKU]</text>
      <text x="682" y="86" class="svg-sub-sm">or Fallback</text>
    </svg>""",
    "a2a": """
    <svg viewBox="0 0 760 115" class="arch-svg" role="img" aria-label="A2A Protocol and Specialist Routing">
      <rect x="10" y="22" width="150" height="70" rx="10" class="box accent"/>
      <text x="85" y="50" class="svg-title">External Agent</text>
      <text x="85" y="70" class="svg-sub">agent.json · /a2a/tasks</text>

      <line x1="160" y1="57" x2="190" y2="57" class="arrow"/>
      <rect x="190" y="22" width="170" height="70" rx="10" class="box ok"/>
      <text x="275" y="50" class="svg-title">route_specialists()</text>
      <text x="275" y="70" class="svg-sub">4 Sub-Agents In-Process</text>

      <line x1="360" y1="57" x2="390" y2="57" class="arrow"/>
      <rect x="390" y="22" width="170" height="70" rx="10" class="box warn"/>
      <text x="475" y="50" class="svg-title">SQLite a2a_tasks</text>
      <text x="475" y="70" class="svg-sub">Artifacts + Guardrails</text>

      <line x1="560" y1="57" x2="590" y2="57" class="arrow"/>
      <rect x="590" y="22" width="160" height="70" rx="10" class="box danger"/>
      <text x="670" y="50" class="svg-title">Task State</text>
      <text x="670" y="70" class="svg-sub">done · escalate · failed</text>
    </svg>""",
    "plan": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="4-Phase Build Sequence">
      <rect x="10" y="24" width="170" height="62" rx="10" class="box ok"/>
      <text x="95" y="49" class="svg-title-sm">Phase 1 · DONE</text>
      <text x="95" y="69" class="svg-sub-sm">Catalog · MktBsktAnlys · GraphDB</text>

      <line x1="180" y1="55" x2="200" y2="55" class="arrow"/>
      <rect x="200" y="24" width="170" height="62" rx="10" class="box ok"/>
      <text x="285" y="49" class="svg-title-sm">Phase 2 · DONE</text>
      <text x="285" y="69" class="svg-sub-sm">JEV Schemas · Guardrails</text>

      <line x1="370" y1="55" x2="390" y2="55" class="arrow"/>
      <rect x="390" y="24" width="170" height="62" rx="10" class="box ok"/>
      <text x="475" y="49" class="svg-title-sm">Phase 3 · DONE</text>
      <text x="475" y="69" class="svg-sub-sm">LangGraph · GraphRAG · Evals</text>

      <line x1="560" y1="55" x2="580" y2="55" class="arrow"/>
      <rect x="580" y="24" width="170" height="62" rx="10" class="box ok"/>
      <text x="665" y="49" class="svg-title-sm">Phase 4 · DONE</text>
      <text x="665" y="69" class="svg-sub-sm">Flask · UI · Wiki · Render</text>
    </svg>""",
    "render": """
    <svg viewBox="0 0 760 115" class="arch-svg" role="img" aria-label="Render Free-Tier Deployment">
      <rect x="10" y="22" width="150" height="70" rx="10" class="box accent"/>
      <text x="85" y="50" class="svg-title">GitHub main</text>
      <text x="85" y="70" class="svg-sub">Auto-Deploy</text>

      <line x1="160" y1="57" x2="188" y2="57" class="arrow"/>
      <rect x="188" y="22" width="210" height="70" rx="10" class="box ok"/>
      <text x="293" y="50" class="svg-title">Gunicorn (512 MB)</text>
      <text x="293" y="70" class="svg-sub">1 worker · 2 threads · 120s</text>

      <line x1="398" y1="57" x2="426" y2="57" class="arrow"/>
      <rect x="426" y="22" width="165" height="70" rx="10" class="box warn"/>
      <text x="508" y="50" class="svg-title">Auto-Seed</text>
      <text x="508" y="70" class="svg-sub">SQLite + GraphJSON</text>

      <line x1="591" y1="57" x2="619" y2="57" class="arrow"/>
      <rect x="619" y="22" width="131" height="70" rx="10" class="box accent"/>
      <text x="684" y="50" class="svg-title">GET /health</text>
      <text x="684" y="70" class="svg-sub">{"status":"ok"}</text>
    </svg>""",
    "highlights": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="ApexWealth AI Highlights">
      <rect x="10" y="22" width="175" height="66" rx="10" class="box accent"/>
      <text x="97" y="49" class="svg-title-sm">6-Node LangGraph</text>
      <text x="97" y="68" class="svg-sub-sm">JEV · Guardrails</text>

      <line x1="185" y1="55" x2="205" y2="55" class="arrow"/>
      <rect x="205" y="22" width="175" height="66" rx="10" class="box ok"/>
      <text x="292" y="49" class="svg-title-sm">Hybrid GraphRAG</text>
      <text x="292" y="68" class="svg-sub-sm">63 nodes · BM25 + RRF</text>

      <line x1="380" y1="55" x2="400" y2="55" class="arrow"/>
      <rect x="400" y="22" width="175" height="66" rx="10" class="box warn"/>
      <text x="487" y="49" class="svg-title-sm">Hybrid Recommender</text>
      <text x="487" y="68" class="svg-sub-sm">19 Assets · Tier Gated</text>

      <line x1="575" y1="55" x2="595" y2="55" class="arrow"/>
      <rect x="595" y="22" width="155" height="66" rx="10" class="box danger"/>
      <text x="672" y="49" class="svg-title-sm">IAM + A2A</text>
      <text x="672" y="68" class="svg-sub-sm">RBAC · Escalation</text>
    </svg>""",
    "wiki": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="Markdown to Wiki Single Source of Truth">
      <rect x="20" y="24" width="200" height="62" rx="10" class="box accent"/>
      <text x="120" y="49" class="svg-title">docs/*.md Files</text>
      <text x="120" y="69" class="svg-sub">Single Source of Truth</text>

      <line x1="220" y1="55" x2="275" y2="55" class="arrow"/>
      <rect x="275" y="24" width="210" height="62" rx="10" class="box ok"/>
      <text x="380" y="49" class="svg-title">wiki_renderer.py</text>
      <text x="380" y="69" class="svg-sub">Zero-dep HTML + Links</text>

      <line x1="485" y1="55" x2="540" y2="55" class="arrow"/>
      <rect x="540" y="24" width="200" height="62" rx="10" class="box warn"/>
      <text x="640" y="49" class="svg-title">/wiki/&lt;slug&gt; Pages</text>
      <text x="640" y="69" class="svg-sub">Diagrams + Cross-Links</text>
    </svg>""",
    "demo": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="ApexWealth AI Live Demo Flow">
      <rect x="10" y="22" width="175" height="66" rx="10" class="box accent"/>
      <text x="97" y="49" class="svg-title-sm">1. Power Prompt</text>
      <text x="97" y="68" class="svg-sub-sm">PII · JEV · GraphRAG</text>

      <line x1="185" y1="55" x2="205" y2="55" class="arrow"/>
      <rect x="205" y="22" width="175" height="66" rx="10" class="box ok"/>
      <text x="292" y="49" class="svg-title-sm">2. Multi-Turn</text>
      <text x="292" y="68" class="svg-sub-sm">Memory · HKMA 2.9</text>

      <line x1="380" y1="55" x2="400" y2="55" class="arrow"/>
      <rect x="400" y="22" width="175" height="66" rx="10" class="box warn"/>
      <text x="487" y="49" class="svg-title-sm">3. Quant Rebalance</text>
      <text x="487" y="68" class="svg-sub-sm">IPS · Vol Spike · TLH</text>

      <line x1="575" y1="55" x2="595" y2="55" class="arrow"/>
      <rect x="595" y="22" width="155" height="66" rx="10" class="box danger"/>
      <text x="672" y="49" class="svg-title-sm">4. A2A + Trace</text>
      <text x="672" y="68" class="svg-sub-sm">Handoffs · HITL</text>
    </svg>""",
    "aws-plan": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="Zero-Spend AWS Integration Plan">
      <rect x="18" y="22" width="220" height="66" rx="10" class="box ok"/>
      <text x="128" y="49" class="svg-title-sm">Phase 0: Local ($0)</text>
      <text x="128" y="68" class="svg-sub-sm">AWS Emulator · Docker</text>

      <line x1="238" y1="55" x2="270" y2="55" class="arrow"/>
      <rect x="270" y="22" width="225" height="66" rx="10" class="box accent"/>
      <text x="382" y="49" class="svg-title-sm">Phase 1: Always Free ($0)</text>
      <text x="382" y="68" class="svg-sub-sm">Budgets · Lambda · DynamoDB</text>

      <line x1="495" y1="55" x2="527" y2="55" class="arrow"/>
      <rect x="527" y="22" width="215" height="66" rx="10" class="box warn"/>
      <text x="634" y="49" class="svg-title-sm">Phase 2: Optional Paid</text>
      <text x="634" y="68" class="svg-sub-sm">S3 · Bedrock (Flagged)</text>
    </svg>""",
    "walkthrough": """
    <svg viewBox="0 0 760 110" class="arch-svg" role="img" aria-label="Functional and Technical Walkthrough">
      <rect x="10" y="22" width="175" height="66" rx="10" class="box accent"/>
      <text x="97" y="49" class="svg-title-sm">1. Exact Truth</text>
      <text x="97" y="68" class="svg-sub-sm">Quant · Guardrails · MBA</text>

      <line x1="185" y1="55" x2="205" y2="55" class="arrow"/>
      <rect x="205" y="22" width="175" height="66" rx="10" class="box ok"/>
      <text x="292" y="49" class="svg-title-sm">2. System One</text>
      <text x="292" y="68" class="svg-sub-sm">JEV · Router · Audit</text>

      <line x1="380" y1="55" x2="400" y2="55" class="arrow"/>
      <rect x="400" y="22" width="175" height="66" rx="10" class="box warn"/>
      <text x="487" y="49" class="svg-title-sm">3. A2A + LangGraph</text>
      <text x="487" y="68" class="svg-sub-sm">7 Skills · HITL Loop</text>

      <line x1="575" y1="55" x2="595" y2="55" class="arrow"/>
      <rect x="595" y="22" width="155" height="66" rx="10" class="box danger"/>
      <text x="672" y="49" class="svg-title-sm">4. System Two</text>
      <text x="672" y="68" class="svg-sub-sm">GraphRAG + hnswlib</text>
    </svg>""",
}


def _rewrite_md_links(text: str) -> str:
    """Escape HTML then convert markdown inline links/formatting; map .md links to /wiki/<slug>."""
    escaped = html.escape(text)

    # Convert inline code first using placeholders
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"@@CODE{idx}@@"

    escaped = re.sub(r"`([^`]+)`", _stash_code, escaped)

    # Convert markdown links [label](href)
    def _link_sub(match: re.Match[str]) -> str:
        label, href = match.group(1), match.group(2)
        clean = href.lstrip("./")
        if clean in FILE_TO_SLUG:
            return f'<a href="/wiki/{FILE_TO_SLUG[clean]}" class="wiki-link">{label}</a>'
        if href.startswith(("http://", "https://", "/")):
            return f'<a href="{href}" class="wiki-link" target="_blank" rel="noopener">{label}</a>'
        return label

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_sub, escaped)

    # Bold & italic
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)

    # Restore code spans
    for idx, token in enumerate(code_tokens):
        escaped = escaped.replace(f"@@CODE{idx}@@", token)
    return escaped


def markdown_to_html(md_text: str) -> str:
    """Minimal pure-Python Markdown -> HTML converter for lightweight wiki rendering."""
    lines = md_text.splitlines()
    out: list[str] = []
    in_code = False
    code_lang = ""
    code_buf: list[str] = []
    list_tag: str | None = None
    in_table = False

    def _close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    def _close_table() -> None:
        nonlocal in_table
        if in_table:
            out.append("</tbody></table></div>")
            in_table = False

    for line in lines:
        stripped = line.strip()

        # Fenced code blocks
        if stripped.startswith("```"):
            _close_list()
            _close_table()
            if not in_code:
                in_code = True
                code_lang = stripped[3:].strip()
                code_buf = []
            else:
                escaped_code = html.escape("\n".join(code_buf))
                label = f'<div class="code-lang">{html.escape(code_lang)}</div>' if code_lang else ""
                out.append(f'<div class="code-block">{label}<pre><code>{escaped_code}</code></pre></div>')
                in_code = False
                code_lang = ""
            continue

        if in_code:
            code_buf.append(line)
            continue

        if not stripped:
            _close_list()
            _close_table()
            continue

        # Markdown tables
        if stripped.startswith("|") and stripped.endswith("|"):
            _close_list()
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells):
                continue
            if not in_table:
                in_table = True
                header = "".join(f"<th>{_rewrite_md_links(c)}</th>" for c in cells)
                out.append(f'<div class="table-wrap"><table><thead><tr>{header}</tr></thead><tbody>')
            else:
                row = "".join(f"<td>{_rewrite_md_links(c)}</td>" for c in cells)
                out.append(f"<tr>{row}</tr>")
            continue
        else:
            _close_table()

        # Headings
        h_match = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if h_match:
            _close_list()
            level = len(h_match.group(1))
            out.append(f"<h{level}>{_rewrite_md_links(h_match.group(2))}</h{level}>")
            continue

        # Unordered list
        ul_match = re.match(r"^[-*]\s+(.*)$", stripped)
        if ul_match:
            if list_tag != "ul":
                _close_list()
                list_tag = "ul"
                out.append("<ul>")
            out.append(f"<li>{_rewrite_md_links(ul_match.group(1))}</li>")
            continue

        # Ordered list
        ol_match = re.match(r"^\d+\.\s+(.*)$", stripped)
        if ol_match:
            if list_tag != "ol":
                _close_list()
                list_tag = "ol"
                out.append("<ol>")
            out.append(f"<li>{_rewrite_md_links(ol_match.group(1))}</li>")
            continue

        _close_list()
        out.append(f"<p>{_rewrite_md_links(stripped)}</p>")

    _close_list()
    _close_table()
    if in_code:
        out.append(f"<pre><code>{html.escape(chr(10).join(code_buf))}</code></pre>")
    return "\n".join(out)


def list_wiki_pages() -> list[dict[str, str]]:
    """Return metadata for all cross-linked wiki pages."""
    return [dict(p) for p in WIKI_PAGES]


def load_wiki_page(slug: str, base_dir: Path | None = None) -> dict[str, Any] | None:
    """Load and render a single .md file into a wiki page payload."""
    meta = SLUG_TO_PAGE.get(slug)
    if not meta:
        return None
    root = base_dir or BASE_DIR
    md_path = root / "docs" / meta["file"]
    if not md_path.exists():
        return None
    raw_md = md_path.read_text(encoding="utf-8")
    idx = next(i for i, p in enumerate(WIKI_PAGES) if p["slug"] == slug)
    prev_page = WIKI_PAGES[idx - 1] if idx > 0 else None
    next_page = WIKI_PAGES[idx + 1] if idx < len(WIKI_PAGES) - 1 else None
    return {
        **meta,
        "html": markdown_to_html(raw_md),
        "diagram_svg": PAGE_DIAGRAMS.get(slug, ""),
        "prev_page": prev_page,
        "next_page": next_page,
        "all_pages": WIKI_PAGES,
    }
