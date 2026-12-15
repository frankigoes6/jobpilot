from __future__ import annotations

from src.config import settings as default_settings
from src.levels.common import (
    SYSTEM_PROMPT,
    est_abstention,
    extraire_citations,
    prompt_n1,
)
from src.llm.client import LLMClient
from src.memoire import construire_messages
from src.rag.retriever import HybridRetriever
from src.schemas import Citation, ReponseRAG


class Niveau1:
    """RAG : recherche hybride, passages numérotés, citations, abstention."""

    def __init__(
        self,
        client: LLMClient,
        retriever: HybridRetriever,
        k: int = 8,
        max_tokens: int | None = None,
    ) -> None:
        self.client = client
        self.retriever = retriever
        self.k = k
        self.max_tokens = max_tokens or default_settings.max_tokens_answer

    def repondre(
        self,
        question: str,
        *,
        historique: list[dict[str, str]] | None = None,
        resume: str = "",
    ) -> ReponseRAG:
        resultats = self.retriever.search(question, k=self.k)
        resultat = self.client.chat(
            construire_messages(
                SYSTEM_PROMPT, prompt_n1(question, resultats), historique, resume
            ),
            max_tokens=self.max_tokens,
            tags={"niveau": 1},
        )

        connus = {r.passage.id for r in resultats}
        citations = [
            Citation(passage_id=identifiant)
            for identifiant in dict.fromkeys(extraire_citations(resultat.text))
            if identifiant in connus
        ]
        return ReponseRAG(
            demande=question,
            niveau=1,
            reponse=resultat.text,
            passages=[r.passage.id for r in resultats],
            citations=citations,
            abstention=est_abstention(resultat.text),
            modele=resultat.model,
            tokens_in=resultat.tokens_in,
            tokens_out=resultat.tokens_out,
            cout_usd=resultat.cost_usd,
            allowance_usd=resultat.allowance_usd,
            latence_s=resultat.latency_s,
            cache_hit=resultat.cached,
            finish_reason=resultat.finish_reason or "",
        )
