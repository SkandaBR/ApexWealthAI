"""Deterministic portfolio math, drift, TLH, and hard IPS compliance checks.

All arithmetic runs in pure Python with zero LLM involvement so LLMs never
compute financial numbers or override deterministic compliance gates.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_IPS_PATH = DATA_DIR / "ips_profiles.json"
DEFAULT_EVENTS_PATH = DATA_DIR / "market_events.json"

MIN_TLH_LOSS_USD = 2500.0
DEFAULT_WASH_SALE_DAYS = 30
# Illiquid assets cannot be auto-traded during intraday rebalance
ILLIQUID_CLASSES = {"Private Equity", "Hedge Fund", "Private Credit", "Venture Capital"}


def load_ips_profiles(path: Path | None = None) -> list[dict[str, Any]]:
    """Load mock client IPS profiles from JSON."""
    target = path or DEFAULT_IPS_PATH
    if not target.exists():
        return []
    return json.loads(target.read_text(encoding="utf-8"))


def get_ips_profile(profile_id: str, path: Path | None = None) -> dict[str, Any] | None:
    """Lookup a single IPS profile by profile_id."""
    for prof in load_ips_profiles(path=path):
        if prof.get("profile_id") == profile_id:
            return prof
    return None


def load_market_events(path: Path | None = None) -> list[dict[str, Any]]:
    """Load sample market volatility event payloads from JSON."""
    target = path or DEFAULT_EVENTS_PATH
    if not target.exists():
        return []
    return json.loads(target.read_text(encoding="utf-8"))


def _apply_market_event(
    holdings: list[dict[str, Any]],
    market_event: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Return holdings adjusted by optional deterministic ticker shocks."""
    shocks = (market_event or {}).get("ticker_shocks_pct") or {}
    adjusted: list[dict[str, Any]] = []
    for h in holdings:
        ticker = str(h["ticker"]).upper()
        shock_pct = float(shocks.get(ticker, 0.0))
        base_val = float(h["value_usd"])
        shocked_val = round(base_val * (1.0 + shock_pct / 100.0), 2)
        adjusted.append(
            {
                **h,
                "ticker": ticker,
                "value_usd": max(shocked_val, 0.0),
                "shock_pct": shock_pct,
            }
        )
    return adjusted


def compute_drift(
    profile: dict[str, Any],
    market_event: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calculate exact weights, drift vs. target, and concentration breaches."""
    adjusted = _apply_market_event(profile.get("holdings") or [], market_event=market_event)
    total_value = round(sum(float(h["value_usd"]) for h in adjusted), 2)
    targets = {str(k).upper(): float(v) for k, v in (profile.get("target_weights") or {}).items()}
    max_drift = float(profile.get("max_drift_pct", 5.0))
    max_single = float(profile.get("max_single_stock_pct", 20.0))

    rows: list[dict[str, Any]] = []
    drift_breaches: list[str] = []
    concentration_breaches: list[str] = []

    for h in adjusted:
        ticker = h["ticker"]
        val = float(h["value_usd"])
        current_pct = round((val / total_value * 100.0) if total_value > 0 else 0.0, 2)
        target_pct = round(targets.get(ticker, 0.0), 2)
        drift_pct = round(current_pct - target_pct, 2)
        is_breached = abs(drift_pct) > max_drift
        if is_breached:
            drift_breaches.append(ticker)
        is_single = h.get("asset_class") == "Single Stock"
        if is_single and current_pct > max_single:
            concentration_breaches.append(ticker)
        rows.append(
            {
                "ticker": ticker,
                "asset_class": h.get("asset_class", ""),
                "value_usd": val,
                "cost_basis_usd": round(float(h.get("cost_basis_usd", val)), 2),
                "shock_pct": h.get("shock_pct", 0.0),
                "current_pct": current_pct,
                "target_pct": target_pct,
                "drift_pct": drift_pct,
                "drift_breached": is_breached,
                "illiquid": h.get("asset_class") in ILLIQUID_CLASSES,
            }
        )

    return {
        "profile_id": profile.get("profile_id"),
        "event_id": (market_event or {}).get("event_id"),
        "total_value_usd": total_value,
        "max_drift_pct": max_drift,
        "max_single_stock_pct": max_single,
        "positions": rows,
        "drift_breaches": drift_breaches,
        "concentration_breaches": concentration_breaches,
        "needs_rebalance": bool(drift_breaches or concentration_breaches),
    }


def simulate_tlh(
    profile: dict[str, Any],
    market_event: dict[str, Any] | None = None,
    min_loss_usd: float = MIN_TLH_LOSS_USD,
) -> list[dict[str, Any]]:
    """Identify unrealized loss lots eligible for tax-loss harvesting."""
    if not profile.get("tax_sensitive", False):
        return []
    restricted = {str(t).upper() for t in (profile.get("restricted_tickers") or [])}
    adjusted = _apply_market_event(profile.get("holdings") or [], market_event=market_event)
    candidates: list[dict[str, Any]] = []
    for h in adjusted:
        ticker = h["ticker"]
        if ticker == "CASH" or h.get("asset_class") in ILLIQUID_CLASSES:
            continue
        gain = round(float(h["value_usd"]) - float(h.get("cost_basis_usd", h["value_usd"])), 2)
        if gain <= -abs(min_loss_usd):
            candidates.append(
                {
                    "ticker": ticker,
                    "unrealized_loss_usd": abs(gain),
                    "estimated_tax_shield_usd": round(abs(gain) * 0.238, 2),
                    "restricted": ticker in restricted,
                    "wash_sale_window_days": DEFAULT_WASH_SALE_DAYS,
                }
            )
    return candidates


def generate_rebalance_proposal(
    profile: dict[str, Any],
    market_event: dict[str, Any] | None = None,
    enforce_constraints: bool = False,
    compliance_issues: list[str] | None = None,
) -> dict[str, Any]:
    """Generate a deterministic rebalance trade proposal from IPS drift & TLH math."""
    drift = compute_drift(profile, market_event=market_event)
    tlh = simulate_tlh(profile, market_event=market_event)
    restricted = {str(t).upper() for t in (profile.get("restricted_tickers") or [])}
    total_value = float(drift["total_value_usd"])
    min_cash_pct = float(profile.get("min_cash_pct", 0.0))
    max_turnover_pct = float(profile.get("max_turnover_pct", 100.0))
    max_single_pct = float(profile.get("max_single_stock_pct", 20.0))

    raw_trades: list[dict[str, Any]] = []
    for pos in drift["positions"]:
        ticker = pos["ticker"]
        if ticker == "CASH" or pos["illiquid"]:
            continue
        target_delta_pct = round(pos["target_pct"] - pos["current_pct"], 2)
        # Skip tiny trades below 0.5% unless concentration breach
        is_conc = ticker in drift["concentration_breaches"]
        if abs(target_delta_pct) < 0.5 and not is_conc:
            continue
        action = "BUY" if target_delta_pct > 0 else "SELL"
        # Respect restricted list when revision clamping is active
        if enforce_constraints and ticker in restricted:
            continue
        delta_pct = abs(target_delta_pct)
        if enforce_constraints and pos["asset_class"] == "Single Stock" and action == "BUY":
            headroom = max(0.0, max_single_pct - pos["current_pct"])
            delta_pct = min(delta_pct, round(headroom, 2))
            if delta_pct <= 0:
                continue
        delta_usd = round(total_value * (delta_pct / 100.0), 2)
        tlh_hit = next((c for c in tlh if c["ticker"] == ticker), None)
        reason = (
            f"Drift {pos['drift_pct']:+.2f}% vs target {pos['target_pct']:.1f}%"
            + ("; single-stock cap breach" if is_conc else "")
            + (f"; TLH candidate (${tlh_hit['unrealized_loss_usd']:,.0f} loss)" if tlh_hit else "")
        )
        raw_trades.append(
            {
                "ticker": ticker,
                "action": action,
                "delta_pct": delta_pct,
                "delta_usd": delta_usd,
                "reason": reason,
                "restricted": ticker in restricted,
                "asset_class": pos["asset_class"],
            }
        )

    # Calculate projected turnover (one-way sum of sells or buys, max of both)
    sell_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "SELL"), 2)
    buy_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "BUY"), 2)
    turnover_pct = round(max(sell_pct, buy_pct), 2)

    # If revision pass enforces constraints, scale trades down to stay within turnover cap
    if enforce_constraints and turnover_pct > max_turnover_pct and turnover_pct > 0:
        scale = max_turnover_pct / turnover_pct
        scaled_trades: list[dict[str, Any]] = []
        for t in raw_trades:
            new_pct = round(t["delta_pct"] * scale, 2)
            if new_pct < 0.25:
                continue
            scaled_trades.append(
                {
                    **t,
                    "delta_pct": new_pct,
                    "delta_usd": round(total_value * (new_pct / 100.0), 2),
                    "reason": t["reason"] + " (capped to IPS turnover limit)",
                }
            )
        raw_trades = scaled_trades
        sell_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "SELL"), 2)
        buy_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "BUY"), 2)
        turnover_pct = round(max(sell_pct, buy_pct), 2)

    # Compute projected cash weight after proposed buys/sells
    cash_pos = next((p for p in drift["positions"] if p["ticker"] == "CASH"), None)
    current_cash_pct = float(cash_pos["current_pct"]) if cash_pos else 0.0
    projected_cash_pct = round(current_cash_pct + sell_pct - buy_pct, 2)

    if enforce_constraints and projected_cash_pct < min_cash_pct:
        deficit = round(min_cash_pct - projected_cash_pct, 2)
        # Trim BUY orders from largest to smallest to restore cash floor
        for t in sorted(raw_trades, key=lambda x: x["delta_pct"], reverse=True):
            if deficit <= 0:
                break
            if t["action"] != "BUY":
                continue
            cut = min(t["delta_pct"], deficit)
            t["delta_pct"] = round(t["delta_pct"] - cut, 2)
            t["delta_usd"] = round(total_value * (t["delta_pct"] / 100.0), 2)
            t["reason"] += " (trimmed to preserve IPS cash floor)"
            deficit = round(deficit - cut, 2)
        raw_trades = [t for t in raw_trades if t["delta_pct"] > 0]
        sell_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "SELL"), 2)
        buy_pct = round(sum(t["delta_pct"] for t in raw_trades if t["action"] == "BUY"), 2)
        turnover_pct = round(max(sell_pct, buy_pct), 2)
        projected_cash_pct = round(current_cash_pct + sell_pct - buy_pct, 2)

    return {
        "profile_id": profile.get("profile_id"),
        "client_name": profile.get("client_name"),
        "event_id": (market_event or {}).get("event_id"),
        "total_value_usd": total_value,
        "needs_rebalance": drift["needs_rebalance"],
        "drift_breaches": drift["drift_breaches"],
        "concentration_breaches": drift["concentration_breaches"],
        "trades": raw_trades,
        "tlh_candidates": tlh,
        "turnover_pct": turnover_pct,
        "projected_cash_pct": projected_cash_pct,
        "constraints_enforced": enforce_constraints,
        "addressed_issues": list(compliance_issues or []),
    }


def validate_proposal_compliance(
    proposal: dict[str, Any],
    profile: dict[str, Any],
) -> list[str]:
    """Hard deterministic IPS & restricted-list validator. Never bypassed by an LLM."""
    issues: list[str] = []
    restricted = {str(t).upper() for t in (profile.get("restricted_tickers") or [])}
    min_cash_pct = float(profile.get("min_cash_pct", 0.0))
    max_turnover_pct = float(profile.get("max_turnover_pct", 100.0))
    max_single_pct = float(profile.get("max_single_stock_pct", 20.0))

    # Build current weights lookup
    holdings = profile.get("holdings") or []
    total_val = sum(float(h["value_usd"]) for h in holdings) or float(proposal.get("total_value_usd") or 1.0)
    current_pct_map = {
        str(h["ticker"]).upper(): (float(h["value_usd"]) / total_val * 100.0)
        for h in holdings
    }

    for trade in proposal.get("trades") or []:
        ticker = str(trade.get("ticker", "")).upper()
        if ticker in restricted:
            issues.append(f"RESTRICTED_LIST_VIOLATION: Trade on restricted ticker '{ticker}' is prohibited.")
        if trade.get("asset_class") == "Single Stock" and trade.get("action") == "BUY":
            post_pct = round(current_pct_map.get(ticker, 0.0) + float(trade.get("delta_pct", 0.0)), 2)
            if post_pct > max_single_pct:
                issues.append(
                    f"SINGLE_STOCK_CAP_VIOLATION: Post-trade '{ticker}' weight {post_pct:.2f}% exceeds IPS cap {max_single_pct:.2f}%."
                )

    turnover_pct = float(proposal.get("turnover_pct", 0.0))
    if turnover_pct > max_turnover_pct:
        issues.append(
            f"TURNOVER_CAP_VIOLATION: Proposal turnover {turnover_pct:.2f}% exceeds IPS limit {max_turnover_pct:.2f}%."
        )

    projected_cash_pct = float(proposal.get("projected_cash_pct", 0.0))
    if projected_cash_pct < min_cash_pct:
        issues.append(
            f"CASH_FLOOR_VIOLATION: Projected cash {projected_cash_pct:.2f}% is below IPS floor {min_cash_pct:.2f}%."
        )

    return issues
