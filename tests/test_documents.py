from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from docx.shared import RGBColor

from src.documents import (
    TEMPLATE_CV_DEFAUT,
    TEMPLATE_LETTRE_DEFAUT,
    TEMPLATES_CV,
    TEMPLATES_LETTRE,
    BlocLettre,
    DocumentCV,
    DocumentLettre,
    ElementCV,
    ModuleCV,
    analyser_cv_markdown,
    analyser_lettre,
    appliquer_operations_cv,
    appliquer_operations_lettre,
    compter_mots_lettre,
    ecrire_document_cv,
    ecrire_document_lettre,
    lettre_vers_markdown,
    lire_document_cv,
    lire_document_lettre,
    normaliser_template_cv,
    normaliser_template_lettre,
    rendre_cv_docx,
    rendre_lettre_docx,
    reordonner_competences,
)

RACINE = Path(__file__).resolve().parents[1]
CHEMIN_CV = RACINE / "data" / "cv" / "cv.md"


def _texte_docx(chemin: Path) -> str:
    document = Document(str(chemin))
    return "\n".join(paragraphe.text for paragraphe in document.paragraphs)


# 1) Normalisation des templates


def test_normalisation_templates() -> None:
    assert TEMPLATES_CV == ("ats", "moderne", "compact")
    assert TEMPLATE_CV_DEFAUT == "ats"
    assert TEMPLATES_LETTRE == ("classique", "moderne", "compact")
    assert TEMPLATE_LETTRE_DEFAUT == "classique"
    assert normaliser_template_cv("  Moderne ") == "moderne"
    assert normaliser_template_cv("inconnu") == "ats"
    assert normaliser_template_cv(None) == "ats"
    assert normaliser_template_cv(42) == "ats"
    assert normaliser_template_lettre("COMPACT") == "compact"
    assert normaliser_template_lettre("") == "classique"
    assert normaliser_template_lettre(["moderne"]) == "classique"


# 2) CV


def test_analyser_cv_markdown_structure_et_ids_stables() -> None:
    markdown = CHEMIN_CV.read_text(encoding="utf-8")
    doc = analyser_cv_markdown(markdown)
    assert doc.titre.startswith("CV extrait")
    assert doc.coordonnees == ["22 ans"]
    ids = [module.id for module in doc.modules]
    assert ids == [
        "contacts",
        "formation-en-cours",
        "langues",
        "competences",
        "centres-d-interet",
        "diplomes-obtenus",
        "experiences-professionnelles",
    ]
    par_id = {module.id: module for module in doc.modules}
    assert par_id["formation-en-cours"].type == "formation"
    assert par_id["experiences-professionnelles"].type == "experiences"
    assert par_id["competences"].type == "competences"
    assert par_id["langues"].type == "langues"
    assert par_id["centres-d-interet"].type == "interets"
    assert par_id["diplomes-obtenus"].type == "certifications"
    assert par_id["contacts"].type == "contacts"
    assert all(module.visible for module in doc.modules)
    assert [module.ordre for module in doc.modules] == list(range(len(doc.modules)))
    assert par_id["contacts"].elements[0].id == "contacts-e1"
    assert par_id["contacts"].elements[0].titre == "MATHIS BRETONNE"
    # Déterminisme.
    assert analyser_cv_markdown(markdown) == doc


def test_analyser_cv_markdown_conserve_tout_le_contenu(tmp_path: Path) -> None:
    markdown = CHEMIN_CV.read_text(encoding="utf-8")
    doc = analyser_cv_markdown(markdown)
    lignes_source = [
        ligne.strip()
        for ligne in markdown.split("\n")
        if ligne.strip() and not ligne.strip().startswith("#")
    ]
    chemin = rendre_cv_docx(doc, "ats", tmp_path / "cv.docx")
    contenu = _texte_docx(chemin)
    for ligne in lignes_source:
        assert ligne in contenu, ligne


def test_analyser_cv_markdown_competences_decoupees_et_rendu_fidele(tmp_path: Path) -> None:
    markdown = "# CV\n\n## Compétences\n\nLangages : Python, C\n\n## Projets\n\nSite web\n"
    doc = analyser_cv_markdown(markdown)
    competences = doc.modules[0]
    assert competences.id == "competences"
    assert competences.elements[0].id == "competences-e1"
    assert competences.elements[0].titre == "Langages"
    assert competences.elements[0].description == "Python, C"
    assert doc.modules[1].type == "projets"
    chemin = rendre_cv_docx(doc, "ats", tmp_path / "cv.docx")
    contenu = _texte_docx(chemin)
    assert "Langages : Python, C" in contenu
    assert "Site web" in contenu


def test_cv_templates_distincts_et_valides(tmp_path: Path) -> None:
    doc = analyser_cv_markdown(CHEMIN_CV.read_text(encoding="utf-8"))
    doc.modules[0].visible = False  # Contacts masqué
    chemins = {
        tpl: rendre_cv_docx(doc, tpl, tmp_path / f"cv-{tpl}.docx") for tpl in TEMPLATES_CV
    }
    marges = {}
    tailles = {}
    for tpl, chemin in chemins.items():
        document = Document(str(chemin))
        section = document.sections[0]
        marges[tpl] = section.left_margin.cm
        tailles[tpl] = document.styles["Normal"].font.size.pt
        contenu = _texte_docx(chemin)
        assert "McGill University" in contenu
        assert "MATHIS BRETONNE" not in contenu
    assert marges["ats"] == pytest.approx(2.0, abs=0.01)
    assert marges["moderne"] == pytest.approx(2.0, abs=0.01)
    assert marges["compact"] == pytest.approx(1.2, abs=0.01)
    assert tailles["ats"] == pytest.approx(11)
    assert tailles["moderne"] == pytest.approx(10.5)
    assert tailles["compact"] == pytest.approx(9)

    moderne = Document(str(chemins["moderne"]))
    titres_moderne = [p for p in moderne.paragraphs if p.text == "Formation en cours"]
    assert titres_moderne
    run_moderne = titres_moderne[0].runs[0]
    assert run_moderne.font.color.rgb == RGBColor(0x1F, 0x4E, 0x79)
    assert titres_moderne[0]._p.pPr.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pBdr"
    ) is not None
    ats = Document(str(chemins["ats"]))
    titres_ats = [p for p in ats.paragraphs if p.text == "Formation en cours"]
    assert titres_ats
    p_pr_ats = titres_ats[0]._p.pPr
    assert p_pr_ats is None or p_pr_ats.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pBdr"
    ) is None
    assert titres_ats[0].runs[0].font.color.rgb == RGBColor(0, 0, 0)


def test_reordonner_competences() -> None:
    doc = DocumentCV(
        modules=[
            ModuleCV(
                id="competences",
                type="competences",
                titre="Compétences",
                ordre=0,
                elements=[
                    ElementCV(id="c-e1", titre="Langues", description="Anglais"),
                    ElementCV(id="c-e2", titre="Langages", description="Python, C"),
                    ElementCV(id="c-e3", titre="Web", description="HTML, SQL"),
                    ElementCV(id="c-e4", titre="Python avancé", description=""),
                ],
            )
        ]
    )
    copie = reordonner_competences(doc, ["PYTHON", "sql"])
    ids = [element.id for element in copie.modules[0].elements]
    assert ids == ["c-e2", "c-e3", "c-e4", "c-e1"]
    assert [element.id for element in doc.modules[0].elements] == ["c-e1", "c-e2", "c-e3", "c-e4"]
    assert len(copie.modules[0].elements) == len(doc.modules[0].elements)


def test_reordonner_competences_ignore_accents_et_inconnus() -> None:
    doc = DocumentCV(
        modules=[
            ModuleCV(
                id="competences",
                type="competences",
                titre="Compétences",
                ordre=0,
                elements=[
                    ElementCV(id="c-e1", titre="Base de données", description=""),
                    ElementCV(id="c-e2", titre="Réseaux", description=""),
                ],
            )
        ]
    )
    copie = reordonner_competences(doc, ["donnees"])
    assert [element.id for element in copie.modules[0].elements] == ["c-e1", "c-e2"]
    assert reordonner_competences(doc, []) == doc


def test_operations_cv() -> None:
    doc = DocumentCV(
        titre="CV",
        modules=[
            ModuleCV(
                id="experiences",
                type="experiences",
                titre="Expériences",
                ordre=0,
                elements=[ElementCV(id="experiences-e1", titre="Stage", description="Data")],
            ),
            ModuleCV(
                id="formation",
                type="formation",
                titre="Formation",
                ordre=1,
                elements=[ElementCV(id="formation-e1", titre="ECE")],
            ),
            ModuleCV(id="langues", type="langues", titre="Langues", ordre=2, elements=[]),
        ],
    )
    operations = [
        {"op": "desactiver_module", "module_id": "langues"},
        {"op": "activer_module", "module_id": "langues"},
        {"op": "reordonner_modules", "module_ids": ["formation", "experiences", "langues"]},
        {
            "op": "modifier_element",
            "module_id": "experiences",
            "element_id": "experiences-e1",
            "champs": {
                "titre": "Stage Data",
                "dates": "2025",
                "puces": ["Nettoyage", "Analyse"],
            },
        },
        {"op": "modifier_titre", "module_id": "experiences", "titre": "Expériences pro"},
        {"op": "modifier_titre", "titre": "CV Data Analyst"},
    ]
    copie, journal = appliquer_operations_cv(doc, operations)
    assert copie.titre == "CV Data Analyst"
    par_id = {module.id: module for module in copie.modules}
    assert par_id["experiences"].titre == "Expériences pro"
    assert par_id["formation"].ordre == 0
    assert par_id["experiences"].ordre == 1
    assert par_id["langues"].ordre == 2
    element = par_id["experiences"].elements[0]
    assert element.titre == "Stage Data"
    assert element.dates == "2025"
    assert element.puces == ["Nettoyage", "Analyse"]
    assert element.description == "Data"
    assert len(journal) == len(operations)
    assert all(isinstance(ligne, str) and ligne for ligne in journal)
    # Original intact.
    assert doc.titre == "CV"
    assert doc.modules[0].elements[0].titre == "Stage"
    assert doc.modules[0].elements[0].puces == []


def test_operations_cv_desactivation_effective() -> None:
    doc = analyser_cv_markdown(CHEMIN_CV.read_text(encoding="utf-8"))
    copie, _ = appliquer_operations_cv(
        doc, [{"op": "desactiver_module", "module_id": "langues"}]
    )
    assert all(module.visible for module in doc.modules)
    assert not next(m for m in copie.modules if m.id == "langues").visible


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "inconnue"},
        {"op": "activer_module", "module_id": "absent"},
        {"op": "desactiver_module"},
        {"op": "reordonner_modules", "module_ids": ["experiences"]},
        {"op": "reordonner_modules", "module_ids": ["experiences", "experiences", "langues"]},
        {
            "op": "modifier_element",
            "module_id": "experiences",
            "element_id": "absent",
            "champs": {"titre": "X"},
        },
        {
            "op": "modifier_element",
            "module_id": "experiences",
            "element_id": "experiences-e1",
            "champs": {"inconnu": "X"},
        },
        {
            "op": "modifier_element",
            "module_id": "experiences",
            "element_id": "experiences-e1",
            "champs": {"puces": "pas une liste"},
        },
        {
            "op": "modifier_element",
            "module_id": "experiences",
            "element_id": "experiences-e1",
            "champs": {"titre": 3},
        },
        {"op": "modifier_titre", "titre": 3},
        {"op": "modifier_titre", "module_id": "absent", "titre": "X"},
        {"op": "modifier_titre", "module_id": "", "titre": "X"},
    ],
)
def test_operations_cv_invalides_atomiques(operation: dict) -> None:
    doc = DocumentCV(
        titre="CV",
        modules=[
            ModuleCV(
                id="experiences",
                type="experiences",
                titre="Expériences",
                ordre=0,
                elements=[ElementCV(id="experiences-e1", titre="Stage")],
            ),
            ModuleCV(id="langues", type="langues", titre="Langues", ordre=1, elements=[]),
        ],
    )
    avant = doc.model_dump()
    lot = [{"op": "modifier_titre", "titre": "Modifié"}, operation]
    with pytest.raises(ValueError):
        appliquer_operations_cv(doc, lot)
    assert doc.model_dump() == avant


def test_operations_cv_validation_du_lot() -> None:
    doc = DocumentCV()
    with pytest.raises(ValueError):
        appliquer_operations_cv(doc, "pas une liste")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        appliquer_operations_cv(doc, ["pas un dict"])  # type: ignore[list-item]


def test_ecrire_lire_document_cv(tmp_path: Path) -> None:
    doc = analyser_cv_markdown(CHEMIN_CV.read_text(encoding="utf-8"))
    chemin = ecrire_document_cv(doc, tmp_path / "sous" / "cv.json")
    texte_json = chemin.read_text(encoding="utf-8")
    assert "MATHIS BRETONNE" in texte_json
    assert "\n  " in texte_json
    relu = lire_document_cv(chemin)
    assert relu == doc


# 3) Lettres


TEXTE_LETTRE = """# Lettre de motivation

Objet : Candidature au poste de Data Analyst

Madame, Monsieur,

Je vous écris pour candidater au poste de Data Analyst.

Fort de mon expérience en Python et SQL, je suis convaincu de pouvoir contribuer.

Je vous prie d'agréer mes salutations distinguées.

Cordialement,

## Sources

- Offre : Data Analyst
- CV : Expériences professionnelles
"""


def test_analyser_lettre_blocs_et_types() -> None:
    doc = analyser_lettre(TEXTE_LETTRE, "offre-1", "Data Analyst", "moderne")
    assert doc.offre_id == "offre-1"
    assert doc.titre_offre == "Data Analyst"
    assert doc.template == "moderne"
    assert doc.version == 1
    assert [bloc.id for bloc in doc.blocs] == [
        "B1",
        "B2",
        "B3",
        "B4",
        "B5",
        "B6",
        "B7",
    ]
    assert [bloc.type for bloc in doc.blocs] == [
        "objet",
        "introduction",
        "corps",
        "corps",
        "conclusion",
        "formule",
        "sources",
    ]
    assert doc.blocs[0].texte == "Objet : Candidature au poste de Data Analyst"
    assert doc.blocs[1].texte.startswith("Madame, Monsieur")
    assert "Je vous écris" in doc.blocs[2].texte
    assert "Fort de mon expérience" in doc.blocs[3].texte
    assert "salutations" in doc.blocs[4].texte
    assert "Cordialement" in doc.blocs[5].texte
    assert "Offre : Data Analyst" in doc.blocs[6].texte
    assert "CV : Expériences professionnelles" in doc.blocs[6].texte
    assert "# Lettre de motivation" not in " ".join(b.texte for b in doc.blocs)
    # Déterminisme des ids.
    assert analyser_lettre(TEXTE_LETTRE, "offre-1") == analyser_lettre(TEXTE_LETTRE, "offre-1")


def test_analyser_lettre_sources_variantes() -> None:
    texte = (
        "Objet : Stage\n\nMadame,\n\nCorps du texte.\n\n"
        "**Sources**\n\nSource un\n\nSource deux\n"
    )
    doc = analyser_lettre(texte, "o1")
    sources = [bloc for bloc in doc.blocs if bloc.type == "sources"]
    assert [bloc.texte for bloc in sources] == ["Source un", "Source deux"]
    assert "**Sources**" not in " ".join(bloc.texte for bloc in doc.blocs)

    texte2 = "Objet : Stage\n\nMadame,\n\nCorps.\n\nSources : Offre X\n"
    doc2 = analyser_lettre(texte2, "o2")
    assert doc2.blocs[-1].type == "sources"
    assert doc2.blocs[-1].texte == "Sources : Offre X"


def test_compter_mots_lettre_exclut_sources() -> None:
    doc = DocumentLettre(
        offre_id="o1",
        blocs=[
            BlocLettre(id="B1", type="objet", texte="Objet : Data Analyst"),
            BlocLettre(id="B2", type="corps", texte="Bonjour à tous, d'adaptation temps-plein 2026."),
            BlocLettre(id="B3", type="sources", texte="Source un deux trois quatre cinq"),
        ],
    )
    # Objet: 3 mots. Corps: Bonjour, à, tous, d'adaptation, temps-plein, 2026 = 6 mots.
    assert compter_mots_lettre(doc) == 9


def test_compter_mots_lettre_sur_lettre_parsee() -> None:
    doc = analyser_lettre(TEXTE_LETTRE, "offre-1")
    assert compter_mots_lettre(doc) == 41
    sans_sources = DocumentLettre(
        offre_id=doc.offre_id,
        blocs=[bloc for bloc in doc.blocs if bloc.type != "sources"],
    )
    avec_sources = DocumentLettre(
        offre_id=doc.offre_id,
        blocs=[*sans_sources.blocs, BlocLettre(id="B99", type="sources", texte="un deux")],
    )
    assert compter_mots_lettre(avec_sources) == compter_mots_lettre(sans_sources)


def test_lettre_vers_markdown() -> None:
    doc = analyser_lettre("Objet : Stage\n\nMadame,\n\nCorps.\n", "offre-42", "Stage Data")
    markdown = lettre_vers_markdown(doc)
    assert markdown.startswith("# Lettre - offre-42 - Stage Data\n\n")
    assert markdown.endswith("\n")
    assert "<!-- bloc B1 objet -->\nObjet : Stage" in markdown
    assert "Objet : Stage\n\n<!-- bloc B2 introduction -->\nMadame," in markdown
    assert "<!-- bloc B3 corps -->\nCorps." in markdown
    assert analyser_lettre(markdown, "offre-42", "Stage Data") == doc


def test_lettre_markdown_aller_retour_stable() -> None:
    doc = DocumentLettre(
        offre_id="offre-7",
        titre_offre="Data Analyst",
        template="moderne",
        blocs=[
            BlocLettre(id="B1", type="objet", texte="Objet : Data Analyst"),
            BlocLettre(id="B3", type="introduction", texte="Madame, Monsieur,"),
            BlocLettre(
                id="B4",
                type="corps",
                texte="Premier paragraphe.\n\nSecond paragraphe du même bloc.",
            ),
            BlocLettre(id="B6", type="conclusion", texte="Merci pour votre attention."),
            BlocLettre(id="B9", type="formule", texte="Cordialement,"),
            BlocLettre(
                id="B12",
                type="sources",
                texte="- Offre : Data Analyst\n- CV : Projets",
            ),
        ],
    )
    markdown = lettre_vers_markdown(doc)
    assert "<!-- bloc B4 corps -->" in markdown
    assert "Premier paragraphe.\n\nSecond paragraphe du même bloc." in markdown
    relu = analyser_lettre(markdown, "offre-7", "Data Analyst", "moderne")
    assert relu == doc
    assert compter_mots_lettre(relu) == compter_mots_lettre(doc)
    assert relu.blocs[-1].texte == "- Offre : Data Analyst\n- CV : Projets"


def test_lettre_markdown_aller_retour_apres_operations() -> None:
    doc = _lettre_exemple()
    copie, _ = appliquer_operations_lettre(
        doc,
        [
            {
                "op": "inserer_bloc",
                "texte": "Ajout\n\nsur deux paragraphes.",
                "apres_bloc_id": "B2",
            },
            {"op": "supprimer_bloc", "bloc_id": "B3"},
        ],
    )
    relu = analyser_lettre(lettre_vers_markdown(copie), "offre-1", "Data Analyst")
    assert relu == copie
    assert [bloc.id for bloc in relu.blocs] == ["B1", "B2", "B8", "B4", "B5", "B6", "B7"]


def test_analyser_lettre_sources_titre_h1_exclu_du_comptage() -> None:
    texte = (
        "# Lettre de motivation\n\n"
        "Objet : Stage\n\n"
        "Madame,\n\n"
        "Corps de la lettre.\n\n"
        "# Sources\n\n"
        "- Offre : Stage Data\n"
    )
    doc = analyser_lettre(texte, "o1")
    assert doc.blocs[-1].type == "sources"
    assert doc.blocs[-1].texte == "- Offre : Stage Data"
    assert all(
        "Offre" not in bloc.texte for bloc in doc.blocs if bloc.type != "sources"
    )
    assert compter_mots_lettre(doc) == 7


def test_analyser_lettre_faux_positif_sources_reste_corps() -> None:
    texte = "Objet : Stage\n\nSources publiques disponibles.\n\nCorps de la lettre.\n"
    doc = analyser_lettre(texte, "o1")
    assert all(bloc.type != "sources" for bloc in doc.blocs)
    assert doc.blocs[1].type == "corps"
    assert doc.blocs[1].texte == "Sources publiques disponibles."
    assert doc.blocs[2].type == "corps"
    assert compter_mots_lettre(doc) == 9


def test_operations_ids_vides_rejetes_et_none_accepte() -> None:
    doc = DocumentCV(titre="CV", modules=[])
    copie, _ = appliquer_operations_cv(
        doc, [{"op": "modifier_titre", "module_id": None, "titre": "Nouveau"}]
    )
    assert copie.titre == "Nouveau"
    with pytest.raises(ValueError):
        appliquer_operations_cv(
            doc, [{"op": "modifier_titre", "module_id": "", "titre": "X"}]
        )
    lettre = DocumentLettre(
        offre_id="o1", blocs=[BlocLettre(id="B1", type="corps", texte="Seul")]
    )
    copie_lettre, _ = appliquer_operations_lettre(
        lettre,
        [{"op": "inserer_bloc", "texte": "Ajout", "apres_bloc_id": None}],
    )
    assert [bloc.id for bloc in copie_lettre.blocs] == ["B1", "B2"]
    with pytest.raises(ValueError):
        appliquer_operations_lettre(
            lettre,
            [{"op": "inserer_bloc", "texte": "Ajout", "apres_bloc_id": ""}],
        )


def _lettre_exemple() -> DocumentLettre:
    return DocumentLettre(
        offre_id="offre-1",
        titre_offre="Data Analyst",
        blocs=[
            BlocLettre(id="B1", type="objet", texte="Objet : Data Analyst"),
            BlocLettre(id="B2", type="introduction", texte="Madame, Monsieur,"),
            BlocLettre(id="B3", type="corps", texte="Je maîtrise Python."),
            BlocLettre(id="B4", type="corps", texte="Je maîtrise aussi SQL."),
            BlocLettre(id="B5", type="conclusion", texte="Merci pour votre attention."),
            BlocLettre(id="B6", type="formule", texte="Cordialement,"),
            BlocLettre(id="B7", type="sources", texte="Sources : Offre"),
        ],
    )


def test_operations_lettre() -> None:
    doc = _lettre_exemple()
    operations = [
        {"op": "remplacer_texte", "bloc_id": "B3", "ancien": "Python", "nouveau": "Python et R"},
        {"op": "reecrire_bloc", "bloc_id": "B4", "texte": "Je pratique SQL au quotidien."},
        {
            "op": "inserer_bloc",
            "texte": "Nouveau paragraphe.",
            "type": "corps",
            "apres_bloc_id": "B2",
        },
        {"op": "inserer_bloc", "texte": "Ajout final."},
        {"op": "deplacer_bloc", "bloc_id": "B5", "position": 3},
        {"op": "supprimer_bloc", "bloc_id": "B1"},
    ]
    copie, journal = appliquer_operations_lettre(doc, operations)
    assert [bloc.id for bloc in copie.blocs] == ["B2", "B8", "B5", "B3", "B4", "B6", "B7", "B9"]
    par_id = {bloc.id: bloc for bloc in copie.blocs}
    assert par_id["B3"].texte == "Je maîtrise Python et R."
    assert par_id["B4"].texte == "Je pratique SQL au quotidien."
    assert par_id["B8"].type == "corps"
    assert par_id["B8"].texte == "Nouveau paragraphe."
    assert par_id["B9"].type == "corps"
    assert par_id["B9"].texte == "Ajout final."
    assert len(journal) == len(operations)
    assert "B1" not in par_id
    # Original intact.
    assert [bloc.id for bloc in doc.blocs] == ["B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    assert doc.blocs[2].texte == "Je maîtrise Python."


def test_operations_lettre_inserer_id_stable_sans_renumeroter() -> None:
    doc = DocumentLettre(
        offre_id="o1",
        blocs=[
            BlocLettre(id="B1", type="objet", texte="Objet"),
            BlocLettre(id="B3", type="corps", texte="Corps"),
        ],
    )
    copie, _ = appliquer_operations_lettre(doc, [{"op": "inserer_bloc", "texte": "Ajout"}])
    assert [bloc.id for bloc in copie.blocs] == ["B1", "B3", "B4"]
    copie2, _ = appliquer_operations_lettre(
        doc,
        [{"op": "inserer_bloc", "texte": "Ajout", "type": "conclusion", "apres_bloc_id": "B1"}],
    )
    assert [bloc.id for bloc in copie2.blocs] == ["B1", "B4", "B3"]
    assert copie2.blocs[1].type == "conclusion"


def test_operations_lettre_supprimer_dernier_bloc_refuse() -> None:
    doc = DocumentLettre(
        offre_id="o1", blocs=[BlocLettre(id="B1", type="corps", texte="Seul bloc")]
    )
    with pytest.raises(ValueError):
        appliquer_operations_lettre(doc, [{"op": "supprimer_bloc", "bloc_id": "B1"}])
    assert len(doc.blocs) == 1


@pytest.mark.parametrize(
    "operation",
    [
        {"op": "inconnue"},
        {"op": "remplacer_texte", "bloc_id": "B3", "ancien": "absent", "nouveau": "x"},
        {"op": "remplacer_texte", "bloc_id": "B3", "ancien": "maîtrise", "nouveau": "x"},
        {"op": "remplacer_texte", "bloc_id": "B3", "ancien": "", "nouveau": "x"},
        {"op": "remplacer_texte", "bloc_id": "B3", "ancien": "Python", "nouveau": 3},
        {"op": "remplacer_texte", "bloc_id": "B99", "ancien": "Python", "nouveau": "x"},
        {"op": "reecrire_bloc", "bloc_id": "B3", "texte": None},
        {"op": "inserer_bloc", "texte": "x", "type": "invalide"},
        {"op": "inserer_bloc", "texte": "x", "apres_bloc_id": "B99"},
        {"op": "inserer_bloc", "texte": "x", "apres_bloc_id": ""},
        {"op": "inserer_bloc"},
        {"op": "supprimer_bloc", "bloc_id": "B99"},
        {"op": "deplacer_bloc", "bloc_id": "B3", "position": 99},
        {"op": "deplacer_bloc", "bloc_id": "B3", "position": -1},
        {"op": "deplacer_bloc", "bloc_id": "B3", "position": "1"},
        {"op": "deplacer_bloc", "bloc_id": "B3", "position": True},
        {"op": "deplacer_bloc", "bloc_id": "B99", "position": 0},
    ],
)
def test_operations_lettre_invalides_atomiques(operation: dict) -> None:
    doc = _lettre_exemple()
    avant = doc.model_dump()
    lot = [{"op": "reecrire_bloc", "bloc_id": "B3", "texte": "Modifié"}, operation]
    with pytest.raises(ValueError):
        appliquer_operations_lettre(doc, lot)
    assert doc.model_dump() == avant


def test_operations_lettre_ambiguite_message() -> None:
    doc = DocumentLettre(
        offre_id="o1",
        blocs=[BlocLettre(id="B1", type="corps", texte="foo foo bar")],
    )
    with pytest.raises(ValueError, match="2 occurrences"):
        appliquer_operations_lettre(
            doc, [{"op": "remplacer_texte", "bloc_id": "B1", "ancien": "foo", "nouveau": "x"}]
        )
    with pytest.raises(ValueError, match="introuvable"):
        appliquer_operations_lettre(
            doc, [{"op": "remplacer_texte", "bloc_id": "B1", "ancien": "zzz", "nouveau": "x"}]
        )


def test_lettre_templates_distincts_et_valides(tmp_path: Path) -> None:
    doc = analyser_lettre(TEXTE_LETTRE, "offre-1", "Data Analyst")
    chemins = {
        tpl: rendre_lettre_docx(doc, tpl, tmp_path / f"lettre-{tpl}.docx")
        for tpl in TEMPLATES_LETTRE
    }
    marges: dict[str, float] = {}
    tailles: dict[str, float] = {}
    polices: dict[str, str] = {}
    for tpl, chemin in chemins.items():
        document = Document(str(chemin))
        marges[tpl] = document.sections[0].left_margin.cm
        tailles[tpl] = document.styles["Normal"].font.size.pt
        polices[tpl] = document.styles["Normal"].font.name
        contenu = _texte_docx(chemin)
        assert "Candidature au poste de Data Analyst" in contenu
        assert "Je vous écris pour candidater au poste de Data Analyst." in contenu
        assert "Offre : Data Analyst" in contenu
        assert "CV : Expériences professionnelles" in contenu
    assert marges["classique"] == pytest.approx(2.5, abs=0.01)
    assert marges["moderne"] == pytest.approx(2.0, abs=0.01)
    assert marges["compact"] == pytest.approx(1.2, abs=0.01)
    assert tailles["classique"] == pytest.approx(11)
    assert tailles["moderne"] == pytest.approx(10.5)
    assert tailles["compact"] == pytest.approx(9.5)
    assert polices["classique"] == "Georgia"
    assert polices["moderne"] == "Calibri"
    assert polices["compact"] == "Calibri"

    # Le bloc sources est en italique, gris, plus petit dans le rendu classique.
    classique = Document(str(chemins["classique"]))
    paragraphe_sources = next(
        p for p in classique.paragraphs if "Offre : Data Analyst" in p.text and "CV" in p.text
    )
    run_sources = paragraphe_sources.runs[0]
    assert run_sources.italic is True
    assert run_sources.font.size.pt < tailles["classique"]
    assert run_sources.font.color.rgb == RGBColor(0x59, 0x59, 0x59)

    # Le template moderne colore l'entête en bleu.
    moderne = Document(str(chemins["moderne"]))
    entete = next(p for p in moderne.paragraphs if p.text == "Data Analyst")
    assert entete.runs[0].font.color.rgb == RGBColor(0x1F, 0x4E, 0x79)


def test_ecrire_lire_document_lettre(tmp_path: Path) -> None:
    doc = analyser_lettre(TEXTE_LETTRE, "offre-1", "Data Analyst", "compact")
    chemin = ecrire_document_lettre(doc, tmp_path / "sous" / "lettre.json")
    texte_json = chemin.read_text(encoding="utf-8")
    assert "Candidature au poste de Data Analyst" in texte_json
    relu = lire_document_lettre(chemin)
    assert relu == doc
