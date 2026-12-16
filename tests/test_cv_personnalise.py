from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from docx import Document

from src.agent.tools import ContexteAgent, adapter_cv, rediger_lettre
from src.config import ROOT
from src.cv import normaliser_cv_markdown, passages_cv
from src.matching import charger_profil_cv, charger_profil_texte
from src.rag.bm25 import BM25
from src.rag.corpus import charger_corpus, charger_snapshot
from src.rag.dense import DenseIndex
from src.rag.retriever import HybridRetriever
from src.schemas import PassageDoc

CV_PROJET = ROOT / "data" / "cv" / "cv.md"
SNAPSHOT = ROOT / "data" / "snapshot" / "offers_2026-12-03.json"
CV_CUSTOM = """# CV — Camille Martin

## Contacts

CAMILLE MARTIN
Data Analyst Junior

## Compétences

Python, SQL, Docker, Spark

## Expériences professionnelles

Stage data chez Acme, 2025
"""
CV_AUTRE = """NOAH PETIT
Data Engineer
Compétences : Python, AWS
"""

VOCAB = ["python", "sql", "docker", "spark", "vente", "data", "mathis", "camille", "excel"]


def _vecteur(texte: str) -> np.ndarray:
    minuscule = texte.lower()
    return np.array([1.0 if mot in minuscule else 0.0 for mot in VOCAB], dtype=np.float32)


class FauxClientEmbed:
    def __init__(self) -> None:
        self.appels: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.appels.append(list(texts))
        return [_vecteur(texte).tolist() for texte in texts]


class FauxClientChat:
    def __init__(self, reponse: str) -> None:
        self.reponse = reponse
        self.appels: list[list[dict[str, str]]] = []

    def chat(self, messages: list[dict[str, str]], **kwargs: object) -> SimpleNamespace:
        self.appels.append(messages)
        return SimpleNamespace(text=self.reponse, finish_reason="stop")


def _passage(pid: str, doc_type: str, doc_id: str, texte: str) -> PassageDoc:
    return PassageDoc(
        id=pid,
        doc_id=doc_id,
        doc_type=doc_type,
        section="test",
        numero=1,
        texte=texte,
    )


@pytest.fixture(scope="module")
def base():
    passages, docs = charger_corpus(ROOT / "data" / "corpus")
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
    return passages, offres_par_code


def test_passages_cv_identiques_au_corpus_projet() -> None:
    passages_corpus, _ = charger_corpus(ROOT / "data" / "corpus")
    attendus = [p for p in passages_corpus if p.doc_type == "cv"]
    obtenus = passages_cv(CV_PROJET.read_text(encoding="utf-8"))
    assert obtenus == attendus
    assert obtenus


def test_charger_profil_texte_identique_au_projet() -> None:
    texte = CV_PROJET.read_text(encoding="utf-8")
    assert charger_profil_texte(texte) == charger_profil_cv(CV_PROJET)
    profil = charger_profil_texte(texte)
    assert profil.nom == "Mathis Bretonne"
    assert {"python", "sql", "java", "c"} <= set(profil.competences)


def test_normaliser_cv_markdown_conserve_les_titres_existants() -> None:
    texte = "# CV\r\n\r\n## Langues\r\nFrançais\r\n"
    normalise = normaliser_cv_markdown(texte)
    assert "\r" not in normalise
    assert normalise.startswith("# CV\n\n## Langues")


def test_cv_brut_sans_titres_markdown() -> None:
    brut = "JEAN DUPONT\nData Analyst\nCompétences : Python, SQL, Docker, Spark"
    markdown = normaliser_cv_markdown(brut)
    assert markdown.startswith("# CV")
    assert "## CV" in markdown

    passages = passages_cv(markdown)
    assert len(passages) == 1
    assert passages[0].id == "CV§1"
    assert passages[0].texte.strip()
    assert "JEAN DUPONT" in passages[0].texte

    profil = charger_profil_texte(markdown)
    assert profil.nom
    assert {"python", "sql", "docker", "spark"} <= set(profil.competences)


def test_contexte_agent_cv_personnalise_et_defaut(tmp_path, base) -> None:
    passages_base, offres = base
    profil_projet = charger_profil_cv(CV_PROJET)
    ctx = ContexteAgent(
        offres=offres,
        passages=passages_base,
        profil=profil_projet,
        cv_markdown=CV_CUSTOM,
        suivi_path=tmp_path / "suivi.xlsx",
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
    )
    assert ctx.cv_markdown is not None
    assert "## Compétences" in ctx.cv_markdown
    assert ctx.profil.nom == "Camille Martin"
    assert {"python", "sql", "docker", "spark"} <= set(ctx.profil.competences)

    non_cv_base = [p for p in passages_base if p.doc_type != "cv"]
    non_cv_ctx = [p for p in ctx.passages if p.doc_type != "cv"]
    assert non_cv_ctx == non_cv_base
    cv_ctx = [p for p in ctx.passages if p.doc_type == "cv"]
    assert cv_ctx
    assert all(p.id.startswith("CV§") for p in cv_ctx)
    assert all("Mathis Bretonne" not in p.texte for p in cv_ctx)
    assert all("McGill" not in p.texte for p in cv_ctx)
    assert any("camille martin" in p.texte.lower() for p in cv_ctx)

    resultat = adapter_cv(ctx, "O084")
    docx_path = Path(resultat["docx"])
    assert docx_path.exists()
    texte_docx = "\n".join(p.text for p in Document(docx_path).paragraphs)
    assert "Camille Martin - CV adapté" in texte_docx
    assert "Mathis Bretonne" not in texte_docx
    rapport = Path(resultat["rapport_ats"]).read_text(encoding="utf-8")
    assert "Absentes du CV (non ajoutées)" in rapport
    assert "Aucun ajout" in rapport
    assert "CV utilisé pour la conversation (CV importé)" in rapport
    for competence in resultat["competences_absentes"]:
        assert competence in rapport

    ctx_defaut = ContexteAgent(
        offres=offres,
        passages=passages_base,
        profil=profil_projet,
        suivi_path=tmp_path / "suivi_defaut.xlsx",
        sortie_dir=tmp_path / "out_defaut",
        date_reference=date(2026, 12, 3),
    )
    assert ctx_defaut.cv_markdown is None
    assert ctx_defaut.profil == profil_projet
    assert ctx_defaut.passages == passages_base
    resultat_defaut = adapter_cv(ctx_defaut, "O084")
    texte_defaut = "\n".join(
        p.text for p in Document(resultat_defaut["docx"]).paragraphs
    )
    assert "Mathis Bretonne - CV adapté" in texte_defaut
    assert "Camille Martin" not in texte_defaut
    rapport_defaut = Path(resultat_defaut["rapport_ats"]).read_text(encoding="utf-8")
    assert "data/cv/cv.md" in rapport_defaut


def test_rediger_lettre_avec_cv_personnalise(tmp_path, base) -> None:
    passages_base, offres = base
    client = FauxClientChat(
        "Madame, Monsieur, lettre factice [O084§1] et [CV§1]."
    )
    ctx = ContexteAgent(
        offres=offres,
        passages=passages_base,
        profil=charger_profil_cv(CV_PROJET),
        client=client,
        cv_markdown=CV_CUSTOM,
        sortie_dir=tmp_path / "sortie",
        suivi_path=tmp_path / "suivi.xlsx",
    )
    resultat = rediger_lettre(ctx, "O084")
    assert "erreur" not in resultat
    assert client.appels
    prompt = "\n".join(message["content"] for message in client.appels[0])
    assert "CAMILLE MARTIN" in prompt
    assert "Docker" in prompt
    assert "Mathis Bretonne" not in prompt
    assert "MATHIS BRETONNE" not in prompt
    assert "McGill" not in prompt
    assert "mathis.bretonne@gmail.com" not in prompt
    assert "O084§1" in resultat["citations"]
    assert "CV§1" in resultat["citations"]
    assert not resultat["citations_inconnues"]
    chemin = Path(resultat["chemin"])
    assert chemin.exists()
    assert chemin.is_relative_to(ctx.sortie_dir)


def test_retriever_avec_cv_personnalise_et_defaut() -> None:
    passages_base = [
        _passage("O001§1", "offre", "O001", "Offre data analyst python sql à Paris"),
        _passage("F01§1", "fiche", "F01", "Fiche métier data engineer python docker"),
        _passage("CV§1", "cv", "CV", "CV Mathis Bretonne data python McGill"),
    ]
    client = FauxClientEmbed()
    dense = DenseIndex(
        [p.id for p in passages_base],
        np.vstack([_vecteur(p.texte) for p in passages_base]),
        "test",
    )
    retriever = HybridRetriever.avec_cv(passages_base, dense, client, CV_CUSTOM)
    assert [p.doc_type for p in retriever.passages] == [
        "offre",
        "fiche",
        "cv",
        "cv",
        "cv",
    ]
    assert all("Mathis" not in p.texte for p in retriever.passages)
    assert all("McGill" not in p.texte for p in retriever.passages)

    resultats = retriever.search("camille docker", k=5)
    assert any(
        r.passage.doc_type == "cv" and "camille" in r.passage.texte.lower()
        for r in resultats
    )
    assert any(r.passage.id.startswith("CV§") for r in resultats)

    resultats_ancien = retriever.search("mathis bretonne mcgill", k=5)
    assert all("Mathis" not in r.passage.texte for r in resultats_ancien)
    assert all("McGill" not in r.passage.texte for r in resultats_ancien)

    appels_cv = [appel for appel in client.appels if len(appel) > 1]
    assert len(appels_cv) == 1

    client_defaut = FauxClientEmbed()
    retriever_defaut = HybridRetriever(
        passages_base, BM25(passages_base), dense, client_defaut
    )
    resultats_defaut = retriever_defaut.search("python data", k=3)
    assert any(r.passage.id == "CV§1" for r in resultats_defaut)

    with pytest.raises(ValueError, match="Ordre des passages incohérent"):
        HybridRetriever(
            passages_base,
            BM25(passages_base),
            DenseIndex(["X"], np.array([[1.0, 0.0]], dtype=np.float32), "test"),
            client_defaut,
        )


def test_isolation_deux_contextes_cv_personnalises(tmp_path, base) -> None:
    passages_base, offres = base
    offres_o84 = {"O084": offres["O084"]}
    profil_projet = charger_profil_cv(CV_PROJET)
    nb_cv_avant = sum(1 for p in passages_base if p.doc_type == "cv")

    ctx_a = ContexteAgent(
        offres=offres_o84,
        passages=passages_base,
        profil=profil_projet,
        cv_markdown=CV_CUSTOM,
        sortie_dir=tmp_path / "a",
        suivi_path=tmp_path / "a" / "suivi.xlsx",
    )
    ctx_b = ContexteAgent(
        offres=offres_o84,
        passages=passages_base,
        profil=profil_projet,
        cv_markdown=CV_AUTRE,
        sortie_dir=tmp_path / "b",
        suivi_path=tmp_path / "b" / "suivi.xlsx",
    )
    assert sum(1 for p in passages_base if p.doc_type == "cv") == nb_cv_avant
    assert "docker" in ctx_a.profil.competences
    assert "docker" not in ctx_b.profil.competences
    assert "aws" in ctx_b.profil.competences
    assert ctx_b.profil.nom == "Noah Petit"
    assert any(
        "camille martin" in p.texte.lower()
        for p in ctx_a.passages
        if p.doc_type == "cv"
    )
    assert any("NOAH PETIT" in p.texte for p in ctx_b.passages if p.doc_type == "cv")
    assert not any("NOAH PETIT" in p.texte for p in ctx_a.passages)

    res_a = adapter_cv(ctx_a, "O084")
    res_b = adapter_cv(ctx_b, "O084")
    assert Path(res_a["docx"]).parent == tmp_path / "a" / "cv"
    assert Path(res_b["docx"]).parent == tmp_path / "b" / "cv"
    texte_a = "\n".join(p.text for p in Document(res_a["docx"]).paragraphs)
    texte_b = "\n".join(p.text for p in Document(res_b["docx"]).paragraphs)
    assert "Camille Martin" in texte_a
    assert "Camille Martin" not in texte_b
    assert "Noah Petit" in texte_b
    assert "Noah Petit" not in texte_a
