from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import sys
import time

import faiss
import numpy as np
import webvtt
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

ROOT = pathlib.Path(__file__).resolve().parents[1]
MEM = ROOT / "memory"
MEM.mkdir(parents=True, exist_ok=True)

COURSE_NAME = os.getenv("COURSE_NAME", "Course").strip() or "Course"
EMB_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


def norm_whitespace(s: str) -> str:
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def read_pdf(fp: pathlib.Path) -> str:
    txt = []
    try:
        rdr = PdfReader(str(fp))
        for p in rdr.pages:
            t = p.extract_text() or ""
            if t.strip():
                txt.append(t)
    except Exception as e:
        print(f"[WARN] pdf read failed {fp}: {e}", file=sys.stderr)
    return "\n".join(txt)


def read_vtt(fp: pathlib.Path) -> str:
    captions = []
    try:
        for c in webvtt.read(str(fp)):
            captions.append(c.text)
    except Exception as e:
        print(f"[WARN] vtt read failed {fp}: {e}", file=sys.stderr)
    return "\n".join(captions)


def read_txt(fp: pathlib.Path) -> str:
    try:
        return fp.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        print(f"[WARN] txt read failed {fp}: {e}", file=sys.stderr)
        return ""


def chunk(text: str, max_chars=1200, overlap=120) -> list[str]:
    text = text.strip()
    if not text:
        return []
    chunks, i, n = [], 0, len(text)
    while i < n:
        j = min(i + max_chars, n)
        # стараемся резать по ближайшей границе предложения
        cut = text[i:j]
        m = re.search(r"(?s)^(.+?)([.!?])(\s|$)", cut[::-1])
        if m and j < n:
            # если нашли точку ближе к концу окна, смещаемся
            back = m.end()
            j = i + len(cut) - back + 1
            cut = text[i:j]
        chunks.append(cut.strip())
        if j >= n:
            break
        i = max(0, j - overlap)
    return chunks


def digest_path(p: pathlib.Path) -> str:
    h = hashlib.sha1(str(p).encode("utf-8")).hexdigest()[:12]
    return h


def collect_sources(course_dir: pathlib.Path) -> list[pathlib.Path]:
    exts = {".pdf", ".vtt", ".vvt", ".txt"}
    files = []
    for fp in course_dir.rglob("*"):
        if fp.is_file() and fp.suffix.lower() in exts:
            files.append(fp)
    files.sort()
    return files


def load_text(fp: pathlib.Path) -> tuple[str, str]:
    ext = fp.suffix.lower()
    if ext == ".pdf":
        return read_pdf(fp), "pdf"
    if ext in (".vtt", ".vvt"):
        return read_vtt(fp), "vtt"
    if ext == ".txt":
        return read_txt(fp), "txt"
    return "", "unknown"


def main():
    if len(sys.argv) < 2:
        print("usage: ingest_course.py /path/to/course_dir", file=sys.stderr)
        sys.exit(2)
    course_dir = pathlib.Path(sys.argv[1]).resolve()
    if not course_dir.exists():
        print(f"[ERR] not found: {course_dir}", file=sys.stderr)
        sys.exit(2)

    print(f"[INFO] Course: {COURSE_NAME} | Dir: {course_dir}")
    files = collect_sources(course_dir)
    if not files:
        print("[WARN] no files (.pdf/.vtt/.vvt/.txt) found", file=sys.stderr)

    model = SentenceTransformer(EMB_MODEL)
    records: list[dict] = []
    chunks_text: list[str] = []

    for fp in files:
        text, src_type = load_text(fp)
        text = norm_whitespace(text)
        if not text or len(text) < 100:
            continue
        parts = chunk(text)
        if not parts:
            continue
        doc_id = digest_path(fp)
        for idx, part in enumerate(parts):
            rec = {
                "doc_id": doc_id,
                "course": COURSE_NAME,
                "source_path": str(fp),
                "source_type": src_type,
                "title": fp.stem,
                "chunk_id": idx,
                "text": part,
            }
            records.append(rec)
            chunks_text.append(part)

    if not records:
        print("[ERR] nothing to index", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] chunks: {len(records)} | embedding: {EMB_MODEL}")
    embs = model.encode(
        chunks_text, normalize_embeddings=True, show_progress_bar=True)
    embs = np.asarray(embs, dtype="float32")

    index = faiss.IndexFlatIP(embs.shape[1])
    index.add(embs)

    # save
    ts = time.strftime("%Y%m%d-%H%M%S")
    base = f"{COURSE_NAME.lower().replace(' ', '_')}_{ts}"
    faiss_path = MEM / f"{base}.faiss"
    meta_path = MEM / f"{base}.meta.jsonl"
    dump_path = MEM / f"{base}.chunks.jsonl"
    latest_link_faiss = MEM / "retrieval_index.faiss"
    latest_link_meta = MEM / "retrieval_meta.jsonl"
    latest_link_chunks = MEM / "entries.jsonl"

    faiss.write_index(index, str(faiss_path))
    with meta_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with dump_path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(
                json.dumps(
                    {"text": r["text"], **{k: v for k,
                        v in r.items() if k != "text"}},
                    ensure_ascii=False,
                )
                + "\n"
            )

    # обновим "активные" ссылки
    for link, target in [
        (latest_link_faiss, faiss_path),
        (latest_link_meta, meta_path),
        (latest_link_chunks, dump_path),
    ]:
        try:
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(target.name)
        except Exception:
            # если ФС не поддерживает symlink — просто копия
            import shutil

            shutil.copy2(target, link)

    # readme-подсказка
    (MEM / "README.ingest.md").write_text(
        f"# Retrieval index\n\n- Course: {COURSE_NAME}\n- Files: {len(files)}\n- Chunks: {len(records)}\n- Embedding: {EMB_MODEL}\n- FAISS: {faiss_path.name}\n- Meta: {meta_path.name}\n- Chunks: {dump_path.name}\n",
        encoding="utf-8",
    )
    print(
        f"[OK] Indexed to: {faiss_path.name} (+meta/chunks). Latest symlinks updated.")


if __name__ == "__main__":
    main()
