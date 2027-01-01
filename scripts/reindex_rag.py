"""Offline Index Mode CLI for ApexWealth AI GraphRAG.

Usage:
  python -m scripts.reindex_rag             # Rebuild PDF chunks, wealth_graph.json & warm embeddings cache
  python -m scripts.reindex_rag --no-embed  # Rebuild graph/chunks only (zero OpenRouter calls)
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from services.graph_kb import DEFAULT_GRAPH_PATH, build_wealth_graph
from services.openrouter_client import OpenRouterClient
from services.pdf_ingest import DEFAULT_CHUNKS_PATH, extract_pdf_chunks
from services.rag_retriever import (
    DEFAULT_EMBED_CACHE_PATH,
    DEFAULT_EMBED_MODEL,
    GraphRAGRetriever,
    _content_hash,
)


def reindex_all(warm_embeddings: bool = True) -> dict[str, Any]:
    """Run full offline RAG indexing and optionally pre-warm hash-keyed embeddings cache."""
    chunks = extract_pdf_chunks(output_path=DEFAULT_CHUNKS_PATH)
    graph = build_wealth_graph(output_path=DEFAULT_GRAPH_PATH)

    cache_hits = 0
    cache_misses = 0
    embedded_now = 0
    client = OpenRouterClient()
    retriever = GraphRAGRetriever(graph_path=DEFAULT_GRAPH_PATH, client=client)

    if warm_embeddings and not client.mock_mode and client.api_key:
        to_embed: list[tuple[str, str, str]] = []
        for _, data in graph.nodes(data=True):
            ntype = data.get("node_type")
            if ntype == "ProductSKU":
                doc_id = str(data.get("doc_id") or data["sku"])
                text = retriever._build_chunk_text(data, [])
            elif ntype == "RegulatoryDoc":
                doc_id = str(data["doc_id"])
                text = f"{data['citation']} {data['title']} — {data['text'][:900]}"
            else:
                continue

            h = _content_hash(text)
            cached = retriever._embed_cache.get(doc_id)
            if (
                isinstance(cached, dict)
                and cached.get("hash") == h
                and cached.get("model") == DEFAULT_EMBED_MODEL
            ):
                cache_hits += 1
            else:
                cache_misses += 1
                to_embed.append((doc_id, h, text))

        if to_embed:
            vectors = client.embed([t[2] for t in to_embed], model=DEFAULT_EMBED_MODEL)
            for (doc_id, h, _), vec in zip(to_embed, vectors):
                retriever._embed_cache[doc_id] = {
                    "hash": h,
                    "model": DEFAULT_EMBED_MODEL,
                    "embedding": vec,
                }
            retriever._save_embed_cache()
            embedded_now = len(to_embed)

    return {
        "regulatory_chunks": len(chunks),
        "graph_nodes": graph.number_of_nodes(),
        "graph_edges": graph.number_of_edges(),
        "graph_path": str(DEFAULT_GRAPH_PATH),
        "embed_cache_path": str(DEFAULT_EMBED_CACHE_PATH),
        "embed_cache_hits": cache_hits,
        "embed_cache_misses": cache_misses,
        "newly_embedded": embedded_now,
        "mode": "live_pre_indexed" if (warm_embeddings and not client.mock_mode and client.api_key) else "offline_graph_only",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild ApexWealth AI GraphRAG indexes.")
    parser.add_argument(
        "--no-embed",
        action="store_true",
        help="Skip OpenRouter embedding cache pre-warming.",
    )
    args = parser.parse_args()
    report = reindex_all(warm_embeddings=not args.no_embed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
