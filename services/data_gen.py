"""Deterministic synthetic HNW tech engineer co-adoption dataset generator."""

from __future__ import annotations

import json
import random
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Core realistic multi-asset co-adoption archetypes for US HNW tech engineers.
# Patterns mirror VISION.md examples plus retail/tax-sensitive baselines.
CO_ADOPTION_BASKETS: list[tuple[str, str, list[str], bool, int]] = [
    # (archetype_name, investor_tier, skus, has_external_transfer, weight)
    (
        "rsu_collar_corp_bond",
        "Retail",
        ["EQ-US-CORE", "OPT-COLLAR-US", "FI-CORP-LADDER"],
        False,
        45,
    ),
    (
        "tax_core_retail",
        "Retail",
        ["EQ-US-CORE", "ETF-DIRECT-IDX", "MF-TAX-IDX", "FI-CORP-LADDER"],
        False,
        35,
    ),
    (
        "direct_index_collar",
        "Retail",
        ["EQ-US-CORE", "ETF-DIRECT-IDX", "OPT-COLLAR-US"],
        True,
        25,
    ),
    (
        "qp_otc_direct_index",
        "Qualified_Purchaser",
        ["EQ-US-CORE", "OTC-SWAP-COLLAR", "ETF-DIRECT-IDX", "FI-CORP-LADDER"],
        True,
        30,
    ),
    (
        "pe_transfer_structured",
        "Qualified_Purchaser",
        ["PE-AI-GROWTH", "SP-AUTOCALL-EQ", "FI-CORP-LADDER"],
        True,
        28,
    ),
    (
        "hf_transfer_core",
        "Qualified_Purchaser",
        ["HF-MULTISTRAT", "FI-CORP-LADDER", "ETF-DIRECT-IDX"],
        True,
        24,
    ),
    (
        "pe_hf_combo",
        "Qualified_Purchaser",
        ["PE-AI-GROWTH", "HF-MULTISTRAT", "SP-AUTOCALL-EQ"],
        True,
        18,
    ),
    (
        "fi_syndicate_fx",
        "Accredited",
        ["SYN-FI-IG-IOI", "FX-SPOT-FWD", "FI-CORP-LADDER"],
        False,
        26,
    ),
    (
        "eq_syndicate_collar",
        "Accredited",
        ["SYN-EQ-IPO-IOI", "EQ-US-CORE", "OPT-COLLAR-US"],
        False,
        22,
    ),
    (
        "accredited_yield_bundle",
        "Accredited",
        ["EQ-US-CORE", "SP-AUTOCALL-EQ", "SYN-FI-IG-IOI"],
        True,
        20,
    ),
    (
        "real_assets_inflation_retail",
        "Retail",
        ["EQ-US-CORE", "RE-CORE-REIT", "CMD-GOLD-ETF", "CASH-TBILL-MMF"],
        False,
        22,
    ),
    (
        "tax_wrapper_rsu_retail",
        "Retail",
        ["EQ-US-CORE", "TAX-DAF-ROTH", "ETF-DIRECT-IDX", "CASH-TBILL-MMF"],
        False,
        24,
    ),
    (
        "qp_private_credit_vc",
        "Qualified_Purchaser",
        ["PE-AI-GROWTH", "PC-DIRECT-LEND", "VC-TECH-LATE"],
        True,
        18,
    ),
    (
        "accredited_digital_hedge",
        "Accredited",
        ["EQ-US-CORE", "DIG-BTC-ETF", "CMD-GOLD-ETF"],
        False,
        16,
    ),
]

# Occasional noise/add-on SKUs keyed by eligible tier
OPTIONAL_ADDONS: dict[str, list[str]] = {
    "Retail": ["ETF-DIRECT-IDX", "MF-TAX-IDX", "FI-CORP-LADDER", "OPT-COLLAR-US"],
    "Accredited": ["SP-AUTOCALL-EQ", "FX-SPOT-FWD", "SYN-EQ-IPO-IOI", "SYN-FI-IG-IOI"],
    "Qualified_Purchaser": ["PE-AI-GROWTH", "HF-MULTISTRAT", "OTC-SWAP-COLLAR"],
}


def generate_transactions(
    num_transactions: int = 240,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Generate deterministic synthetic HNW engineer portfolio co-adoption records."""
    rng = random.Random(seed)
    weights = [row[4] for row in CO_ADOPTION_BASKETS]
    transactions: list[dict[str, Any]] = []

    for idx in range(1, num_transactions + 1):
        archetype, tier, base_skus, has_transfer, _ = rng.choices(
            CO_ADOPTION_BASKETS, weights=weights, k=1
        )[0]
        skus = list(base_skus)

        # Add small realistic cross-asset variation while preserving tier eligibility
        if rng.random() < 0.28:
            candidate = rng.choice(OPTIONAL_ADDONS[tier])
            if candidate not in skus:
                skus.append(candidate)

        # Generate plausible estimated AUM in USD based on tier
        if tier == "Qualified_Purchaser":
            aum_usd = rng.randint(5_500_000, 28_000_000)
        elif tier == "Accredited":
            aum_usd = rng.randint(1_200_000, 4_900_000)
        else:
            aum_usd = rng.randint(250_000, 980_000)

        transactions.append(
            {
                "transaction_id": f"TX-{idx:04d}",
                "client_segment": "HNW_Tech_Engineer",
                "archetype": archetype,
                "investor_tier": tier,
                "estimated_aum_usd": aum_usd,
                "has_external_transfer": has_transfer or (rng.random() < 0.15),
                "skus": sorted(set(skus)),
            }
        )

    return transactions


def save_transactions(
    transactions: list[dict[str, Any]],
    output_path: Path | None = None,
) -> Path:
    """Write synthetic transactions to JSON."""
    path = output_path or (DEFAULT_DATA_DIR / "transactions.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(transactions, indent=2), encoding="utf-8")
    return path


def seed_sqlite(
    catalog_path: Path | None = None,
    transactions_path: Path | None = None,
    db_path: Path | None = None,
) -> Path:
    """Persist catalog and synthetic transactions into SQLite."""
    cat_file = catalog_path or (DEFAULT_DATA_DIR / "catalog.json")
    tx_file = transactions_path or (DEFAULT_DATA_DIR / "transactions.json")
    sqlite_file = db_path or (DEFAULT_DATA_DIR / "runtime" / "apexwealth.db")

    catalog = json.loads(cat_file.read_text(encoding="utf-8"))
    transactions = json.loads(tx_file.read_text(encoding="utf-8"))

    sqlite_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(sqlite_file) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                sku TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                asset_class TEXT NOT NULL,
                category_group TEXT NOT NULL,
                min_investor_tier TEXT NOT NULL,
                is_transfer_eligible INTEGER NOT NULL,
                transfer_channel TEXT,
                active_syndicate_window TEXT,
                typical_fee_bps INTEGER NOT NULL,
                active INTEGER NOT NULL,
                description TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS co_adoption_transactions (
                transaction_id TEXT PRIMARY KEY,
                client_segment TEXT NOT NULL,
                archetype TEXT NOT NULL,
                investor_tier TEXT NOT NULL,
                estimated_aum_usd INTEGER NOT NULL,
                has_external_transfer INTEGER NOT NULL,
                skus_json TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            """
            INSERT OR REPLACE INTO products (
                sku, name, asset_class, category_group, min_investor_tier,
                is_transfer_eligible, transfer_channel, active_syndicate_window,
                typical_fee_bps, active, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    p["sku"],
                    p["name"],
                    p["asset_class"],
                    p["category_group"],
                    p["min_investor_tier"],
                    int(bool(p.get("is_transfer_eligible"))),
                    p.get("transfer_channel"),
                    json.dumps(p["active_syndicate_window"])
                    if p.get("active_syndicate_window")
                    else None,
                    int(p.get("typical_fee_bps", 0)),
                    int(bool(p.get("active", True))),
                    p.get("description", ""),
                )
                for p in catalog
            ],
        )
        conn.executemany(
            """
            INSERT OR REPLACE INTO co_adoption_transactions (
                transaction_id, client_segment, archetype, investor_tier,
                estimated_aum_usd, has_external_transfer, skus_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    t["transaction_id"],
                    t["client_segment"],
                    t["archetype"],
                    t["investor_tier"],
                    int(t["estimated_aum_usd"]),
                    int(bool(t["has_external_transfer"])),
                    json.dumps(t["skus"]),
                )
                for t in transactions
            ],
        )
        conn.commit()
    return sqlite_file


if __name__ == "__main__":
    txs = generate_transactions()
    out = save_transactions(txs)
    db = seed_sqlite(transactions_path=out)
    print(f"Generated {len(txs)} transactions -> {out}")
    print(f"Seeded SQLite database -> {db}")
