from __future__ import annotations

import html
import re
from typing import Any

import httpx

from src.config import Settings
from src.config import settings as default_settings
from src.schemas import Offre
from src.sources.base import SourceAdapter

BALISES = re.compile(r"<[^>]+>")


def _propre(texte: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(BALISES.sub(" ", texte or ""))).strip()


class JoobleSource(SourceAdapter):
    """API Jooble : POST https://jooble.org/api/{key}."""

    name = "jooble"

    def __init__(self, settings: Settings | None = None) -> None:
        self.s = settings or default_settings
        if not self.s.jooble_api_key:
            raise RuntimeError("JOOBLE_API_KEY absente. Renseigne .env.")

    def search(
        self, keywords: str, location: str = "", page: int = 1, timeout: float = 40.0
    ) -> list[Offre]:
        payload = {"keywords": keywords, "location": location, "page": str(page)}
        response = httpx.post(
            f"{self.s.jooble_base_url.rstrip('/')}/{self.s.jooble_api_key}",
            json=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "jobpilot/0.1 (projet academique)",
            },
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        return [self._normaliser(job) for job in data.get("jobs") or []]

    def _normaliser(self, job: dict[str, Any]) -> Offre:
        source_id = str(job.get("id") or job.get("jobId") or "")
        return Offre(
            id=f"jooble:{source_id}",
            source="jooble",
            source_id=source_id,
            titre=_propre(job.get("title", "")),
            entreprise=_propre(job.get("company", "")),
            ville=_propre(job.get("location", "")),
            contrat=_propre(job.get("type", "")),
            description=_propre(job.get("snippet", "")),
            salaire=_propre(job.get("salary", "")),
            url=job.get("link", ""),
            date_publication=_propre(job.get("updated", "")),
            raw=job,
        )

    def health(self) -> bool:
        try:
            return bool(self.search("data", "Paris", page=1))
        except Exception:  # noqa: BLE001 - une source injoignable n'est pas fatale
            return False
