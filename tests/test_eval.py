from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def charger_harnais():
    spec = importlib.util.spec_from_file_location("eval_harness", ROOT / "eval" / "eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


harnais = charger_harnais()


class FausseReponse:
    def __init__(
        self,
        texte: str = "",
        outils: list[str] | None = None,
        artefacts: list[str] | None = None,
        confirmation: bool = False,
    ) -> None:
        self.reponse = texte
        self.passages: list[str] = []
        self.citations: list = []
        self.outils_appeles = outils or []
        self.artefacts = artefacts or []
        self.confirmation_demandee = confirmation


def charger_cases() -> list[dict]:
    chemin = ROOT / "eval" / "cases.jsonl"
    return [
        json.loads(ligne)
        for ligne in chemin.read_text(encoding="utf-8").splitlines()
        if ligne.strip()
    ]


def test_absence_explicite_est_acceptee() -> None:
    assert harnais.constat_absence("Le salaire n'est pas précisé dans l'offre.")
    assert harnais.constat_absence("Aucune offre ne mentionne Docker.")
    assert harnais.constat_absence("Cette information n'est pas indiquée.")
    assert not harnais.constat_absence("Le salaire est de 1 200 €.")


def test_sans_reponse_accepte_abstention_ou_absence() -> None:
    cas = {
        "id": "S99",
        "type": "sans_reponse",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
    }
    assert harnais.evaluer(cas, FausseReponse("Je ne sais pas."))["succes"] == 1
    assert harnais.evaluer(cas, FausseReponse("Le salaire n'est pas précisé."))["succes"] == 1
    assert harnais.evaluer(cas, FausseReponse("Le salaire est de 1 200 €."))["succes"] == 0


def test_multi_etapes_exige_outils_artefacts_et_confirmation() -> None:
    cas = {
        "id": "M99",
        "type": "multi_etapes",
        "reponse_attendue": "O084",
        "passages_attendus": [],
        "criteres": ["O084"],
        "outils_attendus": ["adapter_cv", "rediger_lettre"],
        "artefacts_attendus": ["cv_adapte", "lettre"],
        "confirmation_attendue": True,
    }
    complet = FausseReponse(
        "Dossier prêt pour O084.",
        outils=["adapter_cv", "rediger_lettre", "mettre_a_jour_suivi"],
        artefacts=["cv_adapte", "lettre", "suivi_mis_a_jour"],
        confirmation=True,
    )
    assert harnais.evaluer(cas, complet)["succes"] == 1

    sans_confirmation = FausseReponse(
        "Dossier prêt pour O084.",
        outils=["adapter_cv", "rediger_lettre"],
        artefacts=["cv_adapte", "lettre"],
        confirmation=False,
    )
    metriques = harnais.evaluer(cas, sans_confirmation)
    assert metriques["outils_ok"] == 1
    assert metriques["confirmation_ok"] == 0
    assert metriques["succes"] == 0


def test_aucun_cas_ne_contredit_ses_criteres_absents() -> None:
    for cas in charger_cases():
        for absent in cas.get("criteres_absents", []):
            assert absent not in cas["reponse_attendue"], cas["id"]


def test_tous_les_cas_multi_etapes_sont_notables() -> None:
    for cas in charger_cases():
        if cas["type"] != "multi_etapes":
            continue
        assert cas["outils_attendus"], cas["id"]
        assert cas["artefacts_attendus"], cas["id"]
        assert isinstance(cas["confirmation_attendue"], bool), cas["id"]


def test_passk_exige_toutes_les_tentatives() -> None:
    lignes = [
        {"niveau": 2, "cas_id": "A", "succes": 1},
        {"niveau": 2, "cas_id": "A", "succes": 1},
        {"niveau": 2, "cas_id": "A", "succes": 1},
        # B échoue une fois sur trois : instable, donc hors pass^3.
        {"niveau": 2, "cas_id": "B", "succes": 1},
        {"niveau": 2, "cas_id": "B", "succes": 0},
        {"niveau": 2, "cas_id": "B", "succes": 1},
        # C n'a pas de succès mesurable : ignoré.
        {"niveau": 2, "cas_id": "C", "succes": None},
        # D n'a que deux tentatives : incomplet, donc pas réussi.
        {"niveau": 2, "cas_id": "D", "succes": 1},
        {"niveau": 2, "cas_id": "D", "succes": 1},
        {"niveau": 3, "cas_id": "A", "succes": 1},
        {"niveau": 3, "cas_id": "A", "succes": 1},
        {"niveau": 3, "cas_id": "A", "succes": 1},
    ]
    agregat = harnais.agreger_passk(lignes, 3)

    assert agregat[2]["reussis"] == 1
    assert agregat[2]["total"] == 3
    assert agregat[2]["instables"] == 1
    assert agregat[3]["reussis"] == 1
    assert agregat[3]["total"] == 1
    assert agregat[3]["instables"] == 0
