from __future__ import annotations

from src.schemas import Offre
from src.sources.base import SourceAdapter


class AdzunaSource(SourceAdapter):
    """Stub — source non retenue faute de clé.

    Pour l'activer : renseigner ADZUNA_APP_ID / ADZUNA_APP_KEY dans .env,
    implémenter `search` sur https://api.adzuna.com/v1/api/jobs/fr/search/{page}
    (params app_id, app_key, what, where, results_per_page), puis normaliser
    vers `Offre`. Aucun autre fichier du pipeline n'est à modifier.
    """

    name = "adzuna"

    def search(self, keywords: str, location: str = "", page: int = 1) -> list[Offre]:
        raise NotImplementedError("Adzuna non configurée : voir la docstring.")

    def health(self) -> bool:
        return False
