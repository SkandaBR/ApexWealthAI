"""JEV structured intent parser producing strict Pydantic ClientIntent objects."""

from __future__ import annotations

from typing import Any

from agent.schemas import (
    INVESTOR_TIERS,
    RISK_PROFILES,
    Choice,
    ClientIntent,
    Noul,
    Score,
)
from services.openrouter_client import OpenRouterClient

DEFAULT_HOLDING_TO_SKU: dict[str, str] = {
    "concentrated_equity": "EQ-US-CORE",
    "external_pe_holding": "PE-AI-GROWTH",
    "external_hf_holding": "HF-MULTISTRAT",
    "fx_exposure": "FX-SPOT-FWD",
}


def parse_jev_payload(raw_payload: dict[str, Any]) -> ClientIntent:
    """Strictly convert a raw JEV dictionary payload into a validated ClientIntent."""
    if not isinstance(raw_payload, dict):
        raise ValueError("JEV payload must be a dictionary.")

    tier_raw = raw_payload.get("investor_tier")
    if isinstance(tier_raw, Choice):
        tier_choice = tier_raw
    elif isinstance(tier_raw, dict):
        tier_choice = Choice(
            label=str(tier_raw.get("label", "")),
            allowed=list(tier_raw.get("allowed", list(INVESTOR_TIERS))),
            confidence=float(tier_raw.get("confidence", 0.9)),
        )
    else:
        tier_choice = Choice(
            label=str(tier_raw or ""),
            allowed=list(INVESTOR_TIERS),
            confidence=0.9,
        )

    risk_raw = raw_payload.get("risk_profile", "Growth")
    if isinstance(risk_raw, Choice):
        risk_choice = risk_raw
    elif isinstance(risk_raw, dict):
        risk_choice = Choice(
            label=str(risk_raw.get("label", "Growth")),
            allowed=list(risk_raw.get("allowed", list(RISK_PROFILES))),
            confidence=float(risk_raw.get("confidence", 0.85)),
        )
    else:
        risk_choice = Choice(
            label=str(risk_raw or "Growth"),
            allowed=list(RISK_PROFILES),
            confidence=0.85,
        )

    triggers_raw = raw_payload.get("triggers_and_holdings") or {}
    if isinstance(triggers_raw, Noul):
        triggers = triggers_raw
    elif isinstance(triggers_raw, dict):
        triggers = Noul(**triggers_raw)
    else:
        raise ValueError("triggers_and_holdings must be a dict or Noul instance.")

    score_raw = raw_payload.get("conversion_propensity")
    rationale = str(raw_payload.get("rationale", ""))
    if isinstance(score_raw, Score):
        propensity = score_raw
    elif isinstance(score_raw, dict):
        propensity = Score(
            value=float(score_raw["value"]),
            min_value=float(score_raw.get("min_value", 0.0)),
            max_value=float(score_raw.get("max_value", 1.0)),
            rationale=str(score_raw.get("rationale", rationale)),
        )
    else:
        propensity = Score(
            value=float(score_raw),
            min_value=0.0,
            max_value=1.0,
            rationale=rationale,
        )

    return ClientIntent(
        investor_tier=tier_choice,
        risk_profile=risk_choice,
        triggers_and_holdings=triggers,
        conversion_propensity=propensity,
        rationale=rationale,
        mock_mode=bool(raw_payload.get("mock_mode", True)),
        model=str(raw_payload.get("model", "typesafe/jev")),
    )


def extract_client_intent(
    text: str,
    portfolio_context: dict[str, Any] | None = None,
    client: OpenRouterClient | None = None,
) -> ClientIntent:
    """Extract and validate ClientIntent from unstructured investor text via JEV."""
    openrouter = client or OpenRouterClient()
    raw = openrouter.extract_jev(text=text, portfolio_context=portfolio_context)
    return parse_jev_payload(raw)


def map_triggers_to_skus(
    intent: ClientIntent,
    portfolio_context: dict[str, Any] | None = None,
) -> list[str]:
    """Derive known held SKUs from explicit portfolio context and detected JEV flags."""
    skus: list[str] = []
    ctx = portfolio_context or {}

    for sku in ctx.get("held_skus", []):
        if isinstance(sku, str) and sku not in skus:
            skus.append(sku)

    flags = intent.triggers_and_holdings.to_bool_dict()
    for flag, sku in DEFAULT_HOLDING_TO_SKU.items():
        if flags.get(flag) and sku not in skus:
            skus.append(sku)

    return skus
