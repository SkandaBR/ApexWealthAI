"""Tests for lightweight .md <-> /wiki portal pages and cross-link rewriting."""

from __future__ import annotations

from pathlib import Path

from app import create_app
from services.wiki_renderer import list_wiki_pages, markdown_to_html


def test_markdown_link_rewriting() -> None:
    md = "See [Vision](./VISION.md) and [RAG](./RAG_PIPELINE.md) for **details**."
    rendered = markdown_to_html(md)
    assert 'href="/wiki/vision"' in rendered
    assert 'href="/wiki/rag-pipeline"' in rendered
    assert "<strong>details</strong>" in rendered


def test_wiki_hub_and_all_child_pages(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "wiki_test.db", mock_mode=True)
    app.config["TESTING"] = True
    client = app.test_client()

    # Investor home page links cleanly to /wiki docs
    home = client.get("/")
    assert home.status_code == 200
    assert b"/wiki" in home.data

    # Advisor workbench includes full wiki nav bar & visual flow strip
    advisor = client.post(
        "/login",
        data={"email": "advisor@apexwealth.demo", "password": "advisor123"},
        follow_redirects=True,
    )
    assert advisor.status_code == 200
    assert b"/wiki/rag-pipeline" in advisor.data
    assert b"GraphRAG" in advisor.data
    assert b"2-Hop" in advisor.data

    # Wiki hub renders all pages
    hub = client.get("/wiki")
    assert hub.status_code == 200
    assert b"System Flow" in hub.data

    api_res = client.get("/api/wiki")
    assert api_res.status_code == 200
    pages = api_res.get_json()["pages"]
    assert len(pages) == len(list_wiki_pages())

    for page in pages:
        res = client.get(f"/wiki/{page['slug']}")
        assert res.status_code == 200, f"Failed for /wiki/{page['slug']}"
        assert page["file"].encode() in res.data
        assert b"<svg" in res.data

    # Unknown slug returns 404
    missing = client.get("/wiki/does-not-exist")
    assert missing.status_code == 404
