"""GraphRAG tests: NetworkX wealth graph, 2-hop retriever, citations, and fallback."""

from __future__ import annotations

from pathlib import Path

from agent.graph import run_advisor
from services.graph_kb import build_wealth_graph, load_wealth_graph
from services.mkt_bskt_anlys_engine import is_tier_eligible
from services.openrouter_client import OpenRouterClient
from services.rag_retriever import GraphRAGRetriever


def test_wealth_graph_schema_and_serialization(tmp_path: Path) -> None:
    out_file = tmp_path / "wealth_graph.json"
    g = build_wealth_graph(output_path=out_file)
    assert out_file.exists()

    reloaded = load_wealth_graph(out_file)
    assert reloaded.number_of_nodes() == g.number_of_nodes()
    assert reloaded.number_of_edges() == g.number_of_edges()

    node_types = {d.get("node_type") for _, d in reloaded.nodes(data=True)}
    assert {"AssetClass", "InvestorTier", "LifeTrigger", "ProductSKU", "SyndicateDeal", "TransferChannel"}.issubset(node_types)

    counts = {}
    for _, d in reloaded.nodes(data=True):
        t = d.get("node_type")
        counts[t] = counts.get(t, 0) + 1
    assert counts["AssetClass"] == 12
    assert counts["InvestorTier"] == 3
    assert counts["LifeTrigger"] == 5
    assert counts["ProductSKU"] == 12
    assert counts["SyndicateDeal"] == 2

    edge_types = {d.get("edge_type") for _, _, d in reloaded.edges(data=True)}
    assert {
        "ELIGIBLE_FOR",
        "HEDGES_AGAINST",
        "COMMONLY_BUNDLED_WITH",
        "TRANSFERABLE_VIA",
        "OPEN_SYNDICATE_WINDOW",
    }.issubset(edge_types)


def test_retriever_respects_tier_and_returns_citations() -> None:
    retriever = GraphRAGRetriever(client=OpenRouterClient(mock_mode=True))

    retail = retriever.retrieve(
        query="I have vesting RSUs and concentrated stock, how do I hedge or diversify?",
        investor_tier="Retail",
        triggers_and_holdings={"concentrated_equity": True},
        top_k=4,
    )
    assert retail["fallback_used"] is False
    assert "RSU_Vest" in retail["matched_triggers"]
    assert len(retail["retrieved_chunks"]) > 0
    assert len(retail["citations"]) == len(retail["retrieved_chunks"])
    assert all(c.startswith("[Source: ") for c in retail["citations"])
    assert len(retail["proactive_prompts"]) >= 1
    for chunk in retail["retrieved_chunks"]:
        assert is_tier_eligible("Retail", chunk["min_investor_tier"])

    qp = retriever.retrieve(
        query="I want to transfer an external private equity fund and hedge fund.",
        investor_tier="Qualified_Purchaser",
        triggers_and_holdings={"external_pe_holding": True, "external_transfer_intent": True},
        top_k=4,
    )
    assert qp["fallback_used"] is False
    assert "External_PE_HF_Holdings" in qp["matched_triggers"]
    assert any("Alt-Transfer" in c["text"] or "TRANSFERABLE_VIA" in c["text"] for c in qp["retrieved_chunks"])


def test_retriever_and_graph_out_of_kb_fallback() -> None:
    retriever = GraphRAGRetriever(client=OpenRouterClient(mock_mode=True))
    out = retriever.retrieve(
        query="What is the best recipe for sourdough pizza dough?",
        investor_tier="Retail",
        triggers_and_holdings={},
    )
    assert out["fallback_used"] is True
    assert out["retrieved_chunks"] == []
    assert "licensed advisor" in out["fallback_message"].lower()

    res = run_advisor(
        user_message="What is the best recipe for sourdough pizza dough?",
        portfolio_context={"investor_tier": "Retail"},
        client=OpenRouterClient(mock_mode=True),
    )
    assert res["blocked"] is False
    assert res["recommendations"] == []
    assert "unavailable" in res["final_response"].lower()
    assert "licensed advisor" in res["final_response"].lower()
