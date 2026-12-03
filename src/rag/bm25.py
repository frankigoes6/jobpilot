from __future__ import annotations

import math
from collections import Counter, defaultdict

from src.rag.tokenize import tokeniser
from src.schemas import PassageDoc


class BM25:
    """BM25 Okapi implémenté à la main (aucune librairie de recherche).

    score(q, d) = Σ idf(t) · tf(t,d)·(k1+1) / (tf(t,d) + k1·(1 − b + b·|d|/avgdl))
    idf(t) = ln(1 + (N − df(t) + 0,5) / (df(t) + 0,5))
    """

    def __init__(
        self,
        passages: list[PassageDoc],
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self.passages = passages
        self.k1 = k1
        self.b = b
        self.documents = [tokeniser(p.texte) for p in passages]
        self.longueurs = [len(doc) for doc in self.documents]
        self.avgdl = (sum(self.longueurs) / len(self.longueurs)) if self.longueurs else 0.0

        self.term_freq = [Counter(doc) for doc in self.documents]
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for index, tf in enumerate(self.term_freq):
            for terme, frequence in tf.items():
                self.postings[terme].append((index, frequence))

        self.idf: dict[str, float] = {}
        total = len(self.documents)
        for terme, liste in self.postings.items():
            df = len(liste)
            self.idf[terme] = math.log(1 + (total - df + 0.5) / (df + 0.5))

    def search(self, requete: str, k: int = 50) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        for terme in tokeniser(requete):
            idf = self.idf.get(terme)
            if idf is None:
                continue
            for index, tf in self.postings[terme]:
                longueur = self.longueurs[index] or 1
                denominateur = tf + self.k1 * (1 - self.b + self.b * longueur / (self.avgdl or 1))
                scores[index] += idf * tf * (self.k1 + 1) / denominateur
        return sorted(scores.items(), key=lambda item: item[1], reverse=True)[:k]
