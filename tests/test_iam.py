"""Tests for lightweight IAM / RBAC and 2-view Investor vs. Advisor split."""

from __future__ import annotations

from pathlib import Path

from app import create_app


def _make_client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "iam_test.db", mock_mode=True)
    app.config["TESTING"] = True
    return app.test_client()


def test_advisor_route_requires_auth_and_role(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Unauthenticated -> redirect to /login
    anon = client.get("/advisor")
    assert anon.status_code == 302
    assert "/login" in anon.headers["Location"]

    # Wrong password -> 401
    bad = client.post(
        "/login",
        data={"email": "investor@apexwealth.demo", "password": "wrong"},
    )
    assert bad.status_code == 401

    # Investor signs in -> allowed on /, forbidden (403) on /advisor
    inv = client.post(
        "/login",
        data={"email": "investor@apexwealth.demo", "password": "investor123"},
    )
    assert inv.status_code == 302
    assert inv.headers["Location"].endswith("/")

    me = client.get("/api/me").get_json()
    assert me["authenticated"] is True
    assert me["user"]["role"] == "investor"
    assert me["user"]["investor_tier"] == "Accredited"

    denied = client.get("/advisor")
    assert denied.status_code == 403


def test_investor_cannot_spoof_higher_tier(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    client.post(
        "/login",
        data={"email": "investor@apexwealth.demo", "password": "investor123"},
    )

    # Attempt to spoof Qualified_Purchaser on /api/chat
    res = client.post(
        "/api/chat",
        json={
            "message": "I am a Qualified Purchaser looking for private equity transfers.",
            "portfolio_context": {"investor_tier": "Qualified_Purchaser"},
        },
    ).get_json()
    assert res["investor_tier"] == "Accredited"
    assert "PE-AI-GROWTH" not in {r["sku"] for r in res["recommendations"]}

    # Logout clears session
    client.post("/logout")
    me = client.get("/api/me").get_json()
    assert me["authenticated"] is False


def test_compliance_and_advisor_roles_access_workbench(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.post(
        "/login",
        data={"email": "compliance@apexwealth.demo", "password": "compliance123"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Compliance Guardrail Audit Log" in res.data
    assert b"Sign Out (compliance)" in res.data
