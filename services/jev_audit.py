"""Append-only JSONL audit trail for JEV System-One decisions."""

from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_AUDIT_PATH = Path(__file__).resolve().parent.parent / "data" / "runtime" / "jev_audit.jsonl"
_LOCK = threading.Lock()


def _resolve_audit_path(audit_path: Path | None = None) -> Path:
    if audit_path is not None:
        return Path(audit_path)
    env_override = os.getenv("JEV_AUDIT_PATH", "").strip()
    if env_override:
        return Path(env_override)
    return DEFAULT_AUDIT_PATH


def log_jev_decision(
    decision_type: str,
    choice_probs: dict[str, float],
    selected_labels: list[str],
    confidence: float,
    input_state_projection: dict[str, Any],
    model_version: str = "typesafe/jev",
    mock_mode: bool = True,
    task_id: str | None = None,
    thread_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    audit_path: Path | None = None,
) -> dict[str, Any]:
    """Append a single JEV decision record to the immutable JSONL audit trail."""
    record: dict[str, Any] = {
        "audit_id": f"jev-{uuid.uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "decision_type": decision_type,
        "task_id": task_id,
        "thread_id": thread_id,
        "model_version": model_version,
        "mock_mode": bool(mock_mode),
        "selected_labels": list(selected_labels),
        "choice_probs": {k: round(float(v), 4) for k, v in choice_probs.items()},
        "confidence": round(max(0.0, min(1.0, float(confidence))), 4),
        "input_state_projection": input_state_projection,
        "metadata": metadata or {},
    }
    target = _resolve_audit_path(audit_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, sort_keys=True) + "\n"
    with _LOCK:
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line)
    return record


def read_audit_log(
    limit: int = 50,
    decision_type: str | None = None,
    audit_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Read the most recent JEV decision records from the append-only JSONL log."""
    target = _resolve_audit_path(audit_path)
    if not target.exists():
        return []
    lines = target.read_text(encoding="utf-8").splitlines()
    records: list[dict[str, Any]] = []
    for raw in reversed(lines):
        raw = raw.strip()
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if decision_type and item.get("decision_type") != decision_type:
            continue
        records.append(item)
        if len(records) >= limit:
            break
    return records
