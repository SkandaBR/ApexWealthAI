"""Strict Pydantic schemas for JEV extraction and compliance guardrails."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

INVESTOR_TIERS: tuple[str, ...] = ("Retail", "Accredited", "Qualified_Purchaser")
RISK_PROFILES: tuple[str, ...] = ("Conservative", "Moderate", "Growth", "Aggressive")

InvestorTier = Literal["Retail", "Accredited", "Qualified_Purchaser"]
RiskProfile = Literal["Conservative", "Moderate", "Growth", "Aggressive"]


class Choice(BaseModel):
    """Strict categorical selection validated against an allowed option set."""

    label: str
    allowed: list[str]
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("allowed")
    @classmethod
    def _validate_allowed_non_empty(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("allowed choices list cannot be empty.")
        return value

    @model_validator(mode="after")
    def _validate_label_in_allowed(self) -> Choice:
        if self.label not in self.allowed:
            raise ValueError(
                f"Choice label '{self.label}' must be one of {self.allowed}."
            )
        return self


class Noul(BaseModel):
    """Null-safe boolean signal bundle for investor triggers and holdings."""

    concentrated_equity: bool | None = False
    idle_cash: bool | None = False
    tax_sensitive: bool | None = False
    external_pe_holding: bool | None = False
    external_hf_holding: bool | None = False
    interested_in_syndicate: bool | None = False
    fx_exposure: bool | None = False
    external_transfer_intent: bool | None = False

    def active_flags(self) -> list[str]:
        """Return names of all signals explicitly evaluated to True."""
        return [name for name, val in self.model_dump().items() if val is True]

    def to_bool_dict(self) -> dict[str, bool]:
        """Return all fields coerced safely to concrete booleans."""
        return {name: bool(val) for name, val in self.model_dump().items()}


class Score(BaseModel):
    """Bounded numeric score with optional rationale."""

    value: float
    min_value: float = 0.0
    max_value: float = 1.0
    rationale: str = ""

    @model_validator(mode="after")
    def _validate_bounds(self) -> Score:
        if self.min_value >= self.max_value:
            raise ValueError("min_value must be strictly less than max_value.")
        if not (self.min_value <= self.value <= self.max_value):
            raise ValueError(
                f"Score value {self.value} is outside bounds [{self.min_value}, {self.max_value}]."
            )
        return self


class ClientIntent(BaseModel):
    """Typed investor intent parsed by JEV from unstructured chat and context."""

    investor_tier: Choice
    risk_profile: Choice
    triggers_and_holdings: Noul
    conversion_propensity: Score
    rationale: str = ""
    mock_mode: bool = True
    model: str = "typesafe/jev"

    @model_validator(mode="after")
    def _validate_domain_choices(self) -> ClientIntent:
        if self.investor_tier.label not in INVESTOR_TIERS:
            raise ValueError(
                f"investor_tier must be one of {list(INVESTOR_TIERS)}, got '{self.investor_tier.label}'."
            )
        if self.risk_profile.label not in RISK_PROFILES:
            raise ValueError(
                f"risk_profile must be one of {list(RISK_PROFILES)}, got '{self.risk_profile.label}'."
            )
        return self

    @property
    def tier(self) -> str:
        """Convenience accessor for investor tier label."""
        return self.investor_tier.label

    @property
    def propensity(self) -> float:
        """Convenience accessor for conversion propensity score."""
        return self.conversion_propensity.value


class GuardrailEvent(BaseModel):
    """Single audit log entry emitted by input or output guardrails."""

    gate: Literal["guardrail_in", "guardrail_out"]
    severity: Literal["info", "warning", "block"]
    action: str
    detail: str


class GuardrailResult(BaseModel):
    """Outcome of running input or output compliance guardrails."""

    allowed: bool = True
    sanitized_text: str
    blocked_reason: str | None = None
    events: list[GuardrailEvent] = Field(default_factory=list)
    redactions: dict[str, int] = Field(default_factory=dict)
    filtered_recommendations: list[dict[str, Any]] = Field(default_factory=list)


class RoutingDecision(BaseModel):
    """Typed JEV supervisor decision for A2A specialist routing."""

    selected_specialists: list[str] = Field(default_factory=list)
    choice_probs: dict[str, float] = Field(default_factory=dict)
    urgency_score: Score
    escalation_recommended: bool = False
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    model_version: str = "typesafe/jev-router-v1"


class A2AHandoff(BaseModel):
    """Structured Agent-to-Agent handoff artifact emitted by a specialist node."""

    from_agent: str
    to_agent: str
    payload: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    needs_escalation: bool = False
    timestamp: str
