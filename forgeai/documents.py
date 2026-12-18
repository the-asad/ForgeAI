"""Document loading, inventory and chunking. Fully deterministic, no LLM.

Supported: .pdf .txt .md .markdown .csv .tsv .docx .html .htm .json
Anything else (or unreadable) is recorded in the inventory with a status instead of crashing.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from pathlib import Path

from .schemas import Chunk, DocInfo, DocumentInventory

TEXT_EXT = {".txt", ".md", ".markdown", ".json"}
TABLE_EXT = {".csv", ".tsv"}
SUPPORTED = TEXT_EXT | TABLE_EXT | {".pdf", ".docx", ".html", ".htm"}
MAX_CHARS = 400_000


def make_doc_id(rel_path: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "_", rel_path.lower()).strip("_")
    return stem[:60] or "doc"


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc == "utf-16" and not raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return text
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_pdf(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [(p.extract_text() or "") for p in reader.pages]
    return "\n\n".join(pages), len(pages)


def _read_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    xml = re.sub(r"</w:p>", "\n\n", xml)
    xml = re.sub(r"<w:tab/>", "\t", xml)
    return re.sub(r"<[^>]+>", "", xml)


def _read_html(path: Path) -> str:
    html = _read_text(path)
    html = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    html = re.sub(r"(?i)</(p|div|h\d|li|tr|br)>", "\n\n", html)
    return re.sub(r"<[^>]+>", " ", html)


def read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    text = _read_text(path)
    sample = text[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return [], []
    header = [h.strip() or f"col_{i+1}" for i, h in enumerate(rows[0])]
    seen: dict[str, int] = {}
    for i, h in enumerate(header):  # de-duplicate column names
        if h in seen:
            seen[h] += 1
            header[i] = f"{h}_{seen[h]}"
        else:
            seen[h] = 0
    out = []
    for r in rows[1:]:
        r = (r + [""] * len(header))[: len(header)]
        out.append({h: v.strip() for h, v in zip(header, r)})
    return header, out


def extract_text(path: Path) -> tuple[str, dict]:
    ext = path.suffix.lower()
    meta: dict = {}
    if ext == ".pdf":
        text, pages = _read_pdf(path)
        meta["pages"] = pages
    elif ext == ".docx":
        text = _read_docx(path)
    elif ext in (".html", ".htm"):
        text = _read_html(path)
    elif ext in TABLE_EXT:
        header, rows = read_table(path)
        meta["columns"] = header
        meta["row_count"] = len(rows)
        text = "\n".join(" | ".join(f"{k}: {v}" for k, v in row.items()) for row in rows)
    else:
        text = _read_text(path)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()
    return text[:MAX_CHARS], meta


def inspect_folder(root: Path) -> tuple[DocumentInventory, dict[str, str]]:
    """Return the inventory plus {doc_id: text} for usable documents."""
    root = Path(root)
    docs: list[DocInfo] = []
    texts: dict[str, str] = {}
    warnings: list[str] = []
    if not root.exists() or not root.is_dir():
        return DocumentInventory(root=str(root), documents=[], warnings=[f"folder not found: {root}"]), {}
    used_ids: set[str] = set()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue  # hidden files (.DS_Store etc.)
        doc_id = make_doc_id(rel)
        while doc_id in used_ids:
            doc_id += "_x"
        used_ids.add(doc_id)
        raw = path.read_bytes()
        info = DocInfo(doc_id=doc_id, rel_path=rel, type=path.suffix.lower().lstrip(".") or "none",
                       bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        if path.suffix.lower() not in SUPPORTED:
            info.status, info.note = "unsupported", "file type not supported"
            docs.append(info)
            warnings.append(f"skipped unsupported file {rel}")
            continue
        try:
            text, meta = extract_text(path)
        except Exception as e:  # corrupt file etc.
            info.status, info.note = "failed", f"{type(e).__name__}: {str(e)[:120]}"
            docs.append(info)
            warnings.append(f"could not read {rel}: {info.note}")
            continue
        info.char_count = len(text)
        info.pages = meta.get("pages")
        info.columns = meta.get("columns")
        info.row_count = meta.get("row_count")
        info.preview = text[:300]
        if not text.strip():
            if info.type == "pdf":
                info.status, info.note = "suspected_scanned", "no text layer (OCR not supported)"
            else:
                info.status, info.note = "empty", "no text extracted"
            warnings.append(f"{rel}: {info.note}")
        elif info.type == "pdf" and info.pages and len(text) / info.pages < 40:
            info.status, info.note = "suspected_scanned", "very little text per page (OCR not supported)"
            warnings.append(f"{rel}: {info.note}")
        else:
            texts[doc_id] = text
        docs.append(info)
    if not texts:
        warnings.append("no usable documents found")
    return DocumentInventory(root=str(root), documents=docs, warnings=warnings), texts


def chunk_text(doc_id: str, text: str, size: int, overlap: int, tabular: bool = False) -> list[Chunk]:
    """Paragraph-aware chunking. Tabular docs are chunked by whole rows (one row never split)."""
    units = text.split("\n") if tabular else [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    # split oversized units on sentence boundaries, then hard-wrap
    pieces: list[str] = []
    for u in units:
        if len(u) <= size:
            pieces.append(u)
            continue
        sents = re.split(r"(?<=[.!?])\s+", u)
        buf = ""
        for s in sents:
            while len(s) > size:
                pieces.append(s[:size])
                s = s[size - overlap:]
            if len(buf) + len(s) + 1 > size and buf:
                pieces.append(buf)
                buf = buf[-overlap:] + " " + s if overlap else s
            else:
                buf = (buf + " " + s).strip()
        if buf:
            pieces.append(buf)
    chunks: list[Chunk] = []
    buf: list[str] = []
    sep = "\n" if tabular else "\n\n"
    for p in pieces:
        if buf and len(sep.join(buf)) + len(p) > size:
            chunks.append(Chunk(chunk_id=f"{doc_id}#c{len(chunks)}", doc_id=doc_id, text=sep.join(buf)))
            # overlap: carry the last unit if it is small enough (never for tables: rows are atomic)
            buf = [buf[-1]] if (not tabular and overlap and len(buf[-1]) <= overlap) else []
        buf.append(p)
    if buf:
        chunks.append(Chunk(chunk_id=f"{doc_id}#c{len(chunks)}", doc_id=doc_id, text=sep.join(buf)))
    return chunks


def chunk_corpus(inv: DocumentInventory, texts: dict[str, str], size: int, overlap: int) -> list[Chunk]:
    out: list[Chunk] = []
    tab = {d.doc_id for d in inv.tabular()}
    for d in inv.usable():
        if d.doc_id in texts:
            out.extend(chunk_text(d.doc_id, texts[d.doc_id], size, overlap, tabular=d.doc_id in tab))
    return out
