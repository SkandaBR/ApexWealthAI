"""Phase 1 unit tests: catalog, synthetic transactions, MarketBasketAnalysis engine, OpenRouter mock client."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from services.mkt_bskt_anlys_engine import (
    MarketBasketEngine,
    is_tier_eligible,
    load_catalog,
    load_transactions,
)
from services.openrouter_client import OpenRouterClient

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

EXPECTED_ASSET_CLASSES = {
    "Equities",
    "Mutual Funds",
    "ETFs",
    "Fixed Income",
    "Forex",
    "Listed Options",
    "OTC Derivatives",
    "Structured Products",
    "Hedge Funds",
    "Private Equity",
    "Equity Syndicates",
    "Fixed Income Syndicates",
    "Private Credit",
    "Venture Capital",
    "Real Estate",
    "Commodities",
    "Digital Assets",
    "Cash Management",
    "Tax-Advantaged Wrappers",
}

REQUIRED_PRODUCT_KEYS = {
    "sku",
    "asset_class",
    "min_investor_tier",
    "is_transfer_eligible",
    "active_syndicate_window",
}


def test_catalog_covers_all_12_categories() -> None:
    catalog = load_catalog(DATA_DIR / "catalog.json")
    assert len(catalog) == 19
    asset_classes = {item["asset_class"] for item in catalog}
    assert asset_classes == EXPECTED_ASSET_CLASSES

    for item in catalog:
        assert REQUIRED_PRODUCT_KEYS.issubset(item.keys())
        assert item["min_investor_tier"] in {"Retail", "Accredited", "Qualified_Purchaser"}
        assert isinstance(item["is_transfer_eligible"], bool)


def test_catalog_syndicates_and_transfers() -> None:
    catalog = load_catalog(DATA_DIR / "catalog.json")
    by_sku = {item["sku"]: item for item in catalog}

    # Alternatives must be QP + transfer eligible
    assert by_sku["HF-MULTISTRAT"]["min_investor_tier"] == "Qualified_Purchaser"
    assert by_sku["HF-MULTISTRAT"]["is_transfer_eligible"] is True
    assert by_sku["PE-AI-GROWTH"]["min_investor_tier"] == "Qualified_Purchaser"
    assert by_sku["PE-AI-GROWTH"]["is_transfer_eligible"] is True

    # OTC Derivatives must be QP
    assert by_sku["OTC-SWAP-COLLAR"]["min_investor_tier"] == "Qualified_Purchaser"

    # Active syndicate windows must be open for primary markets
    for sku in ("SYN-EQ-IPO-IOI", "SYN-FI-IG-IOI"):
        window = by_sku[sku]["active_syndicate_window"]
        assert isinstance(window, dict)
        assert window["status"] == "open"
        assert by_sku[sku]["min_investor_tier"] == "Accredited"


def test_transactions_and_sqlite_seeded() -> None:
    txs = load_transactions(DATA_DIR / "transactions.json")
    assert len(txs) >= 200
    all_skus = {sku for tx in txs for sku in tx["skus"]}
    catalog_skus = {item["sku"] for item in load_catalog(DATA_DIR / "catalog.json")}
    assert all_skus.issubset(catalog_skus)

    db_path = DATA_DIR / "runtime" / "apexwealth.db"
    assert db_path.exists()
    with sqlite3.connect(db_path) as conn:
        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        tx_count = conn.execute("SELECT COUNT(*) FROM co_adoption_transactions").fetchone()[0]
    assert product_count == 19
    assert tx_count == len(txs)


def test_mkt_bskt_anlys_engine_respects_tier_gates() -> None:
    engine = MarketBasketEngine()
    assert not engine.rules_df.empty

    # Retail investor holding concentrated US Equity must NOT get Accredited/QP items
    retail_recs = engine.recommend(
        held_skus=["EQ-US-CORE"],
        investor_tier="Retail",
        has_external_transfer_intent=True,
        propensity_score=0.9,
        top_k=5,
    )
    assert len(retail_recs) > 0
    for rec in retail_recs:
        assert is_tier_eligible("Retail", rec["min_investor_tier"])
        assert rec["sku"] not in {
            "OTC-SWAP-COLLAR",
            "HF-MULTISTRAT",
            "PE-AI-GROWTH",
            "SYN-EQ-IPO-IOI",
            "SYN-FI-IG-IOI",
            "SP-AUTOCALL-EQ",
            "FX-SPOT-FWD",
        }


def test_mkt_bskt_anlys_engine_qp_and_syndicate_recommendations() -> None:
    engine = MarketBasketEngine()

    qp_recs = engine.recommend(
        held_skus=["PE-AI-GROWTH"],
        investor_tier="Qualified_Purchaser",
        has_external_transfer_intent=True,
        propensity_score=0.85,
        top_k=2,
    )
    assert len(qp_recs) == 2
    assert all(rec["sku"] != "PE-AI-GROWTH" for rec in qp_recs)

    acc_syns = engine.get_active_syndicates("Accredited")
    assert {s["sku"] for s in acc_syns} == {"SYN-EQ-IPO-IOI", "SYN-FI-IG-IOI"}
    assert engine.get_active_syndicates("Retail") == []


def test_openrouter_client_mock_mode() -> None:
    client = OpenRouterClient(mock_mode=True)
    chat = client.chat_completion(
        [{"role": "user", "content": "I have $2M in concentrated RSUs and want hedging."}]
    )
    assert chat["mock_mode"] is True
    assert "MOCK" in chat["content"]

    jev = client.extract_jev(
        "I am a QP looking to transfer an external private equity fund and hedge RSUs with tax sensitivity."
    )
    assert jev["mock_mode"] is True
    assert jev["investor_tier"] == "Qualified_Purchaser"
    assert jev["triggers_and_holdings"]["external_pe_holding"] is True
    assert jev["triggers_and_holdings"]["concentrated_equity"] is True
    assert jev["triggers_and_holdings"]["tax_sensitive"] is True
    assert 0.0 <= jev["conversion_propensity"] <= 1.0


def test_openrouter_client_requires_key_when_live() -> None:
    client = OpenRouterClient(api_key="", mock_mode=False)
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        client.chat_completion([{"role": "user", "content": "hello"}])
