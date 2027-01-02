"""Hybrid GraphRAG retriever (2-hop NetworkX traversal + TF-IDF / OpenRouter embeddings)."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import networkx as nx

from services.graph_kb import TRANSFER_CHANNELS, load_wealth_graph
from services.mkt_bskt_anlys_engine import is_tier_eligible
from services.openrouter_client import OpenRouterClient

TOKEN_RE = re.compile(r"[a-z0-9]+")
DEFAULT_EMBED_MODEL = "openai/text-embedding-3-small"
DEFAULT_EMBED_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "runtime" / "embeddings_cache.json"
logger = logging.getLogger(__name__)


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

# Keywords indicating a query likely falls outside the wealth management shelf
DOMAIN_ANCHOR_TOKENS = {
    "rsu", "iso", "ipo", "lockup", "equity", "equities", "stock", "stocks",
    "etf", "etfs", "mutual", "fund", "funds", "bond", "bonds", "corporate", "corporates",
    "treasury", "treasuries", "yield", "fixed", "income", "cash", "idle", "tax",
    "taxes", "amt", "harvest", "option", "options", "collar", "otc", "swap",
    "derivative", "derivatives", "structured", "note", "notes", "hedge", "hedging",
    "private", "pe", "hf", "lp", "transfer", "acats", "syndicate", "ioi",
    "allocation", "forex", "fx", "currency", "eur", "gbp", "portfolio", "invest",
    "investment", "wealth", "diversify", "diversification", "liquidation",
    "10b5", "accredited", "qualified", "purchaser", "qp", "fee", "fees", "bps",
    "margin", "volatility", "downside", "concentrated", "vesting", "vest",
    "hkma", "sa", "outsourcing", "outsourced", "pdpo", "confidential", "confidentiality",
    "privacy", "overseas", "contingency", "audit", "auditor", "auditors",
    "accountability", "seventh", "schedule", "supervisory", "regulator", "regulatory",
    "service", "provider", "agreement", "records", "hong", "kong", "data",
    "esma", "mifid", "eba", "sec", "finra", "reg", "bi", "2111", "2210",
    "suitability", "sustainability", "esg", "interest", "communications",
    "eu", "europe", "european",
    "credit", "venture", "vc", "reit", "reits", "real", "estate", "commodity",
    "commodities", "gold", "metals", "crypto", "bitcoin", "btc", "ethereum", "eth",
    "digital", "money", "market", "mmf", "cd", "cds", "sweep", "daf", "donor",
    "roth", "backdoor", "529", "insurance", "annuity", "estate", "inflation",
}

HKMA_ANCHOR_TOKENS = {
    "hkma", "outsourcing", "outsourced", "pdpo", "confidential", "confidentiality",
    "privacy", "overseas", "contingency", "audit", "auditor", "auditors",
    "accountability", "seventh", "schedule", "supervisory", "regulator", "regulatory",
    "provider", "agreement", "hong", "kong",
}

PROACTIVE_PROMPTS: dict[str, str] = {
    "rsu_liquidity": (
        "Would you like to walk through how an OTC zero-cost collar or listed options "
        "overlay compares against a 10b5-1 diversification schedule in our product desk notes?"
    ),
    "off_platform_alts": (
        "We support in-kind Hedge Fund transfers and secondary/custodial Private Equity "
        "LP transfers—want to check eligibility and transfer timelines for your existing funds?"
    ),
    "primary_syndicate": (
        "There is an active Fixed Income / Equity Syndicate window open for eligible "
        "investors—would you like me to pull the indicative terms and minimum allocation rules from our syndicate desk?"
    ),
    "cross_asset_hedging": (
        "If you hold international equity or multi-currency exposure, I can pull our "
        "Forex forward hedging and Structured Note downside-protection specs to compare."
    ),
}

FALLBACK_MESSAGE = (
    "Desk terms for this specific topic are currently unavailable in our verified "
    "knowledge base. I can connect you with a licensed advisor to review your request."
)


def detect_jurisdiction(query: str) -> str | None:
    """Detect target regulatory jurisdiction (HK, EU, US) from query keywords."""
    lower = (query or "").lower()
    if any(k in lower for k in ("hkma", "sa-2", "pdpo", "hong kong", "seventh schedule")):
        return "HK"
    if any(k in lower for k in ("esma", "mifid", "eba", "european", " eu ")):
        return "EU"
    if any(k in lower for k in ("sec ", "reg bi", "regulation best interest", "finra", "2111", "2210", "us ", "u.s.")):
        return "US"
    return None


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if len(t) > 1]


def _tfidf_similarity(query: str, documents: list[str]) -> list[float]:
    """Lightweight pure-Python TF-IDF cosine similarity (zero heavy ML deps)."""
    if not documents:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return [0.0] * len(documents)

    doc_tokens_list = [_tokenize(doc) for doc in documents]
    n_docs = len(documents) + 1
    df: Counter[str] = Counter()
    for toks in doc_tokens_list:
        for tok in set(toks):
            df[tok] += 1
    for tok in set(q_tokens):
        df[tok] += 1

    idf = {tok: math.log((n_docs + 1) / (freq + 1)) + 1.0 for tok, freq in df.items()}

    def _vec(tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        total = max(len(tokens), 1)
        return {tok: (cnt / total) * idf[tok] for tok, cnt in tf.items()}

    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        dot = sum(val * b.get(k, 0.0) for k, val in a.items())
        norm_a = math.sqrt(sum(v * v for v in a.values()))
        norm_b = math.sqrt(sum(v * v for v in b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    q_vec = _vec(q_tokens)
    return [_cosine(q_vec, _vec(doc_toks)) for doc_toks in doc_tokens_list]


def _bm25_scores(query: str, documents: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Lightweight pure-Python BM25 lexical ranking."""
    if not documents:
        return []
    q_tokens = _tokenize(query)
    if not q_tokens:
        return [0.0] * len(documents)

    doc_tokens_list = [_tokenize(d) for d in documents]
    n_docs = len(documents)
    avgdl = sum(len(t) for t in doc_tokens_list) / max(n_docs, 1)

    df: Counter[str] = Counter()
    for toks in doc_tokens_list:
        for tok in set(toks):
            df[tok] += 1

    scores: list[float] = []
    for toks in doc_tokens_list:
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for tok in q_tokens:
            freq = tf.get(tok, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
            denom = freq + k1 * (1.0 - b + b * (dl / max(avgdl, 1.0)))
            score += idf * (freq * (k1 + 1.0)) / max(denom, 1e-9)
        scores.append(score)
    return scores


def _rrf_fuse(rankings: list[list[int]], k: int = 60) -> dict[int, float]:
    """Reciprocal Rank Fusion over multiple ranked document index lists."""
    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            fused[idx] = fused.get(idx, 0.0) + (1.0 / (k + rank))
    return fused


def _cosine_dense(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _anchor_triggers(query: str, triggers_and_holdings: dict[str, Any]) -> list[str]:
    lower = query.lower()
    matched: list[str] = []

    if triggers_and_holdings.get("concentrated_equity") or any(k in lower for k in ["rsu", "iso", "vest"]):
        matched.append("RSU_Vest")
        matched.append("Concentrated_Stock")
    elif any(k in lower for k in ["concentrat", "single stock", "single-stock"]):
        matched.append("Concentrated_Stock")

    if any(k in lower for k in ["ipo", "lockup", "lock-up"]):
        matched.append("IPO_Lockup_Expiry")

    if triggers_and_holdings.get("idle_cash") or any(k in lower for k in ["cash", "t-bill", "treasury", "liquidity"]):
        matched.append("Idle_Cash")

    if (
        triggers_and_holdings.get("external_pe_holding")
        or triggers_and_holdings.get("external_hf_holding")
        or any(k in lower for k in ["private equity", "hedge fund", "lp transfer", "alt-transfer"])
    ):
        matched.append("External_PE_HF_Holdings")

    # Deduplicate preserving order
    return list(dict.fromkeys(matched))


class GraphRAGRetriever:
    """2-hop NetworkX graph traversal + TF-IDF / OpenRouter embedding grounding."""

    def __init__(
        self,
        graph_path: Path | None = None,
        client: OpenRouterClient | None = None,
        embed_cache_path: Path | None = None,
    ) -> None:
        self.graph: nx.DiGraph = load_wealth_graph(graph_path)
        self.client = client or OpenRouterClient()
        self.embed_cache_path: Path = embed_cache_path or DEFAULT_EMBED_CACHE_PATH
        self._embed_cache: dict[str, dict[str, Any]] = self._load_embed_cache()

    def _load_embed_cache(self) -> dict[str, dict[str, Any]]:
        if not self.embed_cache_path.exists():
            return {}
        try:
            data = json.loads(self.embed_cache_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Failed to load embeddings cache (%s); starting fresh.", exc)
            return {}

    def _save_embed_cache(self) -> None:
        try:
            self.embed_cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.embed_cache_path.write_text(
                json.dumps(self._embed_cache),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning("Failed to persist embeddings cache: %s", exc)

    def _build_chunk_text(self, node_data: dict[str, Any], paths: list[str]) -> str:
        sku = node_data["sku"]
        doc_id = node_data.get("doc_id", f"DESK-{sku}")
        parts = [
            f"[Source: {sku}/{doc_id}] {node_data['name']} ({node_data['asset_class']})",
            f"Tier: {node_data['min_investor_tier']} | Min Investment: ${node_data['min_investment_usd']:,} | Fee: ~{node_data['typical_fee_bps']} bps",
            f"Liquidity/Lockup: {node_data['lockup']}",
            f"Desk Note: {node_data['desk_note']}",
            f"Risk Disclosure: {node_data['risk_disclosure']}",
        ]
        if node_data.get("is_transfer_eligible"):
            ch = node_data.get("transfer_channel")
            ch_info = TRANSFER_CHANNELS.get(ch, {})
            if ch_info:
                parts.append(f"Transfer ({ch}): {ch_info['timeline']}. {ch_info['workflow']}")
        window = node_data.get("active_syndicate_window")
        if isinstance(window, dict) and window.get("status") == "open":
            parts.append(
                f"Active Syndicate Deal {window['deal_code']}: min IOI ${window['min_ioi_usd']:,}, "
                f"closes {window['closes_at']}."
            )
        if paths:
            parts.append("Graph Relations: " + "; ".join(paths[:3]))
        return " | ".join(parts)

    def _rank_chunks(
        self,
        query: str,
        chunks: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if not chunks:
            return [], {
                "embedding_cache_hits": 0,
                "embedding_cache_misses": 0,
                "index_mode": "empty",
            }
        texts = [c["text"] for c in chunks]
        bm25 = _bm25_scores(query, texts)
        bm25_order = sorted(range(len(chunks)), key=lambda i: bm25[i], reverse=True)

        # Live hybrid RRF: BM25 + cached OpenRouter embeddings when MOCK_MODE=false and API key is set
        method = "bm25_tfidf_rrf"
        index_mode = "mock_tfidf"
        cache_hits = 0
        cache_misses = 0
        semantic_scores: list[float] | None = None

        if not self.client.mock_mode and self.client.api_key:
            try:
                doc_vectors: list[list[float] | None] = [None] * len(chunks)
                miss_indices: list[int] = []
                miss_texts: list[str] = []
                miss_keys: list[tuple[str, str]] = []

                for i, c in enumerate(chunks):
                    doc_id = str(c.get("doc_id") or c.get("sku") or f"chunk-{i}")
                    h = _content_hash(c["text"])
                    cached = self._embed_cache.get(doc_id)
                    if (
                        isinstance(cached, dict)
                        and cached.get("hash") == h
                        and cached.get("model") == DEFAULT_EMBED_MODEL
                        and isinstance(cached.get("embedding"), list)
                    ):
                        doc_vectors[i] = cached["embedding"]
                        cache_hits += 1
                    else:
                        miss_indices.append(i)
                        miss_texts.append(c["text"])
                        miss_keys.append((doc_id, h))
                        cache_misses += 1

                # Always embed the 1 live query + only uncached/changed chunks
                vectors = self.client.embed([query] + miss_texts, model=DEFAULT_EMBED_MODEL)
                q_vec = vectors[0]
                if miss_indices:
                    for idx, (doc_id, h), vec in zip(miss_indices, miss_keys, vectors[1:]):
                        doc_vectors[idx] = vec
                        self._embed_cache[doc_id] = {
                            "hash": h,
                            "model": DEFAULT_EMBED_MODEL,
                            "embedding": vec,
                        }
                    self._save_embed_cache()

                # Prefer hnswlib ANN search over exact cosine loop when available
                used_hnsw = False
                try:
                    from services.hnsw_index import HAS_HNSWLIB, HNSWIndex

                    if HAS_HNSWLIB and doc_vectors and all(v for v in doc_vectors):
                        doc_ids = [c.get("doc_id") or str(i) for i, c in enumerate(chunks)]
                        hnsw = HNSWIndex.build(doc_ids=doc_ids, vectors=doc_vectors)
                        hits = dict(hnsw.search(q_vec, top_k=len(chunks)))
                        semantic_scores = [hits.get(doc_ids[i], 0.0) for i in range(len(chunks))]
                        used_hnsw = True
                except Exception as hnsw_exc:
                    logger.debug("HNSW search skipped; falling back to exact cosine: %s", hnsw_exc)

                if not used_hnsw:
                    semantic_scores = [_cosine_dense(q_vec, v or []) for v in doc_vectors]

                method = f"bm25_{DEFAULT_EMBED_MODEL}_{'hnsw_' if used_hnsw else ''}rrf"
                index_mode = "pre_indexed_cache" if cache_misses == 0 else "incremental_cache_update"
            except Exception as exc:
                logger.warning("OpenRouter embedding failed; falling back to BM25+TF-IDF RRF: %s", exc)
                index_mode = "tfidf_fallback"

        if semantic_scores is None:
            semantic_scores = _tfidf_similarity(query, texts)

        sem_order = sorted(range(len(chunks)), key=lambda i: semantic_scores[i], reverse=True)
        fused = _rrf_fuse([bm25_order, sem_order])

        for i, chunk in enumerate(chunks):
            chunk["bm25_score"] = round(bm25[i], 4)
            chunk["retrieval_score"] = round(fused.get(i, 0.0) if (bm25[i] > 0 or semantic_scores[i] > 0) else 0.0, 4)
            chunk["retrieval_method"] = method
        ranked = sorted(chunks, key=lambda c: c["retrieval_score"], reverse=True)
        return ranked, {
            "embedding_cache_hits": cache_hits,
            "embedding_cache_misses": cache_misses,
            "index_mode": index_mode,
        }

    def retrieve_regulations(
        self,
        query: str,
        jurisdiction: str | None = None,
        top_k: int = 4,
    ) -> dict[str, Any]:
        """Search multi-regulator corpus (data/multi_regulatory_chunks.json) with jurisdiction filter."""
        from services.pdf_ingest import load_all_regulatory_chunks

        t0 = time.perf_counter()
        target_jurisdiction = (jurisdiction or detect_jurisdiction(query) or "").upper() or None
        all_chunks = load_all_regulatory_chunks()
        if target_jurisdiction:
            pool = [c for c in all_chunks if c.get("jurisdiction") == target_jurisdiction]
        else:
            pool = list(all_chunks)

        if not pool:
            return {
                "query": query,
                "jurisdiction": target_jurisdiction,
                "chunks": [],
                "citations": [],
                "retrieval_latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            }

        texts = [c.get("text", "") for c in pool]
        bm25 = _bm25_scores(query, texts)
        tfidf = _tfidf_similarity(query, texts)
        bm25_order = sorted(range(len(pool)), key=lambda i: bm25[i], reverse=True)
        sem_order = sorted(range(len(pool)), key=lambda i: tfidf[i], reverse=True)
        fused = _rrf_fuse([bm25_order, sem_order])

        scored: list[dict[str, Any]] = []
        for i, chunk in enumerate(pool):
            item = dict(chunk)
            item["bm25_score"] = round(bm25[i], 4)
            item["retrieval_score"] = round(fused.get(i, 0.0) if (bm25[i] > 0 or tfidf[i] > 0) else 0.0, 4)
            scored.append(item)
        ranked = sorted(scored, key=lambda c: c["retrieval_score"], reverse=True)
        top = ranked[:top_k]
        return {
            "query": query,
            "jurisdiction": target_jurisdiction,
            "pool_size": len(pool),
            "chunks": top,
            "citations": [c["citation"] for c in top],
            "retrieval_latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    def _select_proactive_prompts(
        self,
        investor_tier: str,
        triggers_and_holdings: dict[str, Any],
        matched_triggers: list[str],
    ) -> list[str]:
        prompts: list[str] = []
        if "RSU_Vest" in matched_triggers or "Concentrated_Stock" in matched_triggers or "IPO_Lockup_Expiry" in matched_triggers:
            prompts.append(PROACTIVE_PROMPTS["rsu_liquidity"])
        if "External_PE_HF_Holdings" in matched_triggers or triggers_and_holdings.get("external_transfer_intent"):
            prompts.append(PROACTIVE_PROMPTS["off_platform_alts"])
        if is_tier_eligible(investor_tier, "Accredited") and (
            triggers_and_holdings.get("interested_in_syndicate") or "Idle_Cash" in matched_triggers
        ):
            prompts.append(PROACTIVE_PROMPTS["primary_syndicate"])
        if triggers_and_holdings.get("fx_exposure"):
            prompts.append(PROACTIVE_PROMPTS["cross_asset_hedging"])
        return prompts[:2]

    def retrieve(
        self,
        query: str,
        investor_tier: str = "Retail",
        triggers_and_holdings: dict[str, Any] | None = None,
        top_k: int = 4,
        chat_history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Execute 2-hop GraphDB traversal + BM25/RRF hybrid ranking with multi-turn memory."""
        t0 = time.perf_counter()
        flags = triggers_and_holdings or {}

        # Multi-turn memory: augment short follow-up queries with prior user turn context
        effective_query = query
        if chat_history:
            prior_user = [
                str(m.get("content", "")).strip()
                for m in chat_history[-3:]
                if m.get("role") == "user" and m.get("content")
            ]
            if prior_user:
                effective_query = f"{' '.join(prior_user)} {query}"

        matched_triggers = _anchor_triggers(effective_query, flags)

        # Check if query has domain or HKMA regulatory overlap
        q_tokens = set(_tokenize(effective_query))
        domain_overlap = bool(q_tokens.intersection(DOMAIN_ANCHOR_TOKENS))
        hkma_query = bool(q_tokens.intersection(HKMA_ANCHOR_TOKENS))

        if not matched_triggers and not domain_overlap:
            return {
                "matched_triggers": [],
                "retrieved_chunks": [],
                "citations": [],
                "graph_paths": [],
                "proactive_prompts": [],
                "fallback_used": True,
                "fallback_message": FALLBACK_MESSAGE,
                "retrieval_method": "out_of_kb_fallback",
            }

        # Step 2: 2-hop traversal from matched LifeTrigger nodes (or all eligible SKUs if general query)
        candidate_sku_nodes: set[str] = set()
        graph_paths: list[str] = []
        paths_by_sku: dict[str, list[str]] = {}

        if matched_triggers:
            for trig in matched_triggers:
                trig_node = f"trigger:{trig}"
                if not self.graph.has_node(trig_node):
                    continue
                # Hop 1: LifeTrigger -> ProductSKU
                for hop1 in self.graph.successors(trig_node):
                    if self.graph.nodes[hop1].get("node_type") != "ProductSKU":
                        continue
                    data1 = self.graph.nodes[hop1]
                    if not is_tier_eligible(investor_tier, data1["min_investor_tier"]):
                        continue
                    candidate_sku_nodes.add(hop1)
                    path1 = f"{trig} -> {data1['sku']}"
                    graph_paths.append(path1)
                    paths_by_sku.setdefault(data1["sku"], []).append(path1)

                    # Hop 2: ProductSKU -> HEDGES_AGAINST / COMMONLY_BUNDLED_WITH / TRANSFERABLE_VIA / OPEN_SYNDICATE_WINDOW
                    for hop2 in self.graph.successors(hop1):
                        edge_type = self.graph.edges[hop1, hop2].get("edge_type")
                        if edge_type in {"HEDGES_AGAINST", "COMMONLY_BUNDLED_WITH"}:
                            data2 = self.graph.nodes[hop2]
                            if is_tier_eligible(investor_tier, data2["min_investor_tier"]):
                                candidate_sku_nodes.add(hop2)
                                rel = f"{data1['sku']} -[{edge_type}]-> {data2['sku']}"
                                graph_paths.append(rel)
                                paths_by_sku.setdefault(data2["sku"], []).append(rel)
                        elif edge_type in {"TRANSFERABLE_VIA", "OPEN_SYNDICATE_WINDOW"}:
                            label = hop2.split(":", 1)[-1]
                            rel = f"{data1['sku']} -[{edge_type}]-> {label}"
                            graph_paths.append(rel)
                            paths_by_sku.setdefault(data1["sku"], []).append(rel)
        elif not hkma_query:
            for node, data in self.graph.nodes(data=True):
                if data.get("node_type") == "ProductSKU" and is_tier_eligible(
                    investor_tier, data["min_investor_tier"]
                ):
                    candidate_sku_nodes.add(node)

        # Build chunks from eligible traversed ProductSKU nodes
        raw_chunks: list[dict[str, Any]] = []
        for sku_node in sorted(candidate_sku_nodes):
            data = self.graph.nodes[sku_node]
            sku = data["sku"]
            sku_paths = paths_by_sku.get(sku, [])
            doc_id = data.get("doc_id", f"DESK-{sku}")
            raw_chunks.append(
                {
                    "node_type": "ProductSKU",
                    "sku": sku,
                    "doc_id": doc_id,
                    "citation": f"[Source: {sku}/{doc_id}]",
                    "asset_class": data["asset_class"],
                    "min_investor_tier": data["min_investor_tier"],
                    "min_investment_usd": data["min_investment_usd"],
                    "is_transfer_eligible": data["is_transfer_eligible"],
                    "transfer_channel": data.get("transfer_channel"),
                    "lockup": data["lockup"],
                    "desk_note": data["desk_note"],
                    "risk_disclosure": data["risk_disclosure"],
                    "text": self._build_chunk_text(data, sku_paths),
                }
            )

        # Include HKMA SA-2 RegulatoryDoc nodes when query touches regulation/outsourcing/data/transfers
        if hkma_query or flags.get("external_transfer_intent"):
            for node, data in self.graph.nodes(data=True):
                if data.get("node_type") != "RegulatoryDoc":
                    continue
                doc_id = data["doc_id"]
                cite = data["citation"]
                snippet = data["text"][:900]
                rel = f"tier:{investor_tier} -[GOVERNED_BY]-> {doc_id}"
                graph_paths.append(rel)
                raw_chunks.append(
                    {
                        "node_type": "RegulatoryDoc",
                        "sku": doc_id,
                        "doc_id": doc_id,
                        "section_id": data["section_id"],
                        "title": data["title"],
                        "page": data["page"],
                        "source_file": data["source_file"],
                        "citation": cite,
                        "min_investor_tier": "Retail",
                        "text": f"{cite} {data['title']} — {snippet}",
                    }
                )

        ranked, cache_meta = self._rank_chunks(effective_query, raw_chunks)
        top_chunks = ranked[:top_k]
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        # If lexical score is 0 across all chunks and no trigger matched, treat as out-of-KB
        if not matched_triggers and not hkma_query and top_chunks and top_chunks[0]["retrieval_score"] <= 0.0:
            return {
                "matched_triggers": [],
                "retrieved_chunks": [],
                "citations": [],
                "graph_paths": [],
                "proactive_prompts": [],
                "fallback_used": True,
                "fallback_message": FALLBACK_MESSAGE,
                "retrieval_method": "out_of_kb_fallback",
                "retrieval_latency_ms": elapsed_ms,
                **cache_meta,
            }

        citations = [c["citation"] for c in top_chunks]
        proactive_prompts = self._select_proactive_prompts(
            investor_tier=investor_tier,
            triggers_and_holdings=flags,
            matched_triggers=matched_triggers,
        )

        return {
            "matched_triggers": matched_triggers,
            "retrieved_chunks": top_chunks,
            "citations": citations,
            "graph_paths": list(dict.fromkeys(graph_paths))[:12],
            "proactive_prompts": proactive_prompts,
            "fallback_used": False,
            "fallback_message": None,
            "retrieval_method": top_chunks[0]["retrieval_method"] if top_chunks else "graph_only",
            "retrieval_latency_ms": elapsed_ms,
            **cache_meta,
        }
