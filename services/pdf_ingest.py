"""Lightweight PDF regulatory ingestion for HKMA SA-2 Outsourcing into GraphRAG."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_PDF_PATH = DEFAULT_DATA_DIR / "regulations" / "HKMA regulation.pdf"
DEFAULT_CHUNKS_PATH = DEFAULT_DATA_DIR / "regulatory_chunks.json"

SECTION_HEADING_RE = re.compile(r"^(\d+\.\d+)\s+([A-Z][^\n]{2,80})$")


def _clean_text(text: str) -> str:
    text = text.replace("\ufffd", " ").replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_chunks(
    pdf_path: Path | None = None,
    doc_prefix: str = "HKMA-SA-2",
    output_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Extract section-aware regulatory chunks with page citations from a PDF."""
    source = pdf_path or DEFAULT_PDF_PATH
    if not source.exists():
        raise FileNotFoundError(f"Regulatory PDF not found: {source}")

    from pypdf import PdfReader

    reader = PdfReader(str(source))
    chunks: list[dict[str, Any]] = []
    current_section = "overview"
    current_title = "HKMA SA-2 Outsourcing Overview"
    current_page = 1
    buffer: list[str] = []

    def _flush() -> None:
        raw = _clean_text("\n".join(buffer))
        if not raw or len(raw) < 40:
            return
        doc_id = f"{doc_prefix}/{current_section}"
        chunks.append(
            {
                "doc_id": doc_id,
                "section_id": current_section,
                "title": current_title,
                "page": current_page,
                "source_file": source.name,
                "citation": f"[Source: {doc_id} (p.{current_page})]",
                "text": raw,
            }
        )

    for page_idx, page in enumerate(reader.pages, start=1):
        extracted = _clean_text(page.extract_text() or "")
        for line in extracted.splitlines():
            s = line.strip()
            # Skip repetitive manual running headers/footers
            if s.startswith("Supervisory Policy Manual") or s.startswith("SA-2 Outsourcing V.1"):
                continue
            if re.fullmatch(r"\d{1,3}", s):
                continue

            match = SECTION_HEADING_RE.match(s)
            if match:
                sec_id, title = match.group(1), match.group(2).strip()
                # Ignore table-of-contents lines before section body starts on page 2
                if page_idx == 1 and sec_id in {"1.1", "1.2", "1.3", "2.1", "2.2", "2.3"}:
                    buffer.append(s)
                    continue
                if page_idx == 2 and sec_id in {"2.4", "2.5", "2.6", "2.7", "2.8", "2.9"}:
                    buffer.append(s)
                    continue
                _flush()
                buffer = []
                current_section = sec_id
                current_title = title
                current_page = page_idx
                continue

            buffer.append(s)

    _flush()

    out_file = output_path or DEFAULT_CHUNKS_PATH
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(chunks, indent=2), encoding="utf-8")
    return chunks


def load_regulatory_chunks(
    chunks_path: Path | None = None,
    pdf_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Load regulatory chunks from JSON, auto-ingesting the PDF if missing."""
    path = chunks_path or DEFAULT_CHUNKS_PATH
    if not path.exists():
        source = pdf_path or DEFAULT_PDF_PATH
        if source.exists():
            return extract_pdf_chunks(pdf_path=source, output_path=path)
        return []
    return json.loads(path.read_text(encoding="utf-8"))


DEFAULT_REGULATIONS_DIR = DEFAULT_DATA_DIR / "regulations"
DEFAULT_MULTI_CHUNKS_PATH = DEFAULT_DATA_DIR / "multi_regulatory_chunks.json"

# Canonical PDF filename patterns -> (doc_prefix, jurisdiction)
REGULATOR_CATALOG: list[tuple[str, str, str]] = [
    ("HKMA regulation.pdf", "HKMA-SA-2", "HK"),
    ("EBA revised Guidelines on outsourcing arrangements.pdf", "EBA-OUTSOURCE", "EU"),
    ("ESMA35-43-3172_Guidelines_on_certain_aspects_of_the_MiFID_II_suitability_requirements.pdf", "ESMA-MIFID-II", "EU"),
    ("US — SEC Regulation Best Interest.pdf", "SEC-REG-BI", "US"),
    ("2111. Suitability _ FINRA.org.pdf", "FINRA-2111", "US"),
    ("2210. Communications with the Public _ FINRA.org.pdf", "FINRA-2210", "US"),
]


def _is_boilerplate_or_toc(text: str) -> bool:
    """Detect noisy TOC pages, footnote-only stubs, and repetitive release headers."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return True
    # High density of dot leaders (e.g., "Section 2.1 ....... 14") indicates TOC
    toc_lines = sum(1 for ln in lines if re.search(r"\.{4,}\s*\d{1,4}$", ln))
    if toc_lines >= 3 or (len(lines) > 0 and toc_lines / len(lines) > 0.25):
        return True
    # Mostly numeric / short citation fragments (footnotes)
    alpha_chars = sum(1 for ch in text if ch.isalpha())
    if len(text) > 0 and alpha_chars / len(text) < 0.55:
        return True
    # Strip boilerplate SEC Federal Register running-header stubs
    lower = text.lower()
    if len(text) < 120 and any(
        tok in lower for tok in ("table of contents", "page left blank", "see supra note", "ibid.")
    ):
        return True
    return False


def _chunk_text_window(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    """Split regulatory text along paragraph/sentence boundaries (boilerplate-filtered)."""
    cleaned = _clean_text(text)
    if not cleaned or len(cleaned) < 80 or _is_boilerplate_or_toc(cleaned):
        return []
    # Drop individual noisy TOC lines inside mixed pages
    kept_lines = [
        ln for ln in cleaned.splitlines()
        if not re.search(r"\.{4,}\s*\d{1,4}$", ln.strip())
    ]
    cleaned = _clean_text("\n".join(kept_lines))
    if not cleaned or len(cleaned) < 80:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    # Prefer paragraph/sentence boundaries before falling back to character split
    paragraphs = [p.strip() for p in re.split(r"\n{2,}|(?<=[.!?])\s+(?=[A-Z0-9])", cleaned) if p.strip()]
    pieces: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 1 <= max_chars:
            current = f"{current} {para}".strip() if current else para
        else:
            if len(current) >= 80 and not _is_boilerplate_or_toc(current):
                pieces.append(current)
            tail = current[-overlap:].strip() if overlap > 0 and current else ""
            if len(para) > max_chars:
                start = 0
                while start < len(para):
                    end = min(len(para), start + max_chars)
                    seg = para[start:end].strip()
                    if len(seg) >= 80 and not _is_boilerplate_or_toc(seg):
                        pieces.append(seg)
                    if end >= len(para):
                        break
                    start = max(start + 1, end - overlap)
                current = ""
            else:
                current = f"{tail} {para}".strip() if tail and len(tail) + len(para) + 1 <= max_chars else para
    if len(current) >= 80 and not _is_boilerplate_or_toc(current):
        pieces.append(current)
    return pieces


def ingest_all_regulations(
    reg_dir: Path | None = None,
    output_path: Path | None = None,
    max_chars: int = 1200,
) -> list[dict[str, Any]]:
    """Ingest, clean, and deduplicate all canonical regulatory PDFs with jurisdiction tags."""
    import hashlib

    folder = reg_dir or DEFAULT_REGULATIONS_DIR
    all_chunks: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    if not folder.exists():
        return all_chunks

    from pypdf import PdfReader

    for filename, doc_prefix, jurisdiction in REGULATOR_CATALOG:
        pdf_file = folder / filename
        if not pdf_file.exists():
            continue
        if doc_prefix == "HKMA-SA-2":
            hkma_chunks = extract_pdf_chunks(
                pdf_path=pdf_file,
                doc_prefix=doc_prefix,
                output_path=DEFAULT_CHUNKS_PATH,
            )
            for c in hkma_chunks:
                norm_hash = hashlib.sha256(re.sub(r"\s+", " ", c["text"].lower()).encode("utf-8")).hexdigest()[:16]
                if norm_hash in seen_hashes:
                    continue
                seen_hashes.add(norm_hash)
                all_chunks.append({**c, "jurisdiction": jurisdiction})
            continue

        reader = PdfReader(str(pdf_file))
        seq = 1
        for page_idx, page in enumerate(reader.pages, start=1):
            raw = _clean_text(page.extract_text() or "")
            if not raw or len(raw) < 80 or _is_boilerplate_or_toc(raw):
                continue
            for window in _chunk_text_window(raw, max_chars=max_chars):
                norm_hash = hashlib.sha256(re.sub(r"\s+", " ", window.lower()).encode("utf-8")).hexdigest()[:16]
                if norm_hash in seen_hashes:
                    continue
                seen_hashes.add(norm_hash)
                doc_id = f"{doc_prefix}/p{page_idx}-{seq}"
                all_chunks.append(
                    {
                        "doc_id": doc_id,
                        "section_id": f"p{page_idx}-{seq}",
                        "title": f"{doc_prefix} (p.{page_idx})",
                        "page": page_idx,
                        "jurisdiction": jurisdiction,
                        "source_file": filename,
                        "citation": f"[Source: {doc_id} ({jurisdiction})]",
                        "text": window,
                    }
                )
                seq += 1

    out_file = output_path or DEFAULT_MULTI_CHUNKS_PATH
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(all_chunks, indent=2), encoding="utf-8")
    return all_chunks


def load_all_regulatory_chunks(
    output_path: Path | None = None,
    reg_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Load multi-regulator chunks from JSON, ingesting PDFs if missing."""
    path = output_path or DEFAULT_MULTI_CHUNKS_PATH
    if not path.exists():
        return ingest_all_regulations(reg_dir=reg_dir, output_path=path)
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    result = extract_pdf_chunks()
    print(f"Extracted {len(result)} HKMA SA-2 chunks -> {DEFAULT_CHUNKS_PATH}")
    multi = ingest_all_regulations()
    print(f"Extracted {len(multi)} multi-regulator chunks -> {DEFAULT_MULTI_CHUNKS_PATH}")
