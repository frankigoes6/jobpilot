from __future__ import annotations

from src.config import settings as default_settings
from src.levels.common import SYSTEM_PROMPT
from src.llm.client import LLMClient
from src.memoire import construire_messages
from src.schemas import ReponseRAG


class Niveau0:
    """Référence : même LLM, même prompt système, sans documents ni outils."""

    def __init__(self, client: LLMClient, max_tokens: int | None = None) -> None:
        self.client = client
        self.max_tokens = max_tokens or default_settings.max_tokens_answer

    def repondre(
        self,
        question: str,
        *,
        historique: list[dict[str, str]] | None = None,
        resume: str = "",
    ) -> ReponseRAG:
        resultat = self.client.chat(
            construire_messages(SYSTEM_PROMPT, question, historique, resume),
            max_tokens=self.max_tokens,
            tags={"niveau": 0},
        )
        return ReponseRAG(
            demande=question,
            niveau=0,
            reponse=resultat.text,
            passages=[],
            citations=[],
            abstention="je ne sais pas" in resultat.text.lower(),
            modele=resultat.model,
            tokens_in=resultat.tokens_in,
            tokens_out=resultat.tokens_out,
            cout_usd=resultat.cost_usd,
            allowance_usd=resultat.allowance_usd,
            latence_s=resultat.latency_s,
            cache_hit=resultat.cached,
            finish_reason=resultat.finish_reason or "",
        )
