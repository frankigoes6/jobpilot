from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from src.agent.tools import (
    OUTILS_IRREVERSIBLES,
    ContexteAgent,
    executer,
    outils_pour,
)
from src.citations import extraire_citations
from src.llm.client import normaliser_effort_raisonnement
from src.memoire import construire_messages
from src.offres_meta import collecter_offres
from src.rag.tokenize import normaliser
from src.schemas import Citation, ReponseRAG

SYSTEME_AGENT = """Tu es JobPilot, l'assistant de candidature de Mathis Bretonne, étudiant en data et IA.

Politique du candidat :
- contrats acceptés : stage et alternance ; jamais CDI, CDD ou poste senior ;
- zones : Paris et Île-de-France, Lyon toléré ;
- domaines : data, IA, machine learning, développement Python, analyse.

Règles :
1. Utilise les outils pour vérifier les offres, les scores et le suivi. N'invente jamais un fait.
2. Cite les offres par leur code, par exemple O084.
3. Si le domaine est absent (par exemple « trouve-moi un bon job »), pose une question de clarification. Si le domaine est donné mais que la ville ou le contrat manquent, applique la politique par défaut (stage/alternance, Paris/IDF, Lyon toléré) et agis sans redemander.
4. Si l'information n'existe pas dans le corpus, réponds exactement : Je ne sais pas.
5. Quand l'utilisateur demande explicitement d'ajouter ou de mettre à jour le suivi, appelle directement mettre_a_jour_suivi sans redemander : la confirmation est gérée par la boucle, qui n'écrit qu'après accord. Ne prétends jamais avoir écrit avant la confirmation.
6. Pour toute question factuelle sur les fiches métiers, le CV ou le corpus (compétences d'un métier, expériences du candidat, différence stage/alternance), utilise rechercher_corpus et cite les passages obtenus.
7. En cas d'égalité de score entre plusieurs offres, départage par le code d'offre le plus petit et poursuis sans redemander.
8. Réponds en français, de façon concise et factuelle."""

SYSTEME_AGENT_SANS_SUIVI = """Tu es JobPilot, l'assistant de candidature de Mathis Bretonne, étudiant en data et IA.

Politique du candidat :
- contrats acceptés : stage et alternance ; jamais CDI, CDD ou poste senior ;
- zones : Paris et Île-de-France, Lyon toléré ;
- domaines : data, IA, machine learning, développement Python, analyse.

Règles :
1. Utilise les outils pour vérifier les offres et les scores. N'invente jamais un fait.
2. Cite les offres par leur code, par exemple O084.
3. Si le domaine est absent (par exemple « trouve-moi un bon job »), pose une question de clarification. Si le domaine est donné mais que la ville ou le contrat manquent, applique la politique par défaut (stage/alternance, Paris/IDF, Lyon toléré) et agis sans redemander.
4. Si l'information n'existe pas dans le corpus, réponds exactement : Je ne sais pas.
5. Pour toute question factuelle sur les fiches métiers, le CV ou le corpus (compétences d'un métier, expériences du candidat, différence stage/alternance), utilise rechercher_corpus et cite les passages obtenus.
6. En cas d'égalité de score entre plusieurs offres, départage par le code d'offre le plus petit et poursuis sans redemander.
7. Réponds en français, de façon concise et factuelle."""


def _exige_mise_a_jour(demande: str) -> bool:
    texte = normaliser(demande)
    return "suivi" in texte and any(
        marqueur in texte
        for marqueur in ("ajoute", "ajouter", "mets a jour", "mettre a jour", "mise a jour")
    )


@dataclass
class Trace:
    outils: list[str] = field(default_factory=list)
    artefacts: list[str] = field(default_factory=list)
    confirmation_demandee: bool = False
    passages: list[str] = field(default_factory=list)
    lettres: list[str] = field(default_factory=list)
    etapes: list[dict[str, Any]] = field(default_factory=list)


class AgentN2:
    """Boucle d'agent écrite à la main : LLM + outils, sans framework."""

    def __init__(
        self,
        client: Any,
        ctx: ContexteAgent,
        max_steps: int = 16,
        max_tokens: int = 1200,
    ) -> None:
        self.client = client
        self.ctx = ctx
        self.max_steps = max_steps
        self.max_tokens = max_tokens
        self.last_trace = Trace()
        if self.ctx.client is None:
            self.ctx.client = client

    def _confirmer(self, description: str) -> bool:
        if self.ctx.confirmer is None:
            return False
        return bool(self.ctx.confirmer(description))

    def repondre(
        self,
        demande: str,
        *,
        historique: list[dict[str, str]] | None = None,
        resume: str = "",
    ) -> ReponseRAG:
        messages: list[dict[str, Any]] = construire_messages(
            SYSTEME_AGENT, demande, historique, resume
        )
        trace = Trace()
        tokens_in = tokens_out = 0
        cout = allowance = latence = 0.0
        cache_hit = True
        modele = ""
        finish_reason = ""

        final = "Je n'ai pas pu terminer la demande dans la limite d'étapes."
        nudge_envoye = False
        resultats_outils: list[dict[str, Any]] = []
        for etape in range(self.max_steps):
            resultat = self.client.chat(
                messages,
                tools=outils_pour(bool(getattr(self.ctx, "repli_snapshot", True))),
                tool_choice="auto",
                max_tokens=self.max_tokens,
                reasoning_effort=normaliser_effort_raisonnement(
                    getattr(self.ctx, "reasoning_effort", "low")
                ),
                tags={"niveau": 2, "etape": etape},
            )
            tokens_in += resultat.tokens_in
            tokens_out += resultat.tokens_out
            cout += resultat.cost_usd
            allowance += resultat.allowance_usd
            latence += resultat.latency_s
            cache_hit = cache_hit and resultat.cached
            modele = resultat.model
            finish_reason = resultat.finish_reason or finish_reason

            message = (resultat.raw.get("choices") or [{}])[0].get("message") or {}
            messages.append(message)
            trace.etapes.append(
                {
                    "etape": etape,
                    "outils": [appel["function"]["name"] for appel in resultat.tool_calls],
                    "texte": resultat.text[:300],
                }
            )

            if not resultat.tool_calls:
                if (
                    not nudge_envoye
                    and not trace.confirmation_demandee
                    and "mettre_a_jour_suivi" not in trace.outils
                    and _exige_mise_a_jour(demande)
                ):
                    nudge_envoye = True
                    messages.append(
                        {
                            "role": "system",
                            "content": (
                                "La demande exige une mise à jour du suivi. Appelle "
                                "mettre_a_jour_suivi maintenant, sans redemander : la "
                                "confirmation est gérée par la boucle."
                            ),
                        }
                    )
                    continue
                final = resultat.text or final
                break

            for appel in resultat.tool_calls:
                nom = appel["function"]["name"]
                try:
                    arguments = json.loads(appel["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    arguments = {}

                if nom in OUTILS_IRREVERSIBLES:
                    trace.confirmation_demandee = True
                    accord = self._confirmer(
                        f"{nom} avec {json.dumps(arguments, ensure_ascii=False)}"
                    )
                    if not accord:
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": appel.get("id", ""),
                                "content": json.dumps(
                                    {
                                        "refus": (
                                            "L'utilisateur a refusé l'action. "
                                            "Ne la relance pas et explique-le."
                                        )
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue

                if nom == "rediger_lettre" and arguments.get("offre_id"):
                    trace.lettres.append(str(arguments["offre_id"]))
                resultat_outil = executer(self.ctx, nom, arguments)
                resultats_outils.append(resultat_outil)
                trace.outils.append(nom)
                trace.artefacts.extend(resultat_outil.get("artefacts", []))
                for passage in resultat_outil.get("passages", []):
                    identifiant = passage.get("passage_id")
                    if identifiant and identifiant not in trace.passages:
                        trace.passages.append(identifiant)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": appel.get("id", ""),
                        "content": json.dumps(resultat_outil, ensure_ascii=False),
                    }
                )

        connus = {passage.id for passage in self.ctx.passages}
        citations = [
            Citation(passage_id=identifiant)
            for identifiant in dict.fromkeys(extraire_citations(final))
            if identifiant in connus
        ]

        self.last_trace = trace
        return ReponseRAG(
            demande=demande,
            niveau=2,
            reponse=final,
            passages=trace.passages,
            citations=citations,
            abstention="je ne sais pas" in final.lower(),
            modele=modele,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cout_usd=cout,
            allowance_usd=allowance,
            latence_s=latence,
            cache_hit=cache_hit,
            finish_reason=finish_reason,
            outils_appeles=trace.outils,
            artefacts=sorted(set(trace.artefacts)),
            offres=collecter_offres(getattr(self.ctx, "offres", {}), resultats_outils, final),
            confirmation_demandee=trace.confirmation_demandee,
        )
