"""Lightweight NetworkX GraphDB knowledge base for ApexWealth AI GraphRAG."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx

from services.mkt_bskt_anlys_engine import TIER_RANK, is_tier_eligible, load_catalog
from services.pdf_ingest import load_regulatory_chunks

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_GRAPH_PATH = DEFAULT_DATA_DIR / "wealth_graph.json"

LIFE_TRIGGERS: dict[str, dict[str, Any]] = {
    "IPO_Lockup_Expiry": {
        "label": "IPO Lockup Expiry",
        "description": "Upcoming post-IPO lockup release creating concentrated equity liquidity and tax planning needs.",
    },
    "RSU_Vest": {
        "label": "RSU Vesting Event",
        "description": "Recurring tech RSU or ISO vesting requiring automated diversification, 10b5-1 pacing, or hedging.",
    },
    "Concentrated_Stock": {
        "label": "Concentrated Single-Stock Exposure",
        "description": "Single-stock position exceeding 15-20% of liquid net worth seeking downside protection.",
    },
    "Idle_Cash": {
        "label": "Idle Cash & Liquidity",
        "description": "Unallocated cash seeking Treasury/corporate bond yield, structured notes, or syndicate IOIs.",
    },
    "External_PE_HF_Holdings": {
        "label": "External PE / Hedge Fund Holdings",
        "description": "Off-platform Private Equity LP interests or Hedge Fund positions eligible for consolidated transfers.",
    },
}

TRANSFER_CHANNELS: dict[str, dict[str, str]] = {
    "ACATS": {
        "label": "ACATS Transfer",
        "timeline": "3-5 business days (in-kind, no forced taxable liquidation)",
        "workflow": "Submit receiving account info, matching registration title, and recent statement; shares transfer in kind preserving cost basis.",
    },
    "Alt-Transfer": {
        "label": "LP Assignment / In-Kind Alt Transfer",
        "timeline": "15-45 business days depending on GP/administrator approval",
        "workflow": "Initiate GP/fund administrator consent packet, verify QP status, execute custodial re-registration or LP assignment with no forced sale.",
    },
}

# Verifiable desk notes, doc IDs, lockup & risk disclosures per SKU
SKU_DESK_NOTES: dict[str, dict[str, Any]] = {
    "EQ-US-CORE": {
        "doc_id": "DESK-EQ-01",
        "min_investment_usd": 25000,
        "lockup": "Daily liquidity (subject to 10b5-1 trading windows if insider).",
        "desk_note": "Supports single-stock RSU/ISO management, tax-lot harvesting, and 10b5-1 diversification schedules.",
        "risk_disclosure": "Equity investments carry market risk; single-stock concentration increases drawdown volatility.",
    },
    "MF-TAX-IDX": {
        "doc_id": "DESK-MF-01",
        "min_investment_usd": 10000,
        "lockup": "Daily NAV liquidity.",
        "desk_note": "Low-turnover institutional-share mutual funds optimized to minimize capital gains distributions.",
        "risk_disclosure": "Mutual fund share prices fluctuate with underlying markets; past tax efficiency does not guarantee future results.",
    },
    "ETF-DIRECT-IDX": {
        "doc_id": "DESK-ETF-01",
        "min_investment_usd": 25000,
        "lockup": "Intraday exchange liquidity.",
        "desk_note": "Direct-indexed & factor ETFs with automated tax-loss harvesting sleeves to offset RSU/equity gains.",
        "risk_disclosure": "Tracking error and wash-sale rules apply; tax-loss harvesting value varies with individual tax brackets.",
    },
    "FI-CORP-LADDER": {
        "doc_id": "DESK-FI-01",
        "min_investment_usd": 50000,
        "lockup": "Staged maturities (typically 1-10 years); secondary market saleable.",
        "desk_note": "Custom-maturity US Treasury and investment-grade corporate bond ladders for steady yield.",
        "risk_disclosure": "Subject to interest-rate, credit, and reinvestment risk; corporate bonds carry credit spread and downgrade risk.",
    },
    "FX-SPOT-FWD": {
        "doc_id": "DESK-FX-01",
        "min_investment_usd": 100000,
        "lockup": "Settlement T+2 (spot) or contractual forward maturity (30-365 days).",
        "desk_note": "Spot and forward FX hedging for cross-border compensation, international equity, and multi-currency liabilities.",
        "risk_disclosure": "FX forwards carry counterparty credit risk and can limit upside if the hedged currency strengthens.",
    },
    "OPT-COLLAR-US": {
        "doc_id": "DESK-OPT-01",
        "min_investment_usd": 50000,
        "lockup": "Exchange-listed; closeable on any trading day before expiration.",
        "desk_note": "Listed protective puts, covered calls, and zero-cost collars to bound downside on concentrated tech equity.",
        "risk_disclosure": "Options involve significant risk; covered calls cap upside participation and constructive-sale rules may apply.",
    },
    "OTC-SWAP-COLLAR": {
        "doc_id": "DESK-OTC-01",
        "min_investment_usd": 1000000,
        "lockup": "Bilateral contract term (typically 1-3 years); early unwind subject to mark-to-market cost.",
        "desk_note": "Bespoke OTC zero-cost collars, variable prepaid forwards, and total return swaps for ultra-concentrated stock.",
        "risk_disclosure": "Qualified Purchasers only; OTC derivatives carry bilateral counterparty, illiquidity, and tax-recharacterization risk.",
    },
    "SP-AUTOCALL-EQ": {
        "doc_id": "DESK-SP-01",
        "min_investment_usd": 50000,
        "lockup": "Hold-to-maturity oriented (1-5 years); limited secondary liquidity.",
        "desk_note": "Issuer-backed autocallable and principal-buffered structured notes pairing coupon yield with downside protection barriers.",
        "risk_disclosure": "Subject to issuer credit risk; principal is NOT guaranteed if the downside barrier is breached at maturity.",
    },
    "HF-MULTISTRAT": {
        "doc_id": "DESK-HF-01",
        "min_investment_usd": 500000,
        "lockup": "Quarterly/semi-annual redemption gates with 45-90 day notice period.",
        "desk_note": "Market-neutral and multi-strategy hedge fund access supporting new subscriptions and in-kind Alt-Transfer consolidation.",
        "risk_disclosure": "Qualified Purchasers only; illiquid investment with performance fees, leverage risk, and limited transparency.",
    },
    "PE-AI-GROWTH": {
        "doc_id": "DESK-PE-01",
        "min_investment_usd": 250000,
        "lockup": "Long-duration (7-10 year fund life); capital calls over 3-5 year commitment period.",
        "desk_note": "Late-stage tech and buyout PE commitments plus secondary/custodial LP interest transfers preserving existing positions.",
        "risk_disclosure": "Qualified Purchasers only; highly illiquid with J-curve drag, capital call obligations, and no guarantee of distributions.",
    },
    "SYN-EQ-IPO-IOI": {
        "doc_id": "DESK-SYN-EQ-01",
        "min_investment_usd": 50000,
        "lockup": "Primary offering allocation; check deal-specific lockup/flipping policies.",
        "desk_note": "Indication of Interest (IOI) capture for active technology IPO and follow-on equity syndicate allocations.",
        "risk_disclosure": "IOIs are non-binding and do not guarantee allocation; newly public equities carry elevated volatility.",
    },
    "SYN-FI-IG-IOI": {
        "doc_id": "DESK-SYN-FI-01",
        "min_investment_usd": 100000,
        "lockup": "Primary issue settlement T+2 to T+5; secondary market liquidity varies.",
        "desk_note": "Indication of Interest (IOI) capture for investment-grade corporate and sovereign syndicate bond new issues.",
        "risk_disclosure": "IOIs do not guarantee allocation; bonds remain subject to interest-rate, spread, and credit downgrade risk.",
    },
    "PC-DIRECT-LEND": {
        "doc_id": "DESK-PC-01",
        "min_investment_usd": 250000,
        "lockup": "Quarterly repurchase offers (typically capped at 5% of NAV); semi-liquid.",
        "desk_note": "Floating-rate senior secured direct lending private credit targeting steady income; supports Alt-Transfer.",
        "risk_disclosure": "Qualified Purchasers only; subject to borrower default, illiquidity, and leverage risks.",
    },
    "VC-TECH-LATE": {
        "doc_id": "DESK-VC-01",
        "min_investment_usd": 250000,
        "lockup": "Long-duration (8-12 year fund life); capital calls over 3-4 years.",
        "desk_note": "Late-stage Series C+ venture capital commitments plus secondary LP interest transfers.",
        "risk_disclosure": "Qualified Purchasers only; high loss-of-principal risk, zero interim liquidity, and valuation lag.",
    },
    "RE-CORE-REIT": {
        "doc_id": "DESK-RE-01",
        "min_investment_usd": 10000,
        "lockup": "Intraday exchange liquidity (public REITs).",
        "desk_note": "Diversified industrial, residential, and data-center REIT exposure for income and inflation hedge.",
        "risk_disclosure": "Real estate equities fluctuate with interest rates, occupancy, and credit conditions.",
    },
    "CMD-GOLD-ETF": {
        "doc_id": "DESK-CMD-01",
        "min_investment_usd": 5000,
        "lockup": "Intraday exchange liquidity.",
        "desk_note": "Physical-backed gold and broad commodity ETF hedge against inflation and macro drawdowns.",
        "risk_disclosure": "Commodities generate no yield and can experience sharp price volatility.",
    },
    "DIG-BTC-ETF": {
        "doc_id": "DESK-DIG-01",
        "min_investment_usd": 10000,
        "lockup": "Intraday exchange liquidity (regulated spot ETFs).",
        "desk_note": "Accredited+ regulated spot Bitcoin/Ethereum ETF allocation with institutional custody.",
        "risk_disclosure": "Digital assets are highly volatile and speculative; unsuitable for capital preservation.",
    },
    "CASH-TBILL-MMF": {
        "doc_id": "DESK-CASH-01",
        "min_investment_usd": 1000,
        "lockup": "Same-day / T+1 liquidity.",
        "desk_note": "US Treasury money market sweep and FDIC-insured CD ladders for idle cash awaiting deployment.",
        "risk_disclosure": "Money market yields fluctuate with Federal Reserve rates; reinvestment risk applies.",
    },
    "TAX-DAF-ROTH": {
        "doc_id": "DESK-TAX-01",
        "min_investment_usd": 5000,
        "lockup": "DAF grants are irrevocable; Roth/529 withdrawal rules depend on IRS age & use criteria.",
        "desk_note": "Donor-Advised Fund (DAF) gifting of appreciated RSUs plus Mega Backdoor Roth and 529 coordination.",
        "risk_disclosure": "Consult a licensed CPA/tax advisor; tax benefits depend on individual filing status and IRS rules.",
    },
}

# Domain edges connecting triggers -> SKUs, hedges, and common bundles
TRIGGER_TO_SKUS: dict[str, list[str]] = {
    "IPO_Lockup_Expiry": ["EQ-US-CORE", "OPT-COLLAR-US", "OTC-SWAP-COLLAR", "FI-CORP-LADDER", "SYN-EQ-IPO-IOI", "TAX-DAF-ROTH", "CASH-TBILL-MMF"],
    "RSU_Vest": ["EQ-US-CORE", "ETF-DIRECT-IDX", "OPT-COLLAR-US", "MF-TAX-IDX", "FI-CORP-LADDER", "TAX-DAF-ROTH", "CASH-TBILL-MMF"],
    "Concentrated_Stock": ["EQ-US-CORE", "OPT-COLLAR-US", "OTC-SWAP-COLLAR", "ETF-DIRECT-IDX", "SP-AUTOCALL-EQ", "RE-CORE-REIT", "CMD-GOLD-ETF"],
    "Idle_Cash": ["CASH-TBILL-MMF", "FI-CORP-LADDER", "MF-TAX-IDX", "SP-AUTOCALL-EQ", "SYN-FI-IG-IOI", "SYN-EQ-IPO-IOI", "PC-DIRECT-LEND"],
    "External_PE_HF_Holdings": ["PE-AI-GROWTH", "HF-MULTISTRAT", "PC-DIRECT-LEND", "VC-TECH-LATE", "SP-AUTOCALL-EQ", "FI-CORP-LADDER", "FX-SPOT-FWD"],
}

HEDGE_EDGES: list[tuple[str, str, str]] = [
    ("OPT-COLLAR-US", "EQ-US-CORE", "Exchange-listed collar hedges concentrated US equity drawdown."),
    ("OTC-SWAP-COLLAR", "EQ-US-CORE", "Bespoke OTC collar or prepaid forward hedges ultra-concentrated stock."),
    ("FX-SPOT-FWD", "EQ-US-CORE", "FX forwards hedge multi-currency compensation and international exposure."),
    ("SP-AUTOCALL-EQ", "EQ-US-CORE", "Principal-buffered structured note provides defined downside buffer vs equity."),
    ("FI-CORP-LADDER", "EQ-US-CORE", "Corporate bond/Treasury ladder dampens total portfolio equity volatility."),
    ("CMD-GOLD-ETF", "EQ-US-CORE", "Gold and commodities hedge inflation shocks and equity drawdowns."),
    ("RE-CORE-REIT", "FI-CORP-LADDER", "REIT real assets add inflation-linked income alongside fixed income."),
]

BUNDLE_EDGES: list[tuple[str, str]] = [
    ("EQ-US-CORE", "ETF-DIRECT-IDX"),
    ("EQ-US-CORE", "FI-CORP-LADDER"),
    ("EQ-US-CORE", "OPT-COLLAR-US"),
    ("EQ-US-CORE", "TAX-DAF-ROTH"),
    ("CASH-TBILL-MMF", "FI-CORP-LADDER"),
    ("RE-CORE-REIT", "CMD-GOLD-ETF"),
    ("DIG-BTC-ETF", "CMD-GOLD-ETF"),
    ("PE-AI-GROWTH", "HF-MULTISTRAT"),
    ("PE-AI-GROWTH", "PC-DIRECT-LEND"),
    ("PE-AI-GROWTH", "VC-TECH-LATE"),
    ("PE-AI-GROWTH", "SP-AUTOCALL-EQ"),
    ("HF-MULTISTRAT", "FI-CORP-LADDER"),
    ("SYN-FI-IG-IOI", "FX-SPOT-FWD"),
    ("SYN-EQ-IPO-IOI", "FI-CORP-LADDER"),
]


def build_wealth_graph(
    catalog_path: Path | None = None,
    output_path: Path | None = None,
) -> nx.DiGraph:
    """Build the multi-asset NetworkX DiGraph and serialize it to data/wealth_graph.json."""
    catalog = load_catalog(catalog_path)
    g = nx.DiGraph()

    # 1. InvestorTier nodes
    for tier, rank in TIER_RANK.items():
        g.add_node(f"tier:{tier}", node_type="InvestorTier", label=tier, rank=rank)

    # 2. LifeTrigger nodes
    for trigger_id, meta in LIFE_TRIGGERS.items():
        g.add_node(f"trigger:{trigger_id}", node_type="LifeTrigger", **meta)

    # 3. TransferChannel nodes
    for ch_id, meta in TRANSFER_CHANNELS.items():
        g.add_node(f"transfer:{ch_id}", node_type="TransferChannel", **meta)

    # 4. AssetClass, ProductSKU, SyndicateDeal nodes + core edges
    for item in catalog:
        sku = item["sku"]
        asset_class = item["asset_class"]
        min_tier = item["min_investor_tier"]
        desk = SKU_DESK_NOTES.get(sku, {})

        asset_node = f"asset:{asset_class}"
        if not g.has_node(asset_node):
            g.add_node(
                asset_node,
                node_type="AssetClass",
                label=asset_class,
                category_group=item["category_group"],
            )

        sku_node = f"sku:{sku}"
        g.add_node(
            sku_node,
            node_type="ProductSKU",
            sku=sku,
            name=item["name"],
            asset_class=asset_class,
            category_group=item["category_group"],
            min_investor_tier=min_tier,
            is_transfer_eligible=bool(item.get("is_transfer_eligible")),
            transfer_channel=item.get("transfer_channel"),
            typical_fee_bps=int(item.get("typical_fee_bps", 0)),
            description=item.get("description", ""),
            doc_id=desk.get("doc_id", f"DESK-{sku}"),
            min_investment_usd=int(desk.get("min_investment_usd", 25000)),
            lockup=desk.get("lockup", "Standard liquidity."),
            desk_note=desk.get("desk_note", item.get("description", "")),
            risk_disclosure=desk.get("risk_disclosure", "Investments involve market risk; returns are not guaranteed."),
            active_syndicate_window=item.get("active_syndicate_window"),
        )

        # IN_ASSET_CLASS
        g.add_edge(sku_node, asset_node, edge_type="IN_ASSET_CLASS")

        # ELIGIBLE_FOR (connect to every tier that meets or exceeds min_investor_tier)
        for tier in TIER_RANK:
            if is_tier_eligible(tier, min_tier):
                g.add_edge(sku_node, f"tier:{tier}", edge_type="ELIGIBLE_FOR")

        # TRANSFERABLE_VIA
        channel = item.get("transfer_channel")
        if item.get("is_transfer_eligible") and channel in TRANSFER_CHANNELS:
            g.add_edge(sku_node, f"transfer:{channel}", edge_type="TRANSFERABLE_VIA")

        # OPEN_SYNDICATE_WINDOW
        window = item.get("active_syndicate_window")
        if isinstance(window, dict) and window.get("status") == "open":
            deal_code = window["deal_code"]
            deal_node = f"deal:{deal_code}"
            g.add_node(
                deal_node,
                node_type="SyndicateDeal",
                deal_code=deal_code,
                sku=sku,
                min_investor_tier=min_tier,
                status=window["status"],
                opens_at=window.get("opens_at"),
                closes_at=window.get("closes_at"),
                min_ioi_usd=int(window.get("min_ioi_usd", 50000)),
            )
            g.add_edge(sku_node, deal_node, edge_type="OPEN_SYNDICATE_WINDOW")

    # 5. LifeTrigger -> ProductSKU edges
    for trigger_id, skus in TRIGGER_TO_SKUS.items():
        for sku in skus:
            if g.has_node(f"sku:{sku}"):
                g.add_edge(f"trigger:{trigger_id}", f"sku:{sku}", edge_type="RELEVANT_FOR_TRIGGER")

    # 6. HEDGES_AGAINST edges
    for src, dst, note in HEDGE_EDGES:
        if g.has_node(f"sku:{src}") and g.has_node(f"sku:{dst}"):
            g.add_edge(f"sku:{src}", f"sku:{dst}", edge_type="HEDGES_AGAINST", note=note)

    # 7. COMMONLY_BUNDLED_WITH edges (bidirectional)
    for a, b in BUNDLE_EDGES:
        if g.has_node(f"sku:{a}") and g.has_node(f"sku:{b}"):
            g.add_edge(f"sku:{a}", f"sku:{b}", edge_type="COMMONLY_BUNDLED_WITH")
            g.add_edge(f"sku:{b}", f"sku:{a}", edge_type="COMMONLY_BUNDLED_WITH")

    # 8. RegulatoryDoc nodes from HKMA regulation.pdf (linked via GOVERNED_BY)
    reg_chunks = load_regulatory_chunks()
    for chunk in reg_chunks:
        doc_node = f"reg:{chunk['doc_id']}"
        g.add_node(
            doc_node,
            node_type="RegulatoryDoc",
            doc_id=chunk["doc_id"],
            section_id=chunk["section_id"],
            title=chunk["title"],
            page=chunk["page"],
            source_file=chunk["source_file"],
            citation=chunk["citation"],
            text=chunk["text"],
        )
        # Connect key governance/transfer/outsourcing sections to InvestorTiers & TransferChannels
        for ch_id in TRANSFER_CHANNELS:
            if g.has_node(f"transfer:{ch_id}"):
                g.add_edge(f"transfer:{ch_id}", doc_node, edge_type="GOVERNED_BY")
        if chunk["section_id"] in {"1.2", "2.1", "2.5", "2.8", "2.9"}:
            for tier in TIER_RANK:
                g.add_edge(f"tier:{tier}", doc_node, edge_type="GOVERNED_BY")

    graph_file = output_path or DEFAULT_GRAPH_PATH
    graph_file.parent.mkdir(parents=True, exist_ok=True)
    payload = nx.node_link_data(g, edges="edges")
    graph_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return g


def load_wealth_graph(path: Path | None = None) -> nx.DiGraph:
    """Load wealth_graph.json into a NetworkX DiGraph, auto-building if missing."""
    graph_file = path or DEFAULT_GRAPH_PATH
    if not graph_file.exists():
        return build_wealth_graph(output_path=graph_file)
    data = json.loads(graph_file.read_text(encoding="utf-8"))
    return nx.node_link_graph(data, directed=True, multigraph=False, edges="edges")


if __name__ == "__main__":
    graph = build_wealth_graph()
    print(
        f"Built wealth_graph.json: {graph.number_of_nodes()} nodes, "
        f"{graph.number_of_edges()} edges -> {DEFAULT_GRAPH_PATH}"
    )
