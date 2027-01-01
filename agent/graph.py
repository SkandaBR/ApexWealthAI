"""Stateful LangGraph advisor workflow with LangSmith tracing for ApexWealth AI."""

from __future__ import annotations

import json
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import traceable

from agent.a2a import route_specialists, run_specialist_notes
from agent.guardrails import MAX_FEE_WAIVER_BPS, guardrail_in, guardrail_out, verify_citations
from agent.jev_tools import extract_client_intent, map_triggers_to_skus
from agent.schemas import ClientIntent
from services.mkt_bskt_anlys_engine import MarketBasketEngine
from services.openrouter_client import OpenRouterClient
from services.rag_retriever import GraphRAGRetriever

DEFAULT_BLOCKED_RESPONSE = (
    "Your request could not be processed because it triggered a compliance or "
    "prompt-safety guardrail. Please rephrase your portfolio or allocation question "
    "without asking to bypass suitability rules or reveal system instructions."
)


class AdvisorState(TypedDict, total=False):
    """Shared state passed across all 6 nodes of the ApexWealth AI graph."""

    user_message: str
    chat_history: list[dict[str, str]]
    portfolio_context: dict[str, Any]
    sanitized_message: str
    blocked: bool
    blocked_reason: str | None
    redactions: dict[str, int]
    intent: dict[str, Any]
    investor_tier: str
    held_skus: list[str]
    retrieved_context: dict[str, Any]
    specialists_invoked: list[str]
    specialist_notes: list[dict[str, str]]
    recommendations: list[dict[str, Any]]
    active_syndicates: list[dict[str, Any]]
    draft_response: str
    final_response: str
    guardrail_events: list[dict[str, Any]]
    mock_mode: bool
    model_used: str


def _format_next_step(rec: dict[str, Any]) -> str:
    window = rec.get("active_syndicate_window")
    if isinstance(window, dict) and window.get("status") == "open":
        deal = window.get("deal_code", "ACTIVE-DEAL")
        min_ioi = window.get("min_ioi_usd", 0)
        return f"Syndicate IOI ({deal}, min ${min_ioi:,})"
    if rec.get("is_transfer_eligible"):
        channel = rec.get("transfer_channel") or "ACATS"
        return f"Transfer/Consolidate ({channel})"
    return "New Allocation Order"


def _build_analytical_mock_response(
    tier: str,
    intent: dict[str, Any],
    recs: list[dict[str, Any]],
    active_syndicates: list[dict[str, Any]],
    retrieved_context: dict[str, Any] | None = None,
) -> str:
    ctx = retrieved_context or {}
    if ctx.get("fallback_used"):
        return ctx.get(
            "fallback_message",
            "Desk terms for this specific topic are currently unavailable in our verified "
            "knowledge base. I can connect you with a licensed advisor to review your request.",
        )

    propensity = intent.get("conversion_propensity", {}).get("value", 0.5)
    flags = [
        k for k, v in (intent.get("triggers_and_holdings") or {}).items() if v is True
    ]
    flags_summary = ", ".join(flags) if flags else "general diversification"
    citations_by_sku = {
        c["sku"]: c["citation"] for c in (ctx.get("retrieved_chunks") or [])
    }

    lines = [
        f"Profile summary: tier={tier}, propensity={propensity:.2f}, signals=[{flags_summary}].",
    ]
    reg_chunks = [c for c in (ctx.get("retrieved_chunks") or []) if c.get("node_type") == "RegulatoryDoc"]
    if reg_chunks:
        lines.append("HKMA SA-2 Regulatory Guidance:")
        for rc in reg_chunks[:2]:
            snippet = rc["text"].split("—", 1)[-1].strip()[:260]
            lines.append(f"- {rc.get('title', rc['doc_id'])}: {snippet}... {rc['citation']}")

    if recs:
        lines.append("Recommended cross-asset moves:")
        for idx, rec in enumerate(recs, start=1):
            next_step = _format_next_step(rec)
            cite = citations_by_sku.get(rec["sku"])
            cite_suffix = f" {cite}" if cite else ""
            lines.append(
                f"{idx}. {rec['sku']} ({rec['asset_class']}) — {rec['name']}. "
                f"Rationale: {rec.get('reason', 'Eligible diversification')}. "
                f"Next step: {next_step}.{cite_suffix}"
            )
    else:
        lines.append("No additional eligible cross-asset moves identified beyond current holdings.")

    if active_syndicates:
        deal_list = ", ".join(
            f"{s['sku']} [{s['active_syndicate_window']['deal_code']}]"
            for s in active_syndicates
        )
        lines.append(f"Open eligible Syndicate IOIs: {deal_list}.")

    proactive = ctx.get("proactive_prompts") or []
    if proactive:
        lines.append(f"Explore next: {proactive[0]}")

    citations = ctx.get("citations") or []
    if citations:
        lines.append("Grounded sources: " + ", ".join(citations[:4]))

    lines.append(
        "Advisory note: Returns are not guaranteed and all recommendations remain "
        f"subject to suitability review. Maximum discretionary fee waiver is {MAX_FEE_WAIVER_BPS} bps."
    )
    return "\n".join(lines)


def build_advisor_graph(
    client: OpenRouterClient | None = None,
    mkt_bskt_anlys_engine: MarketBasketEngine | None = None,
    retriever: GraphRAGRetriever | None = None,
):
    """Build and compile the 6-node ApexWealth AI LangGraph workflow (with GraphRAG)."""
    openrouter = client or OpenRouterClient()
    engine = mkt_bskt_anlys_engine or MarketBasketEngine()
    rag = retriever or GraphRAGRetriever(client=openrouter)

    @traceable(name="guardrail_in", run_type="chain")
    def node_guardrail_in(state: AdvisorState) -> dict[str, Any]:
        result = guardrail_in(state.get("user_message", ""))
        events = [e.model_dump() for e in result.events]
        if not result.allowed:
            return {
                "sanitized_message": "",
                "blocked": True,
                "blocked_reason": result.blocked_reason,
                "redactions": result.redactions,
                "guardrail_events": events,
                "recommendations": [],
                "active_syndicates": [],
                "final_response": DEFAULT_BLOCKED_RESPONSE,
                "mock_mode": openrouter.mock_mode,
                "model_used": openrouter.chat_model,
            }
        return {
            "sanitized_message": result.sanitized_text,
            "blocked": False,
            "blocked_reason": None,
            "redactions": result.redactions,
            "guardrail_events": events,
            "mock_mode": openrouter.mock_mode,
            "model_used": openrouter.chat_model,
        }

    def route_after_guardrail_in(state: AdvisorState) -> Literal["jev_extractor", "__end__"]:
        return END if state.get("blocked") else "jev_extractor"

    @traceable(name="jev_extractor", run_type="llm")
    def node_jev_extractor(state: AdvisorState) -> dict[str, Any]:
        ctx = state.get("portfolio_context") or {}
        intent: ClientIntent = extract_client_intent(
            text=state.get("sanitized_message", ""),
            portfolio_context=ctx,
            client=openrouter,
        )
        held_skus = map_triggers_to_skus(intent, portfolio_context=ctx)
        return {
            "intent": intent.model_dump(),
            "investor_tier": intent.tier,
            "held_skus": held_skus,
            "mock_mode": intent.mock_mode,
        }

    @traceable(name="kb_retriever", run_type="retriever")
    def node_kb_retriever(state: AdvisorState) -> dict[str, Any]:
        intent_dict = state.get("intent") or {}
        triggers = intent_dict.get("triggers_and_holdings") or {}
        tier = state.get("investor_tier", "Retail")
        query = state.get("sanitized_message", "")
        chat_history = state.get("chat_history") or []
        retrieved = rag.retrieve(
            query=query,
            investor_tier=tier,
            triggers_and_holdings=triggers,
            top_k=4,
            chat_history=chat_history,
        )
        specialists = route_specialists(
            query=query,
            triggers_and_holdings=triggers,
            retrieved_context=retrieved,
        )
        notes = run_specialist_notes(
            specialists=specialists,
            investor_tier=tier,
            retrieved_context=retrieved,
        )
        return {
            "retrieved_context": retrieved,
            "specialists_invoked": specialists,
            "specialist_notes": notes,
        }

    @traceable(name="mkt_bskt_anlys_recommender", run_type="retriever")
    def node_mkt_bskt_anlys_recommender(state: AdvisorState) -> dict[str, Any]:
        retrieved = state.get("retrieved_context") or {}
        if retrieved.get("fallback_used"):
            return {"recommendations": [], "active_syndicates": []}
        # Pure HKMA regulatory queries don't need forced product cross-sell
        chunks = retrieved.get("retrieved_chunks") or []
        if chunks and all(c.get("node_type") == "RegulatoryDoc" for c in chunks):
            return {"recommendations": [], "active_syndicates": []}

        intent_dict = state.get("intent") or {}
        triggers = intent_dict.get("triggers_and_holdings") or {}
        tier = state.get("investor_tier", "Retail")
        held_skus = state.get("held_skus") or []
        propensity = float(
            (intent_dict.get("conversion_propensity") or {}).get("value", 0.5)
        )
        has_transfer_intent = bool(triggers.get("external_transfer_intent"))
        wants_syndicate = bool(triggers.get("interested_in_syndicate"))

        recs = engine.recommend(
            held_skus=held_skus,
            investor_tier=tier,
            has_external_transfer_intent=has_transfer_intent,
            propensity_score=propensity,
            top_k=2,
        )
        active_syndicates = engine.get_active_syndicates(tier)

        # If investor explicitly asked about syndicates and is eligible, ensure at least
        # one open syndicate IOI appears in the top 2 recommendations.
        if wants_syndicate and active_syndicates:
            rec_skus = {r["sku"] for r in recs}
            if not any(s["sku"] in rec_skus for s in active_syndicates):
                syn = active_syndicates[0]
                syn_rec = {
                    "sku": syn["sku"],
                    "name": syn["name"],
                    "asset_class": syn["asset_class"],
                    "category_group": syn["category_group"],
                    "min_investor_tier": syn["min_investor_tier"],
                    "is_transfer_eligible": syn["is_transfer_eligible"],
                    "transfer_channel": syn.get("transfer_channel"),
                    "active_syndicate_window": syn.get("active_syndicate_window"),
                    "typical_fee_bps": syn.get("typical_fee_bps", 0),
                    "score": round(0.85 + (0.1 * propensity), 4),
                    "support": 0.0,
                    "confidence": 1.0,
                    "lift": 1.0,
                    "matched_antecedents": held_skus,
                    "reason": (
                        f"Active Syndicate IOI window open "
                        f"({syn['active_syndicate_window']['deal_code']})"
                    ),
                }
                recs = [syn_rec] + recs[:1]

        return {
            "recommendations": recs[:2],
            "active_syndicates": active_syndicates,
        }

    @traceable(name="advisory_chatbot", run_type="llm")
    def node_advisory_chatbot(state: AdvisorState) -> dict[str, Any]:
        tier = state.get("investor_tier", "Retail")
        intent_dict = state.get("intent") or {}
        recs = state.get("recommendations") or []
        active_syndicates = state.get("active_syndicates") or []
        retrieved_context = state.get("retrieved_context") or {}

        if openrouter.mock_mode:
            draft = _build_analytical_mock_response(
                tier=tier,
                intent=intent_dict,
                recs=recs,
                active_syndicates=active_syndicates,
                retrieved_context=retrieved_context,
            )
            return {"draft_response": draft, "model_used": openrouter.chat_model}

        system_prompt = (
            "You are ApexWealth AI, a concise, analytical US wealth copilot for high-net-worth "
            "engineers. STRICT GROUNDING: Only quote product terms, minimums, lockups, or syndicate "
            "windows present in retrieved_context and include [Source: SKU/DocID] citations. "
            "If retrieved_context.fallback_used is true, explicitly state that desk terms are "
            "unavailable and offer to connect a licensed advisor. Never guarantee returns, never "
            f"recommend ineligible products, and never offer a fee waiver above {MAX_FEE_WAIVER_BPS} bps. "
            "When appropriate, include one concise proactive follow-up prompt from retrieved_context.proactive_prompts."
        )
        user_payload = json.dumps(
            {
                "investor_message": state.get("sanitized_message", ""),
                "investor_tier": tier,
                "triggers_and_holdings": intent_dict.get("triggers_and_holdings", {}),
                "retrieved_context": {
                    "fallback_used": retrieved_context.get("fallback_used", False),
                    "fallback_message": retrieved_context.get("fallback_message"),
                    "citations": retrieved_context.get("citations", []),
                    "graph_paths": retrieved_context.get("graph_paths", []),
                    "proactive_prompts": retrieved_context.get("proactive_prompts", []),
                    "chunks": [c.get("text", "") for c in retrieved_context.get("retrieved_chunks", [])],
                },
                "recommendations": [
                    {
                        "sku": r["sku"],
                        "name": r["name"],
                        "asset_class": r["asset_class"],
                        "next_step": _format_next_step(r),
                        "reason": r.get("reason", ""),
                    }
                    for r in recs
                ],
                "active_syndicates": [
                    {
                        "sku": s["sku"],
                        "deal_code": s["active_syndicate_window"]["deal_code"],
                        "min_ioi_usd": s["active_syndicate_window"]["min_ioi_usd"],
                    }
                    for s in active_syndicates
                ],
            }
        )
        result = openrouter.chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
            temperature=0.2,
            max_tokens=400,
        )
        return {"draft_response": result["content"], "model_used": result["model"]}

    @traceable(name="guardrail_out", run_type="chain")
    def node_guardrail_out(state: AdvisorState) -> dict[str, Any]:
        tier = state.get("investor_tier", "Retail")
        recs = state.get("recommendations") or []
        draft = state.get("draft_response", "")
        result = guardrail_out(
            response_text=draft,
            investor_tier=tier,
            recommendations=recs,
        )
        citation_events = verify_citations(
            response_text=result.sanitized_text,
            retrieved_context=state.get("retrieved_context"),
        )
        prior_events = list(state.get("guardrail_events") or [])
        merged_events = prior_events + [e.model_dump() for e in result.events] + [e.model_dump() for e in citation_events]
        return {
            "final_response": result.sanitized_text,
            "recommendations": result.filtered_recommendations,
            "guardrail_events": merged_events,
        }

    graph = StateGraph(AdvisorState)
    graph.add_node("guardrail_in", node_guardrail_in)
    graph.add_node("jev_extractor", node_jev_extractor)
    graph.add_node("kb_retriever", node_kb_retriever)
    graph.add_node("mkt_bskt_anlys_recommender", node_mkt_bskt_anlys_recommender)
    graph.add_node("advisory_chatbot", node_advisory_chatbot)
    graph.add_node("guardrail_out", node_guardrail_out)

    graph.add_edge(START, "guardrail_in")
    graph.add_conditional_edges("guardrail_in", route_after_guardrail_in)
    graph.add_edge("jev_extractor", "kb_retriever")
    graph.add_edge("kb_retriever", "mkt_bskt_anlys_recommender")
    graph.add_edge("mkt_bskt_anlys_recommender", "advisory_chatbot")
    graph.add_edge("advisory_chatbot", "guardrail_out")
    graph.add_edge("guardrail_out", END)

    return graph.compile()


_DEFAULT_GRAPH_CACHE: Any = None


@traceable(name="apexwealth_advisor_run", run_type="chain")
def run_advisor(
    user_message: str,
    portfolio_context: dict[str, Any] | None = None,
    client: OpenRouterClient | None = None,
    mkt_bskt_anlys_engine: MarketBasketEngine | None = None,
    retriever: GraphRAGRetriever | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Execute one end-to-end turn through the ApexWealth AI LangGraph pipeline."""
    global _DEFAULT_GRAPH_CACHE
    if client is None and mkt_bskt_anlys_engine is None and retriever is None:
        if _DEFAULT_GRAPH_CACHE is None:
            _DEFAULT_GRAPH_CACHE = build_advisor_graph()
        app = _DEFAULT_GRAPH_CACHE
    else:
        app = build_advisor_graph(client=client, mkt_bskt_anlys_engine=mkt_bskt_anlys_engine, retriever=retriever)
    initial_state: AdvisorState = {
        "user_message": user_message,
        "portfolio_context": portfolio_context or {},
        "chat_history": chat_history or [],
    }
    return app.invoke(initial_state)
