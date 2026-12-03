from __future__ import annotations

from abc import ABC, abstractmethod

from src.schemas import Offre


class SourceAdapter(ABC):
    """Contrat commun aux sources d'offres (Jooble, Adzuna…).

    Ajouter une source = une sous-classe + une entrée dans `SOURCES`.
    """

    name: str

    @abstractmethod
    def search(self, keywords: str, location: str = "", page: int = 1) -> list[Offre]:
        """Retourne des offres normalisées."""

    @abstractmethod
    def health(self) -> bool:
        """Vérifie que la source répond."""


def dedupliquer(offres: list[Offre]) -> list[Offre]:
    """Dédoublonne des offres de sources différentes (titre + entreprise + ville)."""
    vues: set[str] = set()
    uniques: list[Offre] = []
    for offre in offres:
        cle = offre.cle_dedup()
        if cle in vues:
            continue
        vues.add(cle)
        uniques.append(offre)
    return uniques
