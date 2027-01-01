"""Cross-asset MarketBasketAnalysis engine for ApexWealth AI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from mlxtend.frequent_patterns import apriori, association_rules
    from mlxtend.preprocessing import TransactionEncoder

    HAS_MLXTEND = True
except ImportError:  # pragma: no cover - fallback tested directly when absent
    HAS_MLXTEND = False

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

TIER_RANK: dict[str, int] = {
    "Retail": 1,
    "Accredited": 2,
    "Qualified_Purchaser": 3,
}


def is_tier_eligible(investor_tier: str, min_required_tier: str) -> bool:
    """Return True if investor_tier meets or exceeds min_required_tier."""
    return TIER_RANK.get(investor_tier, 0) >= TIER_RANK.get(min_required_tier, 99)


def load_catalog(path: Path | None = None) -> list[dict[str, Any]]:
    """Load the multi-asset product catalog."""
    catalog_path = path or (DEFAULT_DATA_DIR / "catalog.json")
    return json.loads(catalog_path.read_text(encoding="utf-8"))


def load_transactions(path: Path | None = None) -> list[dict[str, Any]]:
    """Load historical/synthetic co-adoption transactions."""
    tx_path = path or (DEFAULT_DATA_DIR / "transactions.json")
    return json.loads(tx_path.read_text(encoding="utf-8"))


class MarketBasketEngine:
    """Computes cross-asset association rules and recommends eligible bundles."""

    def __init__(
        self,
        catalog_path: Path | None = None,
        transactions_path: Path | None = None,
        min_support: float = 0.05,
        min_confidence: float = 0.25,
    ) -> None:
        self.catalog: list[dict[str, Any]] = load_catalog(catalog_path)
        self.catalog_by_sku: dict[str, dict[str, Any]] = {
            item["sku"]: item for item in self.catalog
        }
        self.transactions: list[dict[str, Any]] = load_transactions(transactions_path)
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.rules_df: pd.DataFrame = self._build_rules()

    def _build_basket_matrix(self) -> pd.DataFrame:
        baskets = [tx["skus"] for tx in self.transactions if tx.get("skus")]
        if not baskets:
            return pd.DataFrame()

        if HAS_MLXTEND:
            encoder = TransactionEncoder()
            encoded = encoder.fit(baskets).transform(baskets)
            return pd.DataFrame(encoded, columns=encoder.columns_)

        # Pure-pandas one-hot encoding fallback matching mlxtend format.
        all_skus = sorted({sku for basket in baskets for sku in basket})
        rows = [{sku: (sku in basket) for sku in all_skus} for basket in baskets]
        return pd.DataFrame(rows, columns=all_skus)

    def _build_rules(self) -> pd.DataFrame:
        matrix = self._build_basket_matrix()
        if matrix.empty:
            return pd.DataFrame(
                columns=["antecedents", "consequents", "support", "confidence", "lift"]
            )

        if HAS_MLXTEND:
            freq = apriori(matrix, min_support=self.min_support, use_colnames=True)
            if freq.empty:
                return pd.DataFrame(
                    columns=["antecedents", "consequents", "support", "confidence", "lift"]
                )
            rules = association_rules(
                freq, metric="confidence", min_threshold=self.min_confidence
            )
            return rules.sort_values(
                by=["lift", "confidence", "support"], ascending=False
            ).reset_index(drop=True)

        # Exact pairwise association rules fallback using pandas.
        n = float(len(matrix))
        sku_counts = matrix.sum(axis=0).to_dict()
        records: list[dict[str, Any]] = []
        skus = list(matrix.columns)

        for a in skus:
            count_a = sku_counts[a]
            support_a = count_a / n
            if support_a < self.min_support:
                continue
            col_a = matrix[a]
            for b in skus:
                if a == b:
                    continue
                support_b = sku_counts[b] / n
                if support_b <= 0:
                    continue
                joint_support = float((col_a & matrix[b]).sum()) / n
                if joint_support < self.min_support:
                    continue
                confidence = joint_support / support_a
                if confidence < self.min_confidence:
                    continue
                lift = confidence / support_b
                records.append(
                    {
                        "antecedents": frozenset([a]),
                        "consequents": frozenset([b]),
                        "support": round(joint_support, 4),
                        "confidence": round(confidence, 4),
                        "lift": round(lift, 4),
                    }
                )

        if not records:
            return pd.DataFrame(
                columns=["antecedents", "consequents", "support", "confidence", "lift"]
            )

        return (
            pd.DataFrame(records)
            .sort_values(by=["lift", "confidence", "support"], ascending=False)
            .reset_index(drop=True)
        )

    def get_active_syndicates(self, investor_tier: str) -> list[dict[str, Any]]:
        """Return currently open Syndicate IOI offerings eligible for investor_tier."""
        results: list[dict[str, Any]] = []
        for item in self.catalog:
            window = item.get("active_syndicate_window")
            if not item.get("active", True) or not window:
                continue
            if window.get("status") != "open":
                continue
            if is_tier_eligible(investor_tier, item["min_investor_tier"]):
                results.append(item)
        return results

    def recommend(
        self,
        held_skus: list[str] | None = None,
        investor_tier: str = "Retail",
        has_external_transfer_intent: bool = False,
        propensity_score: float = 0.5,
        top_k: int = 2,
    ) -> list[dict[str, Any]]:
        """Recommend top_k eligible cross-asset products, transfers, or Syndicate IOIs."""
        held_set = set(held_skus or [])
        candidates: dict[str, dict[str, Any]] = {}

        # Score candidates from association rules matching held_skus
        if not self.rules_df.empty and held_set:
            for _, row in self.rules_df.iterrows():
                antecedents = set(row["antecedents"])
                if not antecedents.issubset(held_set):
                    continue
                for sku in row["consequents"]:
                    if sku in held_set:
                        continue
                    product = self.catalog_by_sku.get(sku)
                    if not product or not product.get("active", True):
                        continue
                    if not is_tier_eligible(investor_tier, product["min_investor_tier"]):
                        continue

                    lift = float(row["lift"])
                    confidence = float(row["confidence"])
                    support = float(row["support"])
                    base_score = (0.55 * confidence) + (0.35 * min(lift / 3.0, 1.0)) + (0.10 * support)

                    # Boost transfer-eligible assets when off-platform transfer intent is detected
                    if has_external_transfer_intent and product.get("is_transfer_eligible"):
                        base_score += 0.25 * max(0.2, min(propensity_score, 1.0))

                    # Slight boost for active Syndicate IOIs when eligible
                    window = product.get("active_syndicate_window")
                    if window and window.get("status") == "open":
                        base_score += 0.12 * max(0.2, min(propensity_score, 1.0))

                    existing = candidates.get(sku)
                    if existing is None or base_score > existing["score"]:
                        candidates[sku] = {
                            "sku": sku,
                            "name": product["name"],
                            "asset_class": product["asset_class"],
                            "category_group": product["category_group"],
                            "min_investor_tier": product["min_investor_tier"],
                            "is_transfer_eligible": product["is_transfer_eligible"],
                            "transfer_channel": product.get("transfer_channel"),
                            "active_syndicate_window": product.get("active_syndicate_window"),
                            "typical_fee_bps": product.get("typical_fee_bps", 0),
                            "score": round(base_score, 4),
                            "support": round(support, 4),
                            "confidence": round(confidence, 4),
                            "lift": round(lift, 4),
                            "matched_antecedents": sorted(antecedents),
                            "reason": (
                                f"Co-adopted with {', '.join(sorted(antecedents))} "
                                f"(conf={confidence:.0%}, lift={lift:.2f}x)"
                            ),
                        }

        # Cold-start or sparse matches: fill with highest-support eligible products
        if len(candidates) < top_k:
            freq_counts: dict[str, int] = {}
            for tx in self.transactions:
                for sku in tx.get("skus", []):
                    freq_counts[sku] = freq_counts.get(sku, 0) + 1
            total = max(len(self.transactions), 1)

            for item in self.catalog:
                sku = item["sku"]
                if sku in held_set or sku in candidates or not item.get("active", True):
                    continue
                if not is_tier_eligible(investor_tier, item["min_investor_tier"]):
                    continue
                support = freq_counts.get(sku, 0) / total
                score = 0.20 + (0.20 * support)
                if has_external_transfer_intent and item.get("is_transfer_eligible"):
                    score += 0.20
                window = item.get("active_syndicate_window")
                if window and window.get("status") == "open":
                    score += 0.15
                candidates[sku] = {
                    "sku": sku,
                    "name": item["name"],
                    "asset_class": item["asset_class"],
                    "category_group": item["category_group"],
                    "min_investor_tier": item["min_investor_tier"],
                    "is_transfer_eligible": item["is_transfer_eligible"],
                    "transfer_channel": item.get("transfer_channel"),
                    "active_syndicate_window": item.get("active_syndicate_window"),
                    "typical_fee_bps": item.get("typical_fee_bps", 0),
                    "score": round(score, 4),
                    "support": round(support, 4),
                    "confidence": 0.0,
                    "lift": 1.0,
                    "matched_antecedents": [],
                    "reason": "Eligible portfolio diversification / baseline recommendation",
                }

        ranked = sorted(candidates.values(), key=lambda x: x["score"], reverse=True)
        return ranked[:top_k]
