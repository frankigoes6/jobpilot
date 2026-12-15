from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.cv import passages_cv
from src.llm.client import LLMClient
from src.rag.bm25 import BM25
from src.rag.dense import DenseIndex
from src.rag.fusion import classer, fusion_rrf
from src.schemas import PassageDoc


@dataclass
class Resultat:
    passage: PassageDoc
    score: float
    rang_bm25: int | None = None
    rang_dense: int | None = None
    score_bm25: float | None = None
    score_dense: float | None = None


class HybridRetriever:
    """Recherche hybride : BM25 + embeddings, fusion RRF.

    BM25 et RRF sont écrits à la main ; seuls les embeddings passent par l'API.
    """

    def __init__(
        self,
        passages: list[PassageDoc],
        bm25: BM25,
        dense: DenseIndex,
        client: LLMClient,
        k_rrf: int = 60,
        pool: int = 50,
        *,
        _dense_vers_effectif: list[int | None] | None = None,
    ) -> None:
        if _dense_vers_effectif is None and [p.id for p in passages] != dense.passage_ids:
            raise ValueError("Ordre des passages incohérent avec l'index dense")
        self.passages = passages
        self.bm25 = bm25
        self.dense = dense
        self.client = client
        self.k_rrf = k_rrf
        self.pool = pool
        self._dense_vers_effectif = _dense_vers_effectif
        self._vecteurs_cv: list[tuple[int, np.ndarray]] | None = None

    @classmethod
    def avec_cv(
        cls,
        passages_base: list[PassageDoc],
        dense: DenseIndex,
        client: LLMClient,
        cv_markdown: str,
        k_rrf: int = 60,
        pool: int = 50,
    ) -> HybridRetriever:
        """Retriever dont les passages CV sont remplacés par un CV personnalisé."""
        if [p.id for p in passages_base] != dense.passage_ids:
            raise ValueError("Ordre des passages incohérent avec l'index dense")
        non_cv = [p for p in passages_base if p.doc_type != "cv"]
        passages_effectifs = [*non_cv, *passages_cv(cv_markdown)]
        mapping: list[int | None] = []
        index_effectif = 0
        for passage in passages_base:
            if passage.doc_type == "cv":
                mapping.append(None)
            else:
                mapping.append(index_effectif)
                index_effectif += 1
        return cls(
            passages_effectifs,
            BM25(passages_effectifs),
            dense,
            client,
            k_rrf=k_rrf,
            pool=pool,
            _dense_vers_effectif=mapping,
        )

    def search(self, requete: str, k: int = 8) -> list[Resultat]:
        if self._dense_vers_effectif is not None:
            return self._search_avec_cv(requete, k)
        bm25_hits = self.bm25.search(requete, self.pool)
        vecteur = self.client.embed([requete])[0]
        dense_hits = self.dense.search(vecteur, self.pool)

        classement_bm25 = [index for index, _ in bm25_hits]
        classement_dense = [index for index, _ in dense_hits]
        scores = fusion_rrf([classement_bm25, classement_dense], k=self.k_rrf)

        rangs_bm25 = {index: rang for rang, index in enumerate(classement_bm25, start=1)}
        rangs_dense = {index: rang for rang, index in enumerate(classement_dense, start=1)}
        scores_bm25 = dict(bm25_hits)
        scores_dense = dict(dense_hits)

        return [
            Resultat(
                passage=self.passages[index],
                score=score,
                rang_bm25=rangs_bm25.get(index),
                rang_dense=rangs_dense.get(index),
                score_bm25=scores_bm25.get(index),
                score_dense=scores_dense.get(index),
            )
            for index, score in classer(scores, k)
        ]

    def _search_avec_cv(self, requete: str, k: int) -> list[Resultat]:
        assert self._dense_vers_effectif is not None
        bm25_hits = self.bm25.search(requete, self.pool)
        vecteur = np.asarray(self.client.embed([requete])[0], dtype=np.float32)

        # Pool élargi : on perd les indices des anciens passages CV en route.
        dense_hits: list[tuple[int, float]] = []
        for index_dense, score in self.dense.search(vecteur, self.pool * 2):
            index_effectif = self._dense_vers_effectif[index_dense]
            if index_effectif is not None:
                dense_hits.append((index_effectif, float(score)))

        vecteurs_cv = self._vecteurs_cv_passages()
        if vecteurs_cv:
            norme = float(np.linalg.norm(vecteur)) or 1.0
            direction = vecteur / norme
            for index_effectif, vecteur_cv in vecteurs_cv:
                norme_cv = float(np.linalg.norm(vecteur_cv)) or 1.0
                score = float(vecteur_cv @ direction / norme_cv)
                dense_hits.append((index_effectif, score))
        dense_hits.sort(key=lambda item: item[1], reverse=True)
        dense_hits = dense_hits[: self.pool]

        classement_bm25 = [index for index, _ in bm25_hits]
        classement_dense = [index for index, _ in dense_hits]
        scores = fusion_rrf([classement_bm25, classement_dense], k=self.k_rrf)

        rangs_bm25 = {index: rang for rang, index in enumerate(classement_bm25, start=1)}
        rangs_dense = {index: rang for rang, index in enumerate(classement_dense, start=1)}
        scores_bm25 = dict(bm25_hits)
        scores_dense = dict(dense_hits)

        return [
            Resultat(
                passage=self.passages[index],
                score=score,
                rang_bm25=rangs_bm25.get(index),
                rang_dense=rangs_dense.get(index),
                score_bm25=scores_bm25.get(index),
                score_dense=scores_dense.get(index),
            )
            for index, score in classer(scores, k)
        ]

    def _vecteurs_cv_passages(self) -> list[tuple[int, np.ndarray]]:
        if self._vecteurs_cv is None:
            passages = [
                (index, passage)
                for index, passage in enumerate(self.passages)
                if passage.doc_type == "cv"
            ]
            if not passages:
                self._vecteurs_cv = []
            else:
                embeddings = self.client.embed([p.texte for _, p in passages])
                self._vecteurs_cv = [
                    (index, np.asarray(embedding, dtype=np.float32))
                    for (index, _), embedding in zip(passages, embeddings, strict=True)
                ]
        return self._vecteurs_cv
