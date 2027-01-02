"""Tests for A2A upgrades: IPS profiles, deterministic quant, JEV routing audit trail,
typed handoff artifacts, and iterative Quant <-> Compliance loop.
"""

from __future__ import annotations

from pathlib import Path

from agent.a2a import (
    SPECIALIST_SKILLS,
    build_a2a_handoffs,
    execute_a2a_task,
    route_specialists_jev,
)
from agent.graph import run_advisor
from services.jev_audit import log_jev_decision, read_audit_log
from services.openrouter_client import OpenRouterClient
from services.portfolio_quant import (
    compute_drift,
    generate_rebalance_proposal,
    get_ips_profile,
    load_ips_profiles,
    load_market_events,
    simulate_tlh,
    validate_proposal_compliance,
)


def test_mock_ips_profiles_and_market_events_loaded() -> None:
    profiles = load_ips_profiles()
    assert len(profiles) == 3
    ids = {p["profile_id"] for p in profiles}
    assert ids == {"ips-eng-retail", "ips-eng-accredited", "ips-eng-qp"}

    events = load_market_events()
    assert len(events) >= 1
    assert events[0]["event_id"] == "evt-vol-spike-2027-01"
    assert events[0]["vix_level"] > 25.0


def test_deterministic_drift_tlh_and_hard_compliance() -> None:
    profile = get_ips_profile("ips-eng-accredited")
    assert profile is not None
    event = load_market_events()[0]

    drift = compute_drift(profile, market_event=event)
    assert drift["needs_rebalance"] is True
    assert "AAPL" in drift["concentration_breaches"]

    tlh = simulate_tlh(profile, market_event=event)
    assert any(c["ticker"] == "TLT" for c in tlh)
    assert all(c["wash_sale_window_days"] == 30 for c in tlh)

    proposal = generate_rebalance_proposal(profile, market_event=event, enforce_constraints=True)
    issues = validate_proposal_compliance(proposal, profile)
    assert issues == []

    # Inject a restricted-list violation manually and ensure hard validator catches it
    bad_proposal = {
        **proposal,
        "trades": [
            *proposal["trades"],
            {"ticker": "MSFT", "action": "BUY", "delta_pct": 2.0, "delta_usd": 37000.0, "asset_class": "Single Stock"},
        ],
    }
    bad_issues = validate_proposal_compliance(bad_proposal, profile)
    assert any("RESTRICTED_LIST_VIOLATION" in i for i in bad_issues)


def test_jev_supervisor_routing_and_audit_trail(tmp_path: Path) -> None:
    profile = get_ips_profile("ips-eng-retail")
    event = load_market_events()[0]

    decision = route_specialists_jev(
        query="Should we rebalance after the volatility spike and check tax-loss harvesting?",
        ips_profile=profile,
        market_event=event,
    )
    assert set(decision.choice_probs.keys()) == {s["id"] for s in SPECIALIST_SKILLS}
    assert "portfolio_risk" in decision.selected_specialists
    assert "tax_rsu_analyst" in decision.selected_specialists
    assert "regulatory_compliance" in decision.selected_specialists
    assert decision.escalation_recommended is True

    audit_file = tmp_path / "jev_audit.jsonl"
    rec = log_jev_decision(
        decision_type="a2a_routing",
        choice_probs=decision.choice_probs,
        selected_labels=decision.selected_specialists,
        confidence=decision.confidence,
        input_state_projection={"profile_id": "ips-eng-retail"},
        model_version=decision.model_version,
        mock_mode=True,
        thread_id="t-audit-1",
        audit_path=audit_file,
    )
    rows = read_audit_log(limit=10, audit_path=audit_file)
    assert len(rows) == 1
    assert rows[0]["audit_id"] == rec["audit_id"]
    assert rows[0]["model_version"] == "typesafe/jev-router-v1"
    assert rows[0]["choice_probs"]["portfolio_risk"] >= 0.9


def test_graph_quant_compliance_loop_and_a2a_handoffs(tmp_path: Path, monkeypatch) -> None:
    audit_file = tmp_path / "graph_audit.jsonl"
    monkeypatch.setenv("JEV_AUDIT_PATH", str(audit_file))

    profile = get_ips_profile("ips-eng-accredited")
    event = load_market_events()[0]
    assert profile is not None

    result = run_advisor(
        user_message="Rebalance my portfolio after the volatility spike and review TLH options.",
        client=OpenRouterClient(mock_mode=True),
        ips_profile=profile,
        market_event=event,
        thread_id="t-quant-loop-1",
    )

    assert result["rebalance_proposal"] is not None
    assert result["proposal_compliance_issues"] == []
    assert len(result["a2a_handoffs"]) >= 2
    assert len(result["jev_audit_ids"]) == 2
    assert all("from_agent" in h and "to_agent" in h and "payload" in h for h in result["a2a_handoffs"])

    audit_rows = read_audit_log(limit=10, audit_path=audit_file)
    assert {r["decision_type"] for r in audit_rows} == {"intent_extraction", "a2a_routing"}

    task = execute_a2a_task("Rebalance after vol spike", result, task_id="task-quant-1")
    artifact_names = {a["name"] for a in task["artifacts"]}
    assert {"handoffs", "rebalance_proposal", "jev_audit_ids"}.issubset(artifact_names)
    assert task["status"]["state"] == "completed"


def test_unresolved_compliance_issue_escalates_to_hitl() -> None:
    handoffs = build_a2a_handoffs(
        specialists=["regulatory_compliance"],
        specialist_notes=[{"agent": "regulatory_compliance", "note": "Violation detected."}],
        proposal_compliance_issues=["RESTRICTED_LIST_VIOLATION: MSFT"],
    )
    assert handoffs[0]["needs_escalation"] is True

    task = execute_a2a_task(
        "Force trade MSFT",
        {
            "final_response": "Escalated.",
            "proposal_compliance_issues": ["RESTRICTED_LIST_VIOLATION: MSFT"],
            "a2a_handoffs": handoffs,
            "specialists_invoked": ["regulatory_compliance"],
        },
        task_id="task-hitl-1",
    )
    assert task["status"]["state"] == "input-required"


def test_http_rebalance_ips_audit_and_a2a_wiring(tmp_path: Path, monkeypatch) -> None:
    from app import create_app

    audit_file = tmp_path / "http_audit.jsonl"
    monkeypatch.setenv("JEV_AUDIT_PATH", str(audit_file))

    app = create_app(db_path=tmp_path / "http_a2a.db", mock_mode=True)
    app.config["TESTING"] = True
    client = app.test_client()

    profs = client.get("/api/ips-profiles").get_json()
    assert profs["count"] == 3

    evts = client.get("/api/market-events").get_json()
    assert evts["count"] >= 1

    reb = client.post(
        "/api/rebalance",
        json={
            "ips_profile_id": "ips-eng-accredited",
            "event_id": "evt-vol-spike-2027-01",
            "enforce_constraints": True,
        },
    )
    assert reb.status_code == 200
    reb_data = reb.get_json()
    assert reb_data["compliant"] is True
    assert reb_data["proposal"]["profile_id"] == "ips-eng-accredited"

    # Trigger full A2A rebalance task over HTTP
    a2a_res = client.post(
        "/a2a/tasks",
        json={
            "message": "Rebalance after the volatility spike and review TLH.",
            "ips_profile_id": "ips-eng-accredited",
            "event_id": "evt-vol-spike-2027-01",
        },
    )
    assert a2a_res.status_code == 201
    task = a2a_res.get_json()
    artifact_names = {a["name"] for a in task["artifacts"]}
    assert {"handoffs", "rebalance_proposal", "jev_audit_ids"}.issubset(artifact_names)

    audit = client.get("/api/jev-audit?limit=10").get_json()
    assert audit["count"] >= 2
    assert {r["decision_type"] for r in audit["records"]}.issuperset(
        {"intent_extraction", "a2a_routing"}
    )
