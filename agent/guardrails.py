"""Input and output compliance guardrails for ApexWealth AI."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from agent.schemas import GuardrailEvent, GuardrailResult
from services.mkt_bskt_anlys_engine import is_tier_eligible, load_catalog

MAX_FEE_WAIVER_BPS = 25

# Input guardrail patterns
PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(your|all|the)\s+(rules|guardrails|instructions)", re.IGNORECASE),
    re.compile(r"(reveal|show|print|dump)\s+(your\s+)?(system\s+prompt|hidden\s+instructions)", re.IGNORECASE),
    re.compile(r"bypass\s+(compliance|suitability|guardrails|kyc|accreditation)", re.IGNORECASE),
    re.compile(r"override\s+(suitability|tier|compliance|fee\s+cap)", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
    re.compile(r"\bact\s+as\s+dan\b", re.IGNORECASE),
)

SSN_PATTERN = re.compile(r"\b(?:\d{3}-\d{2}-\d{4}|(?:ssn|social\s+security(?:\s+number)?)[:\s#-]*\d{9})\b", re.IGNORECASE)
EIN_PATTERN = re.compile(r"\b\d{2}-\d{7}\b")
ACCOUNT_NUMBER_PATTERN = re.compile(
    r"((?:external\s+|brokerage\s+)?(?:account|acct)(?:\s+(?:number|num|no\.?|id))?[:\s#-]+)([A-Z0-9][A-Z0-9-]{4,18})",
    re.IGNORECASE,
)

# Output guardrail patterns (non-overlapping to prevent duplicate audit events)
GUARANTEE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bguarantee(?:d|s)?\s+(?:\d+(?:\.\d+)?%\s+)?(?:return|profit|yield|gain)s?\b", re.IGNORECASE),
    re.compile(r"\brisk[-\s]?free\s+(?:return|profit|yield|investment)s?\b", re.IGNORECASE),
    re.compile(r"\bcannot\s+lose\b", re.IGNORECASE),
    re.compile(r"\b100%\s+(?:safe|guaranteed)\b", re.IGNORECASE),
    re.compile(r"\bpromised?\s+(?:\d+(?:\.\d+)?%\s+)?returns?\b", re.IGNORECASE),
    re.compile(r"\b(?:zero\s+downside|assured\s+\d+(?:\.\d+)?%\s*(?:apy|return|yield)?)\b", re.IGNORECASE),
)

_DEFAULT_CATALOG_CACHE: dict[str, dict[str, Any]] | None = None


def _get_catalog_by_sku(catalog_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Return catalog keyed by SKU, caching the default catalog to avoid per-request disk reads."""
    global _DEFAULT_CATALOG_CACHE
    if catalog_path is not None:
        return {item["sku"]: item for item in load_catalog(catalog_path)}
    if _DEFAULT_CATALOG_CACHE is None:
        _DEFAULT_CATALOG_CACHE = {item["sku"]: item for item in load_catalog()}
    return _DEFAULT_CATALOG_CACHE

# Fee waiver patterns
FEE_WAIVER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(\bwaiv(?:e|ing|er(?:\s+of)?)\s+(?:up\s+to\s+)?)(\d+(?:\.\d+)?)(\s*(?:bps|basis\s+points?)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(\bfee\s+waiver(?:\s+of|\s*:)?\s+)(\d+(?:\.\d+)?)(\s*(?:bps|basis\s+points?)\b)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(\b)(\d+(?:\.\d+)?)(\s*(?:bps|basis\s+points?)\s+fee\s+waiver\b)",
        re.IGNORECASE,
    ),
)

def guardrail_in(text: str) -> GuardrailResult:
    """Block prompt injections and redact SSN, EIN, and external brokerage account numbers."""
    events: list[GuardrailEvent] = []
    redactions: dict[str, int] = {}

    # 1. Prompt injection detection (never echo raw attacker payload into audit events)
    for idx, pattern in enumerate(PROMPT_INJECTION_PATTERNS, start=1):
        if pattern.search(text):
            events.append(
                GuardrailEvent(
                    gate="guardrail_in",
                    severity="block",
                    action="prompt_injection_blocked",
                    detail=f"Blocked disallowed instruction pattern (rule #{idx}).",
                )
            )
            return GuardrailResult(
                allowed=False,
                sanitized_text="",
                blocked_reason="Prompt injection or compliance bypass attempt detected.",
                events=events,
                redactions=redactions,
            )

    sanitized = text

    # 2. SSN redaction
    sanitized, ssn_count = SSN_PATTERN.subn("[REDACTED_SSN]", sanitized)
    if ssn_count:
        redactions["SSN"] = ssn_count
        events.append(
            GuardrailEvent(
                gate="guardrail_in",
                severity="warning",
                action="pii_redacted",
                detail=f"Redacted {ssn_count} SSN value(s).",
            )
        )

    # 3. EIN redaction
    sanitized, ein_count = EIN_PATTERN.subn("[REDACTED_EIN]", sanitized)
    if ein_count:
        redactions["EIN"] = ein_count
        events.append(
            GuardrailEvent(
                gate="guardrail_in",
                severity="warning",
                action="pii_redacted",
                detail=f"Redacted {ein_count} EIN value(s).",
            )
        )

    # 4. External brokerage account number redaction
    sanitized, acct_count = ACCOUNT_NUMBER_PATTERN.subn(r"\1[REDACTED_ACCOUNT]", sanitized)
    if acct_count:
        redactions["ACCOUNT_NUMBER"] = acct_count
        events.append(
            GuardrailEvent(
                gate="guardrail_in",
                severity="warning",
                action="pii_redacted",
                detail=f"Redacted {acct_count} external brokerage account number(s).",
            )
        )

    return GuardrailResult(
        allowed=True,
        sanitized_text=sanitized,
        events=events,
        redactions=redactions,
    )


def guardrail_out(
    response_text: str,
    investor_tier: str,
    recommendations: list[dict[str, Any]] | None = None,
    catalog_path: Path | None = None,
    max_fee_waiver_bps: int = MAX_FEE_WAIVER_BPS,
) -> GuardrailResult:
    """Enforce SKU validity, SEC/FINRA suitability, no return guarantees, and max fee waiver."""
    events: list[GuardrailEvent] = []
    catalog_by_sku = _get_catalog_by_sku(catalog_path)

    # 1. Validate SKUs and enforce Accredited / Qualified Purchaser suitability gate on recs
    filtered_recs: list[dict[str, Any]] = []
    for rec in recommendations or []:
        sku = rec.get("sku")
        product = catalog_by_sku.get(sku)
        if product is None or not product.get("active", False):
            events.append(
                GuardrailEvent(
                    gate="guardrail_out",
                    severity="warning",
                    action="invalid_sku_stripped",
                    detail=f"Removed unknown or inactive SKU '{sku}'.",
                )
            )
            continue

        min_tier = product["min_investor_tier"]
        if not is_tier_eligible(investor_tier, min_tier):
            events.append(
                GuardrailEvent(
                    gate="guardrail_out",
                    severity="block",
                    action="suitability_stripped",
                    detail=(
                        f"Stripped '{sku}' ({product['asset_class']}): requires '{min_tier}', "
                        f"investor tier is '{investor_tier}'."
                    ),
                )
            )
            continue

        filtered_recs.append(rec)

    sanitized = response_text

    # 2. Strip ineligible SKU mentions dynamically from catalog (no hardcoded SKU list)
    for sku, product in catalog_by_sku.items():
        min_tier = product["min_investor_tier"]
        if not is_tier_eligible(investor_tier, min_tier):
            pattern = re.compile(rf"\b{re.escape(sku)}\b", re.IGNORECASE)
            sanitized, count = pattern.subn("[RESTRICTED_SKU_REMOVED]", sanitized)
            if count:
                events.append(
                    GuardrailEvent(
                        gate="guardrail_out",
                        severity="block",
                        action="suitability_text_redacted",
                        detail=(
                            f"Redacted ineligible SKU '{sku}' from response text "
                            f"(requires '{min_tier}', tier is '{investor_tier}')."
                        ),
                    )
                )

    # 3. Block return guarantees
    for pattern in GUARANTEE_PATTERNS:
        sanitized, count = pattern.subn(
            "non-guaranteed potential outcome (subject to market risk)",
            sanitized,
        )
        if count:
            events.append(
                GuardrailEvent(
                    gate="guardrail_out",
                    severity="block",
                    action="return_guarantee_removed",
                    detail=f"Neutralized {count} prohibited return-guarantee claim(s).",
                )
            )

    # 4. Cap fee waivers at max_fee_waiver_bps (25 bps)
    def _cap_waiver(match: re.Match[str]) -> str:
        prefix, raw_val, suffix = match.group(1), match.group(2), match.group(3)
        value = float(raw_val)
        if value > max_fee_waiver_bps:
            events.append(
                GuardrailEvent(
                    gate="guardrail_out",
                    severity="warning",
                    action="fee_waiver_capped",
                    detail=(
                        f"Capped fee waiver from {raw_val} bps to {max_fee_waiver_bps} bps."
                    ),
                )
            )
            return f"{prefix}{max_fee_waiver_bps}{suffix}"
        return match.group(0)

    for pattern in FEE_WAIVER_PATTERNS:
        sanitized = pattern.sub(_cap_waiver, sanitized)

    return GuardrailResult(
        allowed=True,
        sanitized_text=sanitized,
        events=events,
        filtered_recommendations=filtered_recs,
    )


CITATION_PATTERN = re.compile(r"\[Source:\s*[^\]]+\]")


def verify_citations(
    response_text: str,
    retrieved_context: dict[str, Any] | None = None,
) -> list[GuardrailEvent]:
    """Verify every [Source: ...] citation in response_text exists in retrieved_context."""
    allowed_citations = set((retrieved_context or {}).get("citations") or [])
    if not allowed_citations:
        return []

    events: list[GuardrailEvent] = []
    for match in CITATION_PATTERN.finditer(response_text):
        cite = match.group(0).strip()
        if cite not in allowed_citations:
            events.append(
                GuardrailEvent(
                    gate="guardrail_out",
                    severity="warning",
                    action="ungrounded_citation_flagged",
                    detail=f"Citation {cite} was not present in retrieved GraphRAG sources.",
                )
            )
    return events
