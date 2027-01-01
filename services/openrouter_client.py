"""OpenRouter API client with deterministic MOCK_MODE support."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from dotenv import load_dotenv

load_dotenv()

DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_CHAT_MODEL = "openai/gpt-4o-mini"
DEFAULT_JEV_MODEL = "openai/gpt-4o-mini"


def _parse_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse strict JSON from LLM output, tolerating ```json markdown fences."""
    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return json.loads(cleaned)


class OpenRouterClient:
    """Thin OpenAI-compatible client targeting OpenRouter with MOCK_MODE fallback."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        chat_model: str | None = None,
        jev_model: str | None = None,
        mock_mode: bool | None = None,
    ) -> None:
        self.mock_mode = (
            _parse_bool(os.getenv("MOCK_MODE"), default=True)
            if mock_mode is None
            else mock_mode
        )
        self.api_key = api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY", "")
        self.base_url = base_url or os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL)
        self.chat_model = chat_model or os.getenv("CHAT_MODEL", DEFAULT_CHAT_MODEL)
        self.jev_model = jev_model or os.getenv("JEV_MODEL", DEFAULT_JEV_MODEL)
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            if not self.api_key:
                raise ValueError(
                    "OPENROUTER_API_KEY is required when MOCK_MODE=false."
                )
            from openai import OpenAI

            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 400,
    ) -> dict[str, Any]:
        """Run a chat completion via OpenRouter or return a deterministic mock response."""
        target_model = model or self.chat_model
        if self.mock_mode:
            last_user = next(
                (m["content"] for m in reversed(messages) if m.get("role") == "user"),
                "",
            )
            return {
                "model": target_model,
                "mock_mode": True,
                "content": self._mock_chat_response(last_user),
            }

        client = self._get_client()
        response = client.chat.completions.create(
            model=target_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        content = response.choices[0].message.content or ""
        return {
            "model": target_model,
            "mock_mode": False,
            "content": content,
        }

    def embed(
        self,
        texts: list[str],
        model: str = "openai/text-embedding-3-small",
    ) -> list[list[float]]:
        """Create dense embeddings via OpenRouter/OpenAI client."""
        client = self._get_client()
        response = client.embeddings.create(model=model, input=texts)
        return [item.embedding for item in response.data]

    def extract_jev(
        self,
        text: str,
        portfolio_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Extract typed JEV payload (investor_tier Choice, Noul triggers, Score propensity)."""
        if self.mock_mode:
            return self._mock_jev_extract(text, portfolio_context or {})

        system_prompt = (
            "You are a JEV structured extractor for US wealth management. "
            "Return strict JSON with keys: investor_tier (Retail|Accredited|Qualified_Purchaser), "
            "risk_profile (Conservative|Moderate|Growth|Aggressive), "
            "triggers_and_holdings (dict of booleans: concentrated_equity, idle_cash, "
            "tax_sensitive, external_pe_holding, external_hf_holding, "
            "interested_in_syndicate, fx_exposure, external_transfer_intent), "
            "conversion_propensity (float 0.0 to 1.0), and rationale (string)."
        )
        user_payload = json.dumps({"text": text, "portfolio_context": portfolio_context or {}})
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ]
        try:
            result = self.chat_completion(
                messages=messages,
                model=self.jev_model,
                temperature=0.0,
                max_tokens=300,
            )
            used_model = self.jev_model
        except Exception as exc:
            if self.jev_model == self.chat_model:
                raise
            # Fallback to CHAT_MODEL when JEV_MODEL (e.g. typesafe/jev) is not hosted on OpenRouter
            result = self.chat_completion(
                messages=messages,
                model=self.chat_model,
                temperature=0.0,
                max_tokens=300,
            )
            used_model = self.chat_model
        parsed = _extract_json_object(result["content"])
        parsed["mock_mode"] = False
        parsed["model"] = used_model
        return parsed

    def _mock_chat_response(self, user_text: str) -> str:
        snippet = re.sub(r"\s+", " ", user_text).strip()[:120]
        return (
            f"[MOCK {self.chat_model}] Based on your profile context ('{snippet}'), "
            "consider pairing your core equity exposure with a tax-aware diversification "
            "sleeve and checking eligible transfer or primary-market options. "
            "No performance is guaranteed; suitability verification applies before execution."
        )

    def _mock_jev_extract(
        self,
        text: str,
        portfolio_context: dict[str, Any],
    ) -> dict[str, Any]:
        lower = text.lower()
        explicit_tier = portfolio_context.get("investor_tier")

        has_pe = any(k in lower for k in ["private equity", " pe ", "pe fund", "lp interest"])
        has_hf = any(k in lower for k in ["hedge fund", " hf ", "multi-strat"])
        has_otc = any(k in lower for k in ["otc", "prepaid forward", "total return swap"])
        has_syndicate = any(k in lower for k in ["ipo", "syndicate", "ioi", "new issue"])
        has_fx = any(k in lower for k in ["forex", "fx", "eur", "gbp", "currency", "cross-border"])
        has_rsu = any(k in lower for k in ["rsu", "iso", "concentrated", "stock option", "vesting"])
        has_cash = any(k in lower for k in ["idle cash", "cash", "t-bill", "treasury", "liquidity"])
        has_tax = any(k in lower for k in ["tax", "amt", "capital gain", "corporate bond", "harvest"])
        has_transfer = any(k in lower for k in ["transfer", "acats", "move from", "off-platform", "external"])

        if explicit_tier in {"Retail", "Accredited", "Qualified_Purchaser"}:
            tier = explicit_tier
        elif any(k in lower for k in ["qualified purchaser", "qp", "$5m", "$10m", "$15m", "10m", "20m"]) or has_pe or has_hf or has_otc:
            tier = "Qualified_Purchaser"
        elif any(k in lower for k in ["accredited", "$1m", "$2m", "$3m", "2m", "3m"]) or has_syndicate or "structured" in lower:
            tier = "Accredited"
        else:
            tier = "Retail"

        if any(k in lower for k in ["aggressive", "high growth", "alpha"]):
            risk_profile = "Aggressive"
        elif any(k in lower for k in ["conservative", "preserve", "capital preservation"]):
            risk_profile = "Conservative"
        elif any(k in lower for k in ["moderate", "balanced", "income"]):
            risk_profile = "Moderate"
        else:
            risk_profile = "Growth"

        signal_count = sum(
            [has_pe, has_hf, has_otc, has_syndicate, has_fx, has_rsu, has_cash, has_tax, has_transfer]
        )
        propensity = round(min(0.95, 0.35 + (0.10 * signal_count)), 2)

        return {
            "investor_tier": tier,
            "risk_profile": risk_profile,
            "triggers_and_holdings": {
                "concentrated_equity": has_rsu,
                "idle_cash": has_cash,
                "tax_sensitive": has_tax,
                "external_pe_holding": has_pe,
                "external_hf_holding": has_hf,
                "interested_in_syndicate": has_syndicate,
                "fx_exposure": has_fx,
                "external_transfer_intent": has_transfer,
            },
            "conversion_propensity": propensity,
            "rationale": f"Deterministic mock JEV extraction ({signal_count} intent signals detected).",
            "mock_mode": True,
            "model": self.jev_model,
        }
