from __future__ import annotations

import shutil
from datetime import date

import pytest

from src.agent.tools import (
    ContexteAgent,
    adapter_cv,
    lire_suivi,
    mettre_a_jour_suivi,
    rechercher_offres,
    scorer_matching,
)
from src.config import ROOT
from src.matching import (
    charger_profil_cv,
    score_lieu,
    scorer_offre,
)
from src.rag.corpus import charger_corpus, charger_snapshot
from src.schemas import Offre

SNAPSHOT = ROOT / "data" / "snapshot" / "offers_2026-12-03.json"
CV = ROOT / "data" / "cv" / "cv.md"
SUIVI_DEMO = ROOT / "data" / "suivi" / "suivi_demo.xlsx"


@pytest.fixture(scope="module")
def profil():
    return charger_profil_cv(CV)


@pytest.fixture(scope="module")
def passages_et_docs():
    return charger_corpus(ROOT / "data" / "corpus")


@pytest.fixture()
def contexte(tmp_path, profil, passages_et_docs):
    passages, docs = passages_et_docs
    offres = charger_snapshot(SNAPSHOT)
    code_par_source = {
        document["source_id"]: document["doc_id"]
        for document in docs
        if document["type"] == "offre"
    }
    offres_par_code = {
        code_par_source[offre.source_id]: offre
        for offre in offres
        if offre.source_id in code_par_source
    }
    suivi = tmp_path / "suivi.xlsx"
    shutil.copyfile(SUIVI_DEMO, suivi)
    return ContexteAgent(
        offres=offres_par_code,
        passages=passages,
        profil=profil,
        suivi_path=suivi,
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
    )


def test_profil_cv_extrait_les_bonnes_informations(profil) -> None:
    assert profil.nom == "Mathis Bretonne"
    assert "Rueil-Malmaison (92500)" in profil.ville
    assert "ECE Paris" in profil.titre
    assert {"python", "sql", "java", "c"} <= set(profil.competences)
    assert "power bi" not in profil.competences


def test_score_lieu_respecte_la_politique() -> None:
    assert score_lieu("Paris") == 1.0
    assert score_lieu("Clichy, Hauts-de-Seine") == 1.0
    assert score_lieu("Lyon") == 0.6
    assert score_lieu("Bordeaux") == 0.2
    assert score_lieu("") == 0.5


def test_scoring_penalise_les_cdi_et_senior(profil) -> None:
    stage = Offre(
        id="jooble:1",
        source="jooble",
        source_id="1",
        titre="Alternance Data Analyst Python SQL",
        entreprise="Test",
        ville="Paris",
        contrat="Alternance",
        description="Python, SQL et tableaux de bord.",
    )
    cdi = Offre(
        id="jooble:2",
        source="jooble",
        source_id="2",
        titre="Senior Data Engineer Python SQL",
        entreprise="Test",
        ville="Paris",
        contrat="CDI",
        description="Python, SQL et encadrement.",
    )
    assert scorer_offre(stage, profil).score > scorer_offre(cdi, profil).score


def test_rechercher_offres_filtre_contrat_et_ville(contexte) -> None:
    resultat = rechercher_offres(
        contexte, "alternance data python", contrat="stage_ou_alternance", ville="Paris", limite=6
    )
    assert resultat["offres"]
    for offre in resultat["offres"]:
        assert offre["contrat"] in ("Stage", "Alternance")


def test_scorer_matching_produit_classement_et_comparaison(contexte) -> None:
    resultat = scorer_matching(contexte, ["O015", "O154"])
    assert len(resultat["classement"]) == 2
    assert "classement" in resultat["artefacts"]
    assert "comparaison" in resultat["artefacts"]
    assert resultat["classement"][0]["score"] >= resultat["classement"][1]["score"]


def test_lire_suivi_calcule_l_anciennete(contexte) -> None:
    resultat = lire_suivi(contexte)
    lignes = {ligne["offre_id"]: ligne for ligne in resultat["candidatures"]}
    assert resultat["date_reference"] == "2026-12-03"
    assert lignes["O015"]["jours_depuis_ajout"] == 15
    assert lignes["O084"]["jours_depuis_ajout"] == 9
    assert lignes["O053"]["jours_depuis_ajout"] == 7


def test_mettre_a_jour_suivi_met_a_jour_une_ligne(contexte) -> None:
    resultat = mettre_a_jour_suivi(contexte, "O015", "Postulé", "envoyée le 3/12")
    assert resultat["ok"] is True
    assert resultat["action"] == "mise à jour"

    lignes = {ligne["offre_id"]: ligne for ligne in lire_suivi(contexte)["candidatures"]}
    assert lignes["O015"]["statut"] == "Postulé"
    assert lignes["O015"]["notes"] == "envoyée le 3/12"


def test_adapter_cv_produit_docx_et_rapport_sans_invention(contexte) -> None:
    from pathlib import Path

    resultat = adapter_cv(contexte, "O084")
    assert resultat["artefacts"] == ["cv_adapte"]
    assert Path(resultat["docx"]).exists()
    assert Path(resultat["rapport_ats"]).exists()
    rapport = Path(resultat["rapport_ats"]).read_text(encoding="utf-8")
    assert "Absentes du CV — non ajoutées" in rapport
    assert "Aucun ajout" in rapport
