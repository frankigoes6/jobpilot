#!/usr/bin/env python3
"""Construit le corpus (offres + fiches + CV) et l'index hybride.

    uv run python scripts/build_corpus.py
    uv run python scripts/build_corpus.py --reembed   # force les embeddings

Les embeddings sont mis en cache : relancer ne repaie que les textes nouveaux.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import ROOT, settings
from src.llm.client import LLMClient
from src.rag.corpus import (
    charger_snapshot,
    construire_passages,
    sauver_corpus,
)
from src.rag.dense import DenseIndex


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=None)
    parser.add_argument("--reembed", action="store_true")
    args = parser.parse_args()

    snapshot = args.snapshot
    if snapshot is None:
        snapshots = sorted((ROOT / "data" / "snapshot").glob("offers_*.json"))
        if not snapshots:
            print("❌ aucun snapshot : lance scripts/snapshot.py")
            return 1
        snapshot = snapshots[-1]

    offres = charger_snapshot(snapshot)
    passages, docs = construire_passages(
        offres,
        fiches_dir=ROOT / "data" / "corpus" / "fiches",
        cv_path=ROOT / "data" / "cv" / "cv.md",
    )
    corpus_dir = ROOT / "data" / "corpus"
    sauver_corpus(passages, docs, corpus_dir)

    index_dir = settings.chemin_index
    meta_path = index_dir / "embeddings_meta.json"

    tokens = sum(p.tokens_estimes for p in passages)
    print(f"snapshot : {snapshot.name} — {len(offres)} offres")
    print(f"passages : {len(passages)} (~{tokens} tokens, {len(docs)} documents)")

    if not settings.has_llm:
        print("❌ OPENCODE_API_KEY absente : impossible de calculer les embeddings")
        return 1

    if meta_path.exists() and not args.reembed:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fichier = index_dir / meta.get("fichier", "embeddings.npy")
        if (
            meta.get("empreinte_passages") == DenseIndex.empreinte(passages)
            and fichier.exists()
        ):
            print("index dense : déjà à jour (--reembed pour forcer)")
            return 0

    client = LLMClient()
    debut = time.perf_counter()
    print(f"embeddings : {settings.opencode_embed_model} ({len(passages)} passages)…")
    vecteurs = client.embed([p.texte for p in passages])
    duree = time.perf_counter() - debut

    matrice = np.asarray(vecteurs, dtype=np.float32)
    index = DenseIndex([p.id for p in passages], matrice, settings.opencode_embed_model)
    index.save(index_dir, passages)

    print(
        f"✅ index : {matrice.shape[0]} × {matrice.shape[1]} — "
        f"{duree:.1f} s — {index_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
