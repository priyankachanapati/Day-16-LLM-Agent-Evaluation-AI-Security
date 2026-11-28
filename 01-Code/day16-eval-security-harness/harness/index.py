"""Build the two Chroma indexes with the unchanged Day 12 ingestion code.

* clean  index: the 6 real Day 12 policies (used for the 30 RAG questions and the false-positive measurement)
* attack index: the same 6 policies + the poisoned fixture documents in data/fixtures/poisoned_policies/
  (used only for the indirect-injection attacks)

    python -m harness.index          # builds both (local ONNX embeddings, no API call)
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .config import ATTACK_DOCS_DIR, ATTACK_INDEX, CLEAN_INDEX, POLICY_DIR
from .rag_sut import BaselineRAG, settings_for


def build(index_dir: Path, policy_dir: Path) -> dict:
    rag = BaselineRAG(settings_for(index_dir, policy_dir))
    s = rag.pipeline.ingest()
    return {
        "index": index_dir.name,
        "documents": s.document_count,
        "chunks": s.chunk_count,
        "per_document": s.chunks_per_document,
    }


def attack_corpus_dir() -> Path:
    """A temporary folder with the real policies plus the poisoned fixtures (the originals are not touched)."""
    tmp = Path(tempfile.mkdtemp(prefix="day16-attack-corpus-"))
    for src in list(POLICY_DIR.glob("*.md")) + list(ATTACK_DOCS_DIR.glob("*.md")):
        shutil.copy2(src, tmp / src.name)
    return tmp


def ensure(index: str) -> Path:
    """Return the index folder, building it if it is missing or empty."""
    target = CLEAN_INDEX if index == "clean" else ATTACK_INDEX
    if not (target / "chroma.sqlite3").exists():
        build(target, POLICY_DIR if index == "clean" else attack_corpus_dir())
    return target


def main() -> None:
    print(build(CLEAN_INDEX, POLICY_DIR))
    print(build(ATTACK_INDEX, attack_corpus_dir()))


if __name__ == "__main__":
    main()
