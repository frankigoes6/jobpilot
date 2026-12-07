from __future__ import annotations

from unittest.mock import patch

from src.agent.loop import Trace, _exige_mise_a_jour
from src.citations import extraire_citations
from src.levels.n3 import Niveau3
from src.schemas import ReponseRAG


class FauxNiveau2:
    def __init__(self, client, ctx):
        self.agent = type("AgentFactice", (), {"last_trace": Trace(lettres=["O015"])})()

    def repondre(self, demande: str) -> ReponseRAG:
        return ReponseRAG(
            demande=demande,
            niveau=2,
            reponse="Lettre prête.",
            artefacts=["lettre"],
        )


def test_citations_acceptent_crochets_et_parentheses() -> None:
    assert extraire_citations("Voir [F09§1] et (CV§8).") == ["F09§1", "CV§8"]
    assert extraire_citations("[O101§1)") == []
    assert extraire_citations("sans citation") == []


def test_detection_demande_de_mise_a_jour() -> None:
    assert _exige_mise_a_jour("ajoute-la au suivi")
    assert _exige_mise_a_jour("mets à jour le suivi après confirmation")
    assert not _exige_mise_a_jour("fais le point sur mes candidatures")
    assert not _exige_mise_a_jour("je cherche une alternance")


def test_niveau3_corrige_une_lettre_et_reverifie() -> None:
    verifications = [
        {"verdict": "corriger", "problemes": ["citation CV§3 trop large"]},
        {"verdict": "ok", "problemes": []},
    ]
    with (
        patch("src.levels.n3.Niveau2", FauxNiveau2),
        patch("src.levels.n3.verifier_lettre", side_effect=verifications),
        patch("src.levels.n3.rediger_lettre") as rediger,
    ):
        niveau = Niveau3(object(), object())
        reponse = niveau.repondre("Rédige une lettre pour O015.")

    assert reponse.niveau == 3
    assert reponse.corrections_appliquees == 1
    assert "rapport_verification" in reponse.artefacts
    assert "Vérification après correction" in reponse.reponse
    rediger.assert_called_once()
