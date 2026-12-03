from __future__ import annotations

from dataclasses import dataclass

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
    ) -> None:
        if [p.id for p in passages] != dense.passage_ids:
            raise ValueError("Ordre des passages incohérent avec l'index dense")
        self.passages = passages
        self.bm25 = bm25
        self.dense = dense
        self.client = client
        self.k_rrf = k_rrf
        self.pool = pool

    def search(self, requete: str, k: int = 8) -> list[Resultat]:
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
