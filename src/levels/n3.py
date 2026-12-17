from __future__ import annotations

from typing import Any

from src.agent.tools import ContexteAgent, rediger_lettre, verifier_lettre
from src.levels.correction import corriger_lettre
from src.levels.n2 import Niveau2
from src.schemas import ReponseRAG


def _consommer(generateur: Any) -> dict[str, Any]:
    while True:
        try:
            next(generateur)
        except StopIteration as arret:
            resultat = arret.value
            return resultat if isinstance(resultat, dict) else {}


class Niveau3:
    """Agent critique : vérifie les lettres produites et corrige les problèmes."""

    def __init__(self, client: Any, ctx: ContexteAgent) -> None:
        self.ctx = ctx
        self.n2 = Niveau2(client, ctx)

    def repondre(
        self,
        demande: str,
        *,
        historique: list[dict[str, str]] | None = None,
        resume: str = "",
    ) -> ReponseRAG:
        if historique is not None or resume:
            base = self.n2.repondre(demande, historique=historique, resume=resume)
        else:
            base = self.n2.repondre(demande)
        base.niveau = 3

        trace = getattr(self.n2.agent, "last_trace", None)
        lettres = list(dict.fromkeys(trace.lettres)) if trace else []
        corrections = 0

        for offre in lettres:
            resultat = _consommer(
                corriger_lettre(
                    self.ctx, offre, verifier=verifier_lettre, rediger=rediger_lettre
                )
            )
            if not resultat.get("corrigee"):
                continue
            corrections += 1
            base.artefacts = sorted(set(base.artefacts + ["rapport_verification"]))
            base.reponse += str(resultat.get("message", ""))

        base.corrections_appliquees = corrections
        return base

    def reinitialiser(self) -> None:
        self.n2.reinitialiser()
