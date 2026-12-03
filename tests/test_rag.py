from __future__ import annotations

import json

import numpy as np

from src.rag.bm25 import BM25
from src.rag.corpus import construire_passages, decouper
from src.rag.dense import DenseIndex
from src.rag.fusion import fusion_rrf
from src.rag.tokenize import racine, tokeniser
from src.schemas import Offre, PassageDoc


def passage(pid: str, texte: str, doc_id: str = "O001") -> PassageDoc:
    return PassageDoc(
        id=pid,
        doc_id=doc_id,
        doc_type="offre",
        section="description",
        numero=1,
        texte=texte,
    )


def test_tokeniser_normalise_accents_et_pluriels() -> None:
    assert tokeniser("Les Offres d'alternance à Paris") == ["offre", "alternance", "pari"]
    assert racine("competences") == "competence"
    assert "le" not in tokeniser("le stage et l'alternance")


def test_bm25_classe_le_bon_document() -> None:
    passages = [
        passage("O001§1", "Data analyst Python SQL Power BI"),
        passage("O002§1", "Commercial vente terrain permis"),
        passage("O003§1", "Data engineer Spark Python cloud"),
    ]
    bm25 = BM25(passages)
    resultats = bm25.search("python sql", k=2)
    assert resultats[0][0] == 0


def test_rrf_favorise_les_documents_presents_dans_les_deux_listes() -> None:
    scores = fusion_rrf([[1, 2, 3], [1, 4, 5]], k=60)
    assert scores[1] > scores[2]
    assert scores[1] > scores[4]


def test_decoupage_respecte_la_taille() -> None:
    texte = "Phrase courte. " * 200
    morceaux = decouper(texte, max_chars=500, overlap=80)
    assert len(morceaux) > 1
    assert all(len(morceau) <= 500 for morceau in morceaux)


def test_construction_corpus_inclut_le_code_offre(tmp_path) -> None:
    offre = Offre(
        id="jooble:1",
        source="jooble",
        source_id="1",
        titre="Alternance Data Analyst",
        entreprise="ISCOD",
        ville="Paris",
        description="Python et SQL.",
    )
    fiches = tmp_path / "fiches"
    fiches.mkdir()
    (fiches / "F01_test.md").write_text("# Fiche test\n\n## Mission\nAnalyser.\n", encoding="utf-8")
    cv = tmp_path / "cv.md"
    cv.write_text("# CV\n\n## Langues\nFrançais, anglais.\n", encoding="utf-8")

    passages, docs = construire_passages([offre], fiches, cv)
    presentation = next(p for p in passages if p.id == "O001§1")
    assert "O001" in presentation.texte
    assert presentation.texte.startswith("Offre O001.")
    assert any(p.doc_type == "fiche" for p in passages)
    assert any(p.doc_type == "cv" for p in passages)
    assert len(docs) == 3


def test_index_dense_sauvegarde_et_recharge(tmp_path) -> None:
    passages = [passage("O001§1", "python"), passage("O002§1", "vente")]
    index = DenseIndex(["O001§1", "O002§1"], np.array([[1.0, 0.0], [0.0, 1.0]]), "test")
    dossier = tmp_path / "data" / "index"
    corpus = tmp_path / "data" / "corpus"
    corpus.mkdir(parents=True)
    (corpus / "passages.jsonl").write_text(
        "\n".join(json.dumps(p.model_dump()) for p in passages), encoding="utf-8"
    )
    index.save(dossier, passages)

    recharge = DenseIndex.load(dossier)
    hits = recharge.search(np.array([1.0, 0.0]), k=1)
    assert hits[0][0] == 0
    assert recharge.passage_ids == ["O001§1", "O002§1"]
