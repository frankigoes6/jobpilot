from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from typing import Any

from src.config import ROOT

MAX_CACHE_CV = 8
CV_PROJET = ROOT / "data" / "cv" / "cv.md"

_VERROU = threading.Lock()
_RESSOURCES: Ressources | None = None


@dataclass
class Ressources:
    client: Any
    passages: list[Any]
    offres: dict[str, Any]
    profil: Any
    dense: Any
    retriever_base: Any
    _cache_cv: dict[str, Any] = field(default_factory=dict)
    _verrou_cv: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def retriever_pour_cv(self, markdown: str) -> Any:
        from src.cv import normaliser_cv_markdown
        from src.rag.retriever import HybridRetriever

        normalise = normaliser_cv_markdown(markdown)
        cle = hashlib.sha256(normalise.encode("utf-8")).hexdigest()
        with self._verrou_cv:
            if cle in self._cache_cv:
                return self._cache_cv[cle]
            retriever = HybridRetriever.avec_cv(
                self.passages, self.dense, self.client, normalise
            )
            while len(self._cache_cv) >= MAX_CACHE_CV:
                self._cache_cv.pop(next(iter(self._cache_cv)), None)
            self._cache_cv[cle] = retriever
            return retriever


def charger_ressources() -> Ressources:
    """Charge (une seule fois) client, corpus, index et retriever de base."""
    global _RESSOURCES
    if _RESSOURCES is not None:
        return _RESSOURCES
    with _VERROU:
        if _RESSOURCES is not None:
            return _RESSOURCES
        from src.config import settings
        from src.llm.client import LLMClient
        from src.matching import charger_profil_cv
        from src.rag.bm25 import BM25
        from src.rag.corpus import charger_corpus, charger_snapshot
        from src.rag.dense import DenseIndex
        from src.rag.retriever import HybridRetriever

        client = LLMClient()
        passages, docs = charger_corpus(ROOT / "data" / "corpus")
        offres_liste = charger_snapshot(
            ROOT / "data" / "snapshot" / "offers_2026-12-03.json"
        )
        code_par_source = {
            document["source_id"]: document["doc_id"]
            for document in docs
            if document["type"] == "offre"
        }
        offres = {
            code_par_source[offre.source_id]: offre
            for offre in offres_liste
            if offre.source_id in code_par_source
        }
        profil = charger_profil_cv(CV_PROJET)
        dense = DenseIndex.load(settings.chemin_index)
        retriever = HybridRetriever(passages, BM25(passages), dense, client)
        _RESSOURCES = Ressources(
            client=client,
            passages=passages,
            offres=offres,
            profil=profil,
            dense=dense,
            retriever_base=retriever,
        )
        return _RESSOURCES
