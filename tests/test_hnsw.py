"""Tests for hnswlib HNSW vector index and multi-regulator PDF ingestion."""

from __future__ import annotations

from pathlib import Path

from services.hnsw_index import HAS_HNSWLIB, HNSWIndex
from services.pdf_ingest import load_all_regulatory_chunks


def test_hnsw_build_save_load_and_search(tmp_path: Path) -> None:
    assert HAS_HNSWLIB is True
    doc_ids = ["doc-us-regbi", "doc-eu-eba", "doc-hk-sa2"]
    vectors = [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
    ]
    idx = HNSWIndex.build(doc_ids=doc_ids, vectors=vectors)
    idx_file = tmp_path / "hnsw.index"
    meta_file = tmp_path / "hnsw_meta.json"
    idx.save(index_path=idx_file, meta_path=meta_file)

    loaded = HNSWIndex.load(index_path=idx_file, meta_path=meta_file)
    assert loaded is not None
    hits = loaded.search([0.95, 0.05, 0.0, 0.0], top_k=2)
    assert hits[0][0] == "doc-us-regbi"
    assert hits[0][1] > 0.99


def test_multi_regulator_chunks_cover_hk_eu_us() -> None:
    chunks = load_all_regulatory_chunks()
    assert len(chunks) > 50
    jurisdictions = {c.get("jurisdiction") for c in chunks}
    assert {"HK", "EU", "US"}.issubset(jurisdictions)


def test_jurisdiction_filtered_retrieval_and_ragas_golden() -> None:
    from evals.run_evals import evaluate_ragas_golden
    from services.openrouter_client import OpenRouterClient
    from services.rag_retriever import GraphRAGRetriever, detect_jurisdiction

    assert detect_jurisdiction("HKMA SA-2 PDPO rules") == "HK"
    assert detect_jurisdiction("ESMA MiFID II suitability") == "EU"
    assert detect_jurisdiction("SEC Reg BI Care Obligation") == "US"

    retriever = GraphRAGRetriever(client=OpenRouterClient(mock_mode=True))
    eu_res = retriever.retrieve_regulations("ESMA MiFID II sustainability preferences", top_k=3)
    assert eu_res["jurisdiction"] == "EU"
    assert eu_res["chunks"]
    assert all(c["jurisdiction"] == "EU" for c in eu_res["chunks"])

    scores = evaluate_ragas_golden()
    assert scores["question_count"] == 12
    assert scores["context_recall"] >= 0.8
    assert scores["faithfulness"] == 1.0
