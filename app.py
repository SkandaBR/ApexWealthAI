"""Flask REST API & Wealth Copilot Portal for ApexWealth AI."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_cors import CORS

from agent.a2a import build_agent_card, execute_a2a_task, resolve_a2a_task
from agent.graph import build_advisor_graph
from evals.run_evals import evaluate_suite
from services.data_gen import generate_transactions, save_transactions, seed_sqlite
from services.graph_kb import build_wealth_graph
from services.iam import (
    authenticate_user,
    can_override_tier,
    get_current_user,
    init_iam_tables,
    require_roles,
)
from services.mkt_bskt_anlys_engine import MarketBasketEngine, is_tier_eligible
from services.jev_audit import read_audit_log
from services.openrouter_client import OpenRouterClient
from services.pdf_ingest import load_regulatory_chunks
from services.portfolio_quant import (
    generate_rebalance_proposal,
    get_ips_profile,
    load_ips_profiles,
    load_market_events,
    validate_proposal_compliance,
)
from services.wiki_renderer import list_wiki_pages, load_wiki_page

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DEFAULT_DB_PATH = BASE_DIR / os.getenv("SQLITE_DB_PATH", "data/runtime/apexwealth.db")


def _connect_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def _ensure_seeded(db_path: Path) -> None:
    """Auto-seed synthetic transactions and SQLite DB if missing (ephemeral disk safe)."""
    tx_path = DATA_DIR / "transactions.json"
    if not tx_path.exists():
        txs = generate_transactions()
        save_transactions(txs, output_path=tx_path)

    needs_seed = not db_path.exists()
    if not needs_seed:
        with sqlite3.connect(db_path) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not {"products", "co_adoption_transactions"}.issubset(tables):
                needs_seed = True
            else:
                prod_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
                tx_count = conn.execute(
                    "SELECT COUNT(*) FROM co_adoption_transactions"
                ).fetchone()[0]
                if prod_count == 0 or tx_count == 0:
                    needs_seed = True

    if needs_seed:
        seed_sqlite(
            catalog_path=DATA_DIR / "catalog.json",
            transactions_path=tx_path,
            db_path=db_path,
        )

    load_regulatory_chunks()

    graph_path = DATA_DIR / "wealth_graph.json"
    if not graph_path.exists():
        build_wealth_graph(
            catalog_path=DATA_DIR / "catalog.json",
            output_path=graph_path,
        )


def _init_app_tables(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _ensure_seeded(db_path)
    with _connect_db(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS advisor_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                investor_tier TEXT,
                blocked INTEGER NOT NULL,
                sanitized_message TEXT NOT NULL,
                recommended_skus_json TEXT NOT NULL,
                guardrail_events_json TEXT NOT NULL,
                mock_mode INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS syndicate_iois (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                sku TEXT NOT NULL,
                deal_code TEXT NOT NULL,
                investor_tier TEXT NOT NULL,
                amount_usd REAL NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS a2a_tasks (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                status_state TEXT NOT NULL,
                status_message TEXT NOT NULL,
                message TEXT NOT NULL,
                investor_tier TEXT,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def create_app(
    db_path: Path | None = None,
    mock_mode: bool | None = None,
) -> Flask:
    """Application factory for ApexWealth AI Flask portal."""
    app = Flask(__name__, template_folder="templates")
    app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    allowed_origins = [
        origin.strip()
        for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]
    if allowed_origins:
        CORS(app, resources={r"/api/*": {"origins": allowed_origins}})

    resolved_db = Path(db_path) if db_path else DEFAULT_DB_PATH
    _init_app_tables(resolved_db)
    init_iam_tables(resolved_db)

    openrouter_client = OpenRouterClient(mock_mode=mock_mode)
    mkt_bskt_anlys_engine = MarketBasketEngine()
    advisor_graph = build_advisor_graph(client=openrouter_client, mkt_bskt_anlys_engine=mkt_bskt_anlys_engine)
    evals_cache: dict[str, Any] = {}

    app.config["DB_PATH"] = resolved_db
    app.config["OPENROUTER_CLIENT"] = openrouter_client
    app.config["MKT_BSKT_ANLYS_ENGINE"] = mkt_bskt_anlys_engine
    app.config["ADVISOR_GRAPH"] = advisor_graph

    @app.errorhandler(Exception)
    def handle_api_exception(exc: Exception):
        from werkzeug.exceptions import HTTPException

        if isinstance(exc, HTTPException):
            if request.path.startswith(("/api/", "/a2a/")):
                return jsonify({"error": exc.description}), exc.code
            return exc
        if request.path.startswith(("/api/", "/a2a/")):
            return jsonify({"error": f"Server error: {type(exc).__name__}: {exc}"}), 500
        raise exc

    @app.get("/")
    def index():
        return render_template("investor.html", user=get_current_user())

    @app.get("/advisor")
    @require_roles("advisor", "compliance", "admin")
    def advisor_workbench():
        return render_template(
            "index.html",
            mock_mode=openrouter_client.mock_mode,
            chat_model=openrouter_client.chat_model,
            jev_model=openrouter_client.jev_model,
            wiki_pages=list_wiki_pages(),
            user=get_current_user(),
        )

    @app.route("/login", methods=["GET", "POST"])
    def login_page():
        next_url = request.values.get("next", "")
        if request.method == "POST":
            email = str(request.form.get("email", "")).strip()
            password = str(request.form.get("password", ""))
            user = authenticate_user(app.config["DB_PATH"], email, password)
            if not user:
                return (
                    render_template(
                        "login.html",
                        error="Invalid email or password.",
                        next_url=next_url,
                    ),
                    401,
                )
            session["user"] = user
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            if user["role"] in {"advisor", "compliance", "admin"}:
                return redirect(url_for("advisor_workbench"))
            return redirect(url_for("index"))
        return render_template("login.html", error=None, next_url=next_url)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/api/me")
    def api_me():
        user = get_current_user()
        if not user:
            return jsonify({"authenticated": False, "user": None})
        return jsonify({"authenticated": True, "user": user})

    @app.get("/wiki")
    def wiki_hub():
        return render_template("wiki.html", pages=list_wiki_pages())

    @app.get("/wiki/<slug>")
    def wiki_page(slug: str):
        page = load_wiki_page(slug)
        if not page:
            return jsonify({"error": f"Wiki page not found: {slug}"}), 404
        return render_template("wiki_page.html", page=page)

    @app.get("/api/wiki")
    def api_wiki():
        pages = list_wiki_pages()
        return jsonify({"count": len(pages), "pages": pages})

    @app.get("/health")
    def render_health():
        return jsonify({"status": "ok"}), 200

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "mock_mode": openrouter_client.mock_mode,
                "chat_model": openrouter_client.chat_model,
                "jev_model": openrouter_client.jev_model,
                "catalog_count": len(mkt_bskt_anlys_engine.catalog),
                "rules_count": int(len(mkt_bskt_anlys_engine.rules_df)),
            }
        )

    @app.get("/api/catalog")
    def catalog():
        tier = request.args.get("tier")
        items = mkt_bskt_anlys_engine.catalog
        if tier in {"Retail", "Accredited", "Qualified_Purchaser"}:
            items = [
                item
                for item in items
                if is_tier_eligible(tier, item["min_investor_tier"])
            ]
        return jsonify({"count": len(items), "products": items})

    @app.get("/api/syndicates")
    def syndicates():
        tier = request.args.get("tier", "Qualified_Purchaser")
        items = mkt_bskt_anlys_engine.get_active_syndicates(tier)
        return jsonify({"tier": tier, "count": len(items), "syndicates": items})

    @app.post("/api/chat")
    def chat():
        payload: dict[str, Any] = request.get_json(silent=True) or {}
        message = str(payload.get("message", "")).strip()
        if not message:
            return jsonify({"error": "Message is required."}), 400

        portfolio_context = payload.get("portfolio_context")
        if not isinstance(portfolio_context, dict):
            portfolio_context = {}

        # Server-side IAM authority: signed-in investors cannot spoof a higher investor tier
        user = get_current_user()
        if user and not can_override_tier(user):
            portfolio_context = {**portfolio_context, "investor_tier": user["investor_tier"]}

        chat_history = payload.get("chat_history")
        if not isinstance(chat_history, list):
            chat_history = []
        thread_id = str(payload.get("thread_id") or "").strip() or session.setdefault(
            "thread_id", f"sess-{secrets.token_hex(6)}"
        )

        # Optional deterministic Quant rebalancing context via IPS profile / market event
        ips_profile = payload.get("ips_profile") if isinstance(payload.get("ips_profile"), dict) else None
        ips_profile_id = str(payload.get("ips_profile_id") or portfolio_context.get("ips_profile_id") or "").strip()
        if not ips_profile and ips_profile_id:
            ips_profile = get_ips_profile(ips_profile_id)
        market_event = payload.get("market_event") if isinstance(payload.get("market_event"), dict) else None
        event_id = str(payload.get("event_id") or "").strip()
        if not market_event and event_id:
            market_event = next((e for e in load_market_events() if e.get("event_id") == event_id), None)

        result = advisor_graph.invoke(
            {
                "user_message": message,
                "portfolio_context": portfolio_context,
                "chat_history": chat_history,
                "thread_id": thread_id,
                "ips_profile": ips_profile,
                "market_event": market_event,
                "quant_revision_count": 0,
                "proposal_compliance_issues": [],
            },
            config={"configurable": {"thread_id": thread_id}},
        )

        # Persist sanitized interaction only (never raw PII)
        now = datetime.now(timezone.utc).isoformat()
        rec_skus = [r["sku"] for r in (result.get("recommendations") or [])]
        with _connect_db(app.config["DB_PATH"]) as conn:
            conn.execute(
                """
                INSERT INTO advisor_interactions (
                    created_at, investor_tier, blocked, sanitized_message,
                    recommended_skus_json, guardrail_events_json, mock_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    result.get("investor_tier"),
                    1 if result.get("blocked") else 0,
                    result.get("sanitized_message", ""),
                    json.dumps(rec_skus),
                    json.dumps(result.get("guardrail_events") or []),
                    1 if result.get("mock_mode", True) else 0,
                ),
            )
            conn.commit()

        return jsonify(
            {
                "blocked": bool(result.get("blocked", False)),
                "blocked_reason": result.get("blocked_reason"),
                "sanitized_message": result.get("sanitized_message", ""),
                "final_response": result.get("final_response", ""),
                "intent": result.get("intent"),
                "investor_tier": result.get("investor_tier"),
                "held_skus": result.get("held_skus") or [],
                "recommendations": result.get("recommendations") or [],
                "active_syndicates": result.get("active_syndicates") or [],
                "retrieved_context": result.get("retrieved_context") or {},
                "specialists_invoked": result.get("specialists_invoked") or [],
                "specialist_notes": result.get("specialist_notes") or [],
                "guardrail_events": result.get("guardrail_events") or [],
                "detail_level": result.get("detail_level", "summary"),
                "has_more_details": bool(result.get("has_more_details", False)),
                "thread_id": thread_id,
                "redactions": result.get("redactions") or {},
                "mock_mode": bool(result.get("mock_mode", True)),
                "model_used": result.get("model_used", openrouter_client.chat_model),
            }
        )

    @app.post("/api/ioi")
    def submit_ioi():
        payload: dict[str, Any] = request.get_json(silent=True) or {}
        sku = str(payload.get("sku", "")).strip()
        investor_tier = str(payload.get("investor_tier", "Retail")).strip()
        user = get_current_user()
        if user and not can_override_tier(user):
            investor_tier = user["investor_tier"]
        try:
            amount_usd = float(payload.get("amount_usd", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid amount_usd value."}), 400

        product = mkt_bskt_anlys_engine.catalog_by_sku.get(sku)
        if not product or not product.get("active", False):
            return jsonify({"error": f"Unknown or inactive syndicate SKU: {sku}"}), 404

        window = product.get("active_syndicate_window")
        if not isinstance(window, dict) or window.get("status") != "open":
            return jsonify({"error": f"No open syndicate window for SKU: {sku}"}), 400

        min_tier = product["min_investor_tier"]
        if not is_tier_eligible(investor_tier, min_tier):
            return (
                jsonify(
                    {
                        "error": (
                            f"Suitability gate blocked IOI: {sku} requires '{min_tier}', "
                            f"investor tier is '{investor_tier}'."
                        )
                    }
                ),
                403,
            )

        min_ioi = float(window.get("min_ioi_usd", 0))
        if amount_usd < min_ioi:
            return (
                jsonify(
                    {
                        "error": (
                            f"IOI amount ${amount_usd:,.0f} is below minimum "
                            f"${min_ioi:,.0f} for deal {window.get('deal_code')}."
                        )
                    }
                ),
                400,
            )

        now = datetime.now(timezone.utc).isoformat()
        deal_code = str(window.get("deal_code", ""))
        with _connect_db(app.config["DB_PATH"]) as conn:
            cur = conn.execute(
                """
                INSERT INTO syndicate_iois (
                    created_at, sku, deal_code, investor_tier, amount_usd, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, sku, deal_code, investor_tier, amount_usd, "submitted"),
            )
            ioi_id = cur.lastrowid
            conn.commit()

        return (
            jsonify(
                {
                    "id": ioi_id,
                    "created_at": now,
                    "sku": sku,
                    "deal_code": deal_code,
                    "investor_tier": investor_tier,
                    "amount_usd": amount_usd,
                    "status": "submitted",
                    "message": (
                        f"IOI recorded for {deal_code} ({sku}) — "
                        f"${amount_usd:,.0f} ({investor_tier})."
                    ),
                }
            ),
            201,
        )

    @app.get("/api/iois")
    def list_iois():
        with _connect_db(app.config["DB_PATH"]) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, created_at, sku, deal_code, investor_tier, amount_usd, status "
                "FROM syndicate_iois ORDER BY id DESC LIMIT 20"
            ).fetchall()
        return jsonify({"iois": [dict(r) for r in rows]})

    @app.get("/api/evals")
    def evals():
        refresh = request.args.get("refresh") == "1"
        if refresh or "report" not in evals_cache:
            evals_cache["report"] = evaluate_suite(mock_mode=True)
        return jsonify(evals_cache["report"])

    @app.get("/api/ips-profiles")
    def list_ips_profiles():
        profiles = load_ips_profiles()
        return jsonify({"count": len(profiles), "profiles": profiles})

    @app.get("/api/market-events")
    def list_market_events():
        events = load_market_events()
        return jsonify({"count": len(events), "events": events})

    @app.get("/api/jev-audit")
    def get_jev_audit():
        try:
            limit = max(1, min(100, int(request.args.get("limit", "20"))))
        except ValueError:
            limit = 20
        decision_type = request.args.get("decision_type", "").strip() or None
        records = read_audit_log(limit=limit, decision_type=decision_type)
        return jsonify({"count": len(records), "records": records})

    @app.post("/api/rebalance")
    def run_rebalance():
        payload: dict[str, Any] = request.get_json(silent=True) or {}
        profile_id = str(payload.get("ips_profile_id", "")).strip()
        profile = get_ips_profile(profile_id) if profile_id else None
        if not profile:
            return jsonify({"error": f"Unknown ips_profile_id: {profile_id}"}), 404
        event_id = str(payload.get("event_id", "")).strip()
        event = None
        if event_id:
            event = next((e for e in load_market_events() if e.get("event_id") == event_id), None)
        enforce = bool(payload.get("enforce_constraints", True))
        proposal = generate_rebalance_proposal(profile=profile, market_event=event, enforce_constraints=enforce)
        issues = validate_proposal_compliance(proposal, profile)
        return jsonify(
            {
                "proposal": proposal,
                "compliance_issues": issues,
                "compliant": len(issues) == 0,
            }
        )

    @app.get("/.well-known/agent.json")
    def agent_card():
        return jsonify(build_agent_card(base_url=request.host_url.rstrip("/")))

    @app.post("/a2a/tasks")
    def create_a2a_task():
        payload: dict[str, Any] = request.get_json(silent=True) or {}
        message = str(payload.get("message", "")).strip()
        if not message:
            return jsonify({"error": "Task message is required."}), 400
        portfolio_context = payload.get("portfolio_context")
        if not isinstance(portfolio_context, dict):
            portfolio_context = {}

        # Server-side IAM authority: signed-in investors cannot spoof a higher investor tier
        user = get_current_user()
        if user and not can_override_tier(user):
            portfolio_context = {**portfolio_context, "investor_tier": user["investor_tier"]}

        chat_history = payload.get("chat_history")
        if not isinstance(chat_history, list):
            chat_history = []
        thread_id = str(payload.get("thread_id") or "").strip() or session.setdefault(
            "thread_id", f"sess-{secrets.token_hex(6)}"
        )

        # Optional deterministic Quant rebalancing context via IPS profile / market event
        ips_profile = payload.get("ips_profile") if isinstance(payload.get("ips_profile"), dict) else None
        ips_profile_id = str(payload.get("ips_profile_id") or portfolio_context.get("ips_profile_id") or "").strip()
        if not ips_profile and ips_profile_id:
            ips_profile = get_ips_profile(ips_profile_id)
        market_event = payload.get("market_event") if isinstance(payload.get("market_event"), dict) else None
        event_id = str(payload.get("event_id") or "").strip()
        if not market_event and event_id:
            market_event = next((e for e in load_market_events() if e.get("event_id") == event_id), None)

        result = advisor_graph.invoke(
            {
                "user_message": message,
                "portfolio_context": portfolio_context,
                "chat_history": chat_history,
                "thread_id": thread_id,
                "ips_profile": ips_profile,
                "market_event": market_event,
                "quant_revision_count": 0,
                "proposal_compliance_issues": [],
            },
            config={"configurable": {"thread_id": thread_id}},
        )
        task = execute_a2a_task(message=message, advisor_result=result)
        with _connect_db(app.config["DB_PATH"]) as conn:
            conn.execute(
                """
                INSERT INTO a2a_tasks (
                    id, created_at, status_state, status_message,
                    message, investor_tier, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task["id"],
                    task["created_at"],
                    task["status"]["state"],
                    task["status"]["message"],
                    task["message"],
                    task.get("investor_tier"),
                    json.dumps(task),
                ),
            )
            conn.commit()
        return jsonify(task), 201

    @app.get("/a2a/tasks")
    def list_a2a_tasks():
        with _connect_db(app.config["DB_PATH"]) as conn:
            rows = conn.execute(
                "SELECT payload_json FROM a2a_tasks ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
        return jsonify({"tasks": [json.loads(r[0]) for r in rows]})

    @app.get("/a2a/tasks/<task_id>")
    def get_a2a_task(task_id: str):
        with _connect_db(app.config["DB_PATH"]) as conn:
            row = conn.execute(
                "SELECT payload_json FROM a2a_tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
        if not row:
            return jsonify({"error": f"Task not found: {task_id}"}), 404
        return jsonify(json.loads(row[0]))

    @app.post("/a2a/tasks/<task_id>/resolve")
    @require_roles("advisor", "compliance", "admin")
    def resolve_task(task_id: str):
        payload: dict[str, Any] = request.get_json(silent=True) or {}
        decision = str(payload.get("decision", "")).strip().lower()
        if decision not in {"approve", "reject"}:
            return jsonify({"error": "decision must be 'approve' or 'reject'."}), 400
        advisor_note = str(payload.get("advisor_note", "")).strip()
        response_override = payload.get("response_override")
        user = get_current_user() or {}

        with _connect_db(app.config["DB_PATH"]) as conn:
            row = conn.execute(
                "SELECT payload_json FROM a2a_tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if not row:
                return jsonify({"error": f"Task not found: {task_id}"}), 404
            task = json.loads(row[0])
            updated = resolve_a2a_task(
                task=task,
                decision=decision,
                reviewer_email=str(user.get("email", "advisor")),
                advisor_note=advisor_note,
                response_override=str(response_override) if response_override is not None else None,
            )
            conn.execute(
                "UPDATE a2a_tasks SET status_state = ?, status_message = ?, payload_json = ? WHERE id = ?",
                (
                    updated["status"]["state"],
                    updated["status"]["message"],
                    json.dumps(updated),
                    task_id,
                ),
            )
            conn.commit()
        return jsonify(updated)

    return app


app = create_app()

if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "false").strip().lower() in {"1", "true", "yes"}
    port = int(os.getenv("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=debug)
