from __future__ import annotations

from typing import Any

from src.agent.tools import ContexteAgent, rediger_lettre, verifier_lettre
from src.levels.n2 import Niveau2
from src.schemas import ReponseRAG


class Niveau3:
    """Agent critique : vérifie les lettres produites et corrige les problèmes."""

    def __init__(self, client: Any, ctx: ContexteAgent) -> None:
        self.client = client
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
            verification = verifier_lettre(self.ctx, offre)
            if verification.get("verdict") != "corriger":
                continue

            problemes = "; ".join(str(p) for p in verification.get("problemes", []))
            rediger_lettre(
                self.ctx,
                offre,
                consignes=(
                    "Corrige la lettre précédente en supprimant les affirmations "
                    f"non sourcées et les citations incorrectes. Problèmes : {problemes}"
                ),
            )
            apres = verifier_lettre(self.ctx, offre)
            corrections += 1
            base.artefacts = sorted(set(base.artefacts + ["rapport_verification"]))
            base.reponse += (
                f"\n\nVérification après correction ({offre}) : "
                f"{apres.get('verdict', 'indetermine')}."
            )

        base.corrections_appliquees = corrections
        return base

    def reinitialiser(self) -> None:
        self.n2.reinitialiser()
