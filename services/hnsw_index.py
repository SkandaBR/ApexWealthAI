"""Lightweight in-process HNSW vector index (hnswlib) for Render 512 MB deployments.

Persists index binary + doc_id mapping under data/runtime/ so dense retrieval
runs sub-millisecond ANN search without running an external vector database.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

try:
    import hnswlib

    HAS_HNSWLIB = True
except ImportError:  # pragma: no cover
    hnswlib = None  # type: ignore[assignment]
    HAS_HNSWLIB = False

DEFAULT_RUNTIME_DIR = Path(__file__).resolve().parent.parent / "data" / "runtime"
DEFAULT_HNSW_INDEX_PATH = DEFAULT_RUNTIME_DIR / "hnsw.index"
DEFAULT_HNSW_META_PATH = DEFAULT_RUNTIME_DIR / "hnsw_meta.json"


class HNSWIndex:
    """Thin cosine-space HNSW wrapper mapping integer labels to string doc IDs."""

    def __init__(
        self,
        index: Any,
        doc_ids: list[str],
        dim: int,
        space: str = "cosine",
    ) -> None:
        self._index = index
        self.doc_ids = list(doc_ids)
        self.dim = int(dim)
        self.space = space

    @classmethod
    def build(
        cls,
        doc_ids: list[str],
        vectors: list[list[float]],
        ef_construction: int = 100,
        m_param: int = 16,
        ef_search: int = 50,
    ) -> HNSWIndex:
        """Build an in-memory cosine HNSW index from aligned doc_ids and dense vectors."""
        if not HAS_HNSWLIB:
            raise RuntimeError("hnswlib is not installed.")
        if not doc_ids or len(doc_ids) != len(vectors):
            raise ValueError("doc_ids and vectors must be non-empty and equal length.")

        mat = np.asarray(vectors, dtype=np.float32)
        if mat.ndim != 2:
            raise ValueError("vectors must be a 2D matrix.")
        dim = int(mat.shape[1])
        count = int(mat.shape[0])

        index = hnswlib.Index(space="cosine", dim=dim)
        index.init_index(max_elements=count, ef_construction=ef_construction, M=m_param)
        labels = np.arange(count, dtype=np.int64)
        index.add_items(mat, labels)
        index.set_ef(max(ef_search, min(count, 64)))
        return cls(index=index, doc_ids=doc_ids, dim=dim, space="cosine")

    def save(
        self,
        index_path: Path | None = None,
        meta_path: Path | None = None,
    ) -> tuple[Path, Path]:
        """Persist HNSW binary index and doc_id metadata."""
        idx_file = index_path or DEFAULT_HNSW_INDEX_PATH
        m_file = meta_path or DEFAULT_HNSW_META_PATH
        idx_file.parent.mkdir(parents=True, exist_ok=True)
        self._index.save_index(str(idx_file))
        m_file.write_text(
            json.dumps({"dim": self.dim, "space": self.space, "doc_ids": self.doc_ids}, indent=2),
            encoding="utf-8",
        )
        return idx_file, m_file

    @classmethod
    def load(
        cls,
        index_path: Path | None = None,
        meta_path: Path | None = None,
        ef_search: int = 50,
    ) -> HNSWIndex | None:
        """Load a persisted HNSW index if both files exist."""
        if not HAS_HNSWLIB:
            return None
        idx_file = index_path or DEFAULT_HNSW_INDEX_PATH
        m_file = meta_path or DEFAULT_HNSW_META_PATH
        if not idx_file.exists() or not m_file.exists():
            return None
        meta = json.loads(m_file.read_text(encoding="utf-8"))
        doc_ids = list(meta["doc_ids"])
        dim = int(meta["dim"])
        space = str(meta.get("space", "cosine"))
        index = hnswlib.Index(space=space, dim=dim)
        index.load_index(str(idx_file), max_elements=len(doc_ids))
        index.set_ef(max(ef_search, min(len(doc_ids), 64)))
        return cls(index=index, doc_ids=doc_ids, dim=dim, space=space)

    def search(self, query_vector: list[float], top_k: int = 10) -> list[tuple[str, float]]:
        """Return up to top_k (doc_id, cosine_similarity) pairs sorted highest first."""
        if not self.doc_ids:
            return []
        k = max(1, min(int(top_k), len(self.doc_ids)))
        q = np.asarray([query_vector], dtype=np.float32)
        labels, distances = self._index.knn_query(q, k=k)
        results: list[tuple[str, float]] = []
        for lbl, dist in zip(labels[0], distances[0]):
            sim = max(0.0, min(1.0, 1.0 - float(dist)))
            results.append((self.doc_ids[int(lbl)], round(sim, 6)))
        return results
