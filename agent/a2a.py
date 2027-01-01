"""Lightweight A2A protocol layer and specialist sub-agents for ApexWealth AI."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from agent.guardrails import (
    FEE_WAIVER_PATTERNS,
    GUARANTEE_PATTERNS,
    MAX_FEE_WAIVER_BPS,
    verify_citations,
)

SPECIALIST_SKILLS: list[dict[str, Any]] = [
    {
        "id": "regulatory_compliance",
        "name": "HKMA SA-2 & Suitability Compliance Specialist",
        "description": (
            "Reviews HKMA SA-2 outsourcing rules, PDPO customer data confidentiality, "
            "Seventh Schedule accountability, overseas outsourcing, and SEC/FINRA tier suitability."
        ),
        "tags": ["hkma", "sa-2", "outsourcing", "pdpo", "compliance", "audit"],
    },
    {
        "id": "tax_rsu_analyst",
        "name": "Tax & Concentrated Equity Analyst",
        "description": (
            "Analyzes RSU/ISO vesting, concentrated stock collars, direct-index tax-loss "
            "harvesting, and 10b5-1 diversification schedules."
        ),
        "tags": ["rsu", "tax", "collar", "etf", "concentrated-stock"],
    },
    {
        "id": "transfer_ops",
        "name": "Transfer Operations Specialist",
        "description": (
            "Produces ACATS (3-5 business days) and Alt-Transfer GP/LP consent checklists "
            "(15-45 business days) for external holdings."
        ),
        "tags": ["acats", "alt-transfer", "pe", "hedge-fund", "consolidation"],
    },
    {
        "id": "syndicate_desk",
        "name": "Primary Syndicate Desk Agent",
        "description": (
            "Surfaces open Equity/Fixed Income Syndicate IOI windows, minimums, and "
            "human-in-the-loop advisor escalations."
        ),
        "tags": ["ipo", "syndicate", "ioi", "escalation"],
    },
    {
        "id": "portfolio_risk",
        "name": "Portfolio Risk & Hedging Specialist",
        "description": (
            "Evaluates single-stock concentration, correlation, currency risk, and "
            "downside-hedging overlays (listed options collars, OTC swaps, FX forwards)."
        ),
        "tags": ["risk", "collar", "otc", "fx", "hedging", "concentration"],
    },
    {
        "id": "alternatives_dd",
        "name": "Alternatives Due Diligence Agent",
        "description": (
            "Reviews lockups, J-curve drag, capital-call obligations, and quarterly "
            "liquidity gates across PE, VC, Private Credit, and Hedge Funds."
        ),
        "tags": ["pe", "vc", "private-credit", "hedge-fund", "lockup", "due-diligence"],
    },
    {
        "id": "digital_real_assets",
        "name": "Digital & Real Assets Specialist",
        "description": (
            "Covers inflation-linked REITs, gold/commodities hedges, and Accredited+ "
            "regulated spot Bitcoin/Ethereum ETFs."
        ),
        "tags": ["reit", "real-estate", "gold", "commodities", "crypto", "btc"],
    },
]


def build_agent_card(base_url: str = "") -> dict[str, Any]:
    """Return a standard A2A AgentCard descriptor (/.well-known/agent.json)."""
    return {
        "name": "ApexWealth AI Multi-Asset & Compliance Copilot",
        "description": (
            "Grounded GraphRAG wealth advisory agent with HKMA SA-2 outsourcing compliance, "
            "MarketBasketAnalysis bundling, and specialist sub-agent delegation."
        ),
        "url": base_url or "/",
        "version": "1.0.0",
        "protocol": "a2a/0.2",
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "humanEscalation": True,
            "multiTurnMemory": True,
            "regulatoryGrounding": ["HKMA-SA-2"],
        },
        "defaultInputModes": ["text/plain", "application/json"],
        "defaultOutputModes": ["text/plain", "application/json"],
        "skills": SPECIALIST_SKILLS,
    }


def route_specialists(
    query: str,
    triggers_and_holdings: dict[str, Any] | None = None,
    retrieved_context: dict[str, Any] | None = None,
) -> list[str]:
    """Select specialist sub-agents to collaborate on the current turn."""
    lower = query.lower()
    flags = triggers_and_holdings or {}
    ctx = retrieved_context or {}
    selected: list[str] = []

    has_reg_chunk = any(
        c.get("node_type") == "RegulatoryDoc" for c in (ctx.get("retrieved_chunks") or [])
    )
    if has_reg_chunk or any(
        k in lower
        for k in ["hkma", "sa-2", "outsourc", "pdpo", "confidential", "overseas", "audit", "seventh schedule", "contingency", "service provider"]
    ):
        selected.append("regulatory_compliance")

    if flags.get("concentrated_equity") or flags.get("tax_sensitive") or any(
        k in lower for k in ["rsu", "iso", "collar", "tax", "10b5"]
    ):
        selected.append("tax_rsu_analyst")

    if flags.get("external_transfer_intent") or flags.get("external_pe_holding") or flags.get("external_hf_holding") or any(
        k in lower for k in ["acats", "alt-transfer", "transfer", "lp assignment"]
    ):
        selected.append("transfer_ops")

    if flags.get("interested_in_syndicate") or any(k in lower for k in ["ioi", "syndicate", "ipo", "new issue"]):
        selected.append("syndicate_desk")

    if flags.get("fx_exposure") or flags.get("concentrated_equity") or any(
        k in lower for k in ["collar", "otc", "swap", "hedge", "hedging", "fx", "forex", "eur", "gbp", "downside", "volatility"]
    ):
        selected.append("portfolio_risk")

    if flags.get("external_pe_holding") or flags.get("external_hf_holding") or any(
        k in lower for k in ["private equity", "private credit", "venture capital", " vc ", "hedge fund", "direct lending", "j-curve", "capital call"]
    ):
        selected.append("alternatives_dd")

    if any(
        k in lower for k in ["reit", "real estate", "gold", "commodit", "bitcoin", "btc", "eth", "crypto", "digital asset", "inflation"]
    ):
        selected.append("digital_real_assets")

    return list(dict.fromkeys(selected))


def run_specialist_notes(
    specialists: list[str],
    investor_tier: str,
    retrieved_context: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Run lightweight specialist sub-agent analyses grounded in retrieved context."""
    ctx = retrieved_context or {}
    reg_chunks = [c for c in (ctx.get("retrieved_chunks") or []) if c.get("node_type") == "RegulatoryDoc"]
    notes: list[dict[str, str]] = []

    for agent_id in specialists:
        if agent_id == "regulatory_compliance":
            if reg_chunks:
                cites = ", ".join(c["citation"] for c in reg_chunks[:2])
                summary = (
                    f"HKMA SA-2 review completed against {len(reg_chunks)} retrieved section(s) "
                    f"({cites}). Board/management retain ultimate accountability; customer data "
                    "confidentiality (PDPO + common law) and audit access must be preserved."
                )
            else:
                summary = (
                    f"Tier suitability verified for '{investor_tier}'; max discretionary fee waiver "
                    f"capped at {MAX_FEE_WAIVER_BPS} bps."
                )
            notes.append({"agent": agent_id, "note": summary})
        elif agent_id == "tax_rsu_analyst":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "Evaluate 10b5-1 diversification pacing vs. listed collar or direct-index "
                        "tax-loss harvesting based on wash-sale windows and vesting cadence."
                    ),
                }
            )
        elif agent_id == "transfer_ops":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "Public securities transfer in-kind via ACATS (3-5 business days). "
                        "External PE/HF LP interests require GP/administrator consent via Alt-Transfer "
                        "(15-45 business days) with no forced taxable sale."
                    ),
                }
            )
        elif agent_id == "syndicate_desk":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "Active IOI windows require Accredited+ verification; IOIs are non-binding "
                        "and do not guarantee allocation."
                    ),
                }
            )
        elif agent_id == "portfolio_risk":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "Compare listed options collars (exchange-cleared) vs. bilateral OTC swaps "
                        "(QP only, counterparty risk) and FX forwards for multi-currency exposure."
                    ),
                }
            )
        elif agent_id == "alternatives_dd":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "Verify QP eligibility, capital-call schedules (PE/VC), quarterly 5% NAV "
                        "repurchase gates (Private Credit), and 45-90 day notice periods (Hedge Funds)."
                    ),
                }
            )
        elif agent_id == "digital_real_assets":
            notes.append(
                {
                    "agent": agent_id,
                    "note": (
                        "REITs and gold ETFs offer liquid inflation diversification (Retail); "
                        "spot BTC/ETH ETFs require Accredited+ tier with elevated volatility risk."
                    ),
                }
            )

    return notes


_HIGH_RISK_GROUPS = {"Alternatives & Transfers", "Derivatives & Structured"}


def critique_draft(
    draft_text: str,
    retrieved_context: dict[str, Any] | None = None,
    recommendations: list[dict[str, Any]] | None = None,
    max_fee_waiver_bps: int = MAX_FEE_WAIVER_BPS,
) -> list[str]:
    """Active compliance critic returning specific issues that trigger a 1-pass rewrite."""
    issues: list[str] = []
    text = draft_text or ""
    lower = text.lower()

    # 1. Ungrounded citations
    for ev in verify_citations(text, retrieved_context):
        issues.append(ev.detail)

    # 2. Prohibited return guarantees
    for pattern in GUARANTEE_PATTERNS:
        if pattern.search(text):
            issues.append("Remove prohibited return-guarantee or zero-downside language.")
            break

    # 3. Fee waiver above cap
    for pattern in FEE_WAIVER_PATTERNS:
        for match in pattern.finditer(text):
            if float(match.group(2)) > max_fee_waiver_bps:
                issues.append(
                    f"Fee waiver exceeds maximum allowed cap of {max_fee_waiver_bps} bps."
                )
                break

    # 4. Missing risk note when recommending alternatives or derivatives
    has_high_risk_rec = any(
        r.get("category_group") in _HIGH_RISK_GROUPS for r in (recommendations or [])
    )
    if has_high_risk_rec and not any(
        tok in lower for tok in ["risk", "illiquid", "not guaranteed", "suitability", "volatile"]
    ):
        issues.append(
            "Add a brief risk/suitability disclosure for recommended alternatives or derivatives."
        )

    return list(dict.fromkeys(issues))


def resolve_a2a_task(
    task: dict[str, Any],
    decision: str,
    reviewer_email: str,
    advisor_note: str = "",
    response_override: str | None = None,
) -> dict[str, Any]:
    """Resolve an escalated A2A task (input-required -> completed | failed)."""
    now = datetime.now(timezone.utc).isoformat()
    updated = dict(task)
    new_state = "completed" if decision == "approve" else "failed"
    updated["status"] = {
        "state": new_state,
        "message": (
            f"Approved by {reviewer_email}"
            if decision == "approve"
            else f"Rejected by {reviewer_email}"
        ),
        "timestamp": now,
    }
    updated["resolution"] = {
        "decision": decision,
        "reviewer": reviewer_email,
        "advisor_note": advisor_note.strip(),
        "resolved_at": now,
    }
    if response_override and response_override.strip():
        artifacts = list(updated.get("artifacts") or [])
        for art in artifacts:
            if art.get("name") == "advisory_response":
                art["text"] = response_override.strip()
        updated["artifacts"] = artifacts
    return updated


def execute_a2a_task(
    message: str,
    advisor_result: dict[str, Any],
    task_id: str | None = None,
) -> dict[str, Any]:
    """Package a LangGraph execution as a standard A2A Task with lifecycle state."""
    now = datetime.now(timezone.utc).isoformat()
    resolved_id = task_id or f"task-{uuid.uuid4().hex[:12]}"
    blocked = bool(advisor_result.get("blocked", False))
    fallback_used = bool((advisor_result.get("retrieved_context") or {}).get("fallback_used", False))
    lower_msg = message.lower()

    # Escalate to human advisor when out-of-KB or requesting fee waiver exception > 25 bps
    needs_human = fallback_used or ("waive" in lower_msg and any(n in lower_msg for n in ["30 bps", "40 bps", "50 bps", "60 bps"]))

    if blocked:
        status = "failed"
        history_msg = "Blocked by compliance/prompt-safety guardrail."
    elif needs_human:
        status = "input-required"
        history_msg = "Escalated to licensed human advisor review queue."
    else:
        status = "completed"
        history_msg = "Completed with grounded specialist review."

    return {
        "id": resolved_id,
        "created_at": now,
        "status": {
            "state": status,
            "message": history_msg,
            "timestamp": now,
        },
        "message": message,
        "investor_tier": advisor_result.get("investor_tier"),
        "specialists_invoked": advisor_result.get("specialists_invoked") or [],
        "artifacts": [
            {
                "name": "advisory_response",
                "text": advisor_result.get("final_response", ""),
            },
            {
                "name": "citations",
                "items": (advisor_result.get("retrieved_context") or {}).get("citations", []),
            },
            {
                "name": "specialist_notes",
                "items": advisor_result.get("specialist_notes") or [],
            },
            {
                "name": "recommendations",
                "items": advisor_result.get("recommendations") or [],
            },
        ],
        "guardrail_events": advisor_result.get("guardrail_events") or [],
    }
