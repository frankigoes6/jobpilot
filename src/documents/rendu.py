from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from src.documents.modeles import (
    DocumentCV,
    DocumentLettre,
    ElementCV,
    normaliser_template_cv,
    normaliser_template_lettre,
)

NOIR = RGBColor(0x00, 0x00, 0x00)
GRIS = RGBColor(0x59, 0x59, 0x59)
BLEU = RGBColor(0x1F, 0x4E, 0x79)

_STYLES_CV: dict[str, dict[str, Any]] = {
    "ats": {
        "police": "Calibri",
        "taille": 11,
        "marge": 2.0,
        "interligne": 1.0,
        "espace_apres": 3,
        "accent": NOIR,
        "taille_entete": 15,
        "taille_titre": 12,
        "filet": False,
    },
    "moderne": {
        "police": "Calibri",
        "taille": 10.5,
        "marge": 2.0,
        "interligne": 1.08,
        "espace_apres": 4,
        "accent": BLEU,
        "taille_entete": 22,
        "taille_titre": 14,
        "filet": True,
    },
    "compact": {
        "police": "Calibri",
        "taille": 9,
        "marge": 1.2,
        "interligne": 1.0,
        "espace_apres": 0,
        "accent": NOIR,
        "taille_entete": 12,
        "taille_titre": 11,
        "filet": False,
    },
}

_STYLES_LETTRE: dict[str, dict[str, Any]] = {
    "classique": {
        "police": "Georgia",
        "taille": 11,
        "marge": 2.5,
        "interligne": 1.15,
        "espace_apres": 8,
        "accent": NOIR,
        "taille_entete": 13,
    },
    "moderne": {
        "police": "Calibri",
        "taille": 10.5,
        "marge": 2.0,
        "interligne": 1.15,
        "espace_apres": 8,
        "accent": BLEU,
        "taille_entete": 18,
    },
    "compact": {
        "police": "Calibri",
        "taille": 9.5,
        "marge": 1.2,
        "interligne": 1.0,
        "espace_apres": 2,
        "accent": NOIR,
        "taille_entete": 11,
    },
}


def _nouveau_document(
    police: str, taille: float, marge_cm: float, interligne: float, espace_apres: float
) -> Any:
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(marge_cm)
    section.bottom_margin = Cm(marge_cm)
    section.left_margin = Cm(marge_cm)
    section.right_margin = Cm(marge_cm)
    style = document.styles["Normal"]
    style.font.name = police
    style.font.size = Pt(taille)
    style.font.color.rgb = NOIR
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), police)
    rfonts.set(qn("w:hAnsi"), police)
    rfonts.set(qn("w:eastAsia"), police)
    format_p = style.paragraph_format
    format_p.line_spacing = interligne
    format_p.space_after = Pt(espace_apres)
    format_p.space_before = Pt(0)
    return document


def _filet_bas(paragraphe: Any, couleur_hex: str, taille: int = 6) -> None:
    p_pr = paragraphe._p.get_or_add_pPr()
    bordures = OxmlElement("w:pBdr")
    bas = OxmlElement("w:bottom")
    bas.set(qn("w:val"), "single")
    bas.set(qn("w:sz"), str(taille))
    bas.set(qn("w:space"), "1")
    bas.set(qn("w:color"), couleur_hex)
    bordures.append(bas)
    p_pr.append(bordures)


def _ajouter_paragraphe(
    document: Any,
    texte: str,
    *,
    taille: float | None = None,
    gras: bool = False,
    italique: bool = False,
    couleur: RGBColor | None = None,
    alignement: Any = None,
    style: str | None = None,
) -> Any:
    paragraphe = document.add_paragraph(style=style)
    if alignement is not None:
        paragraphe.alignment = alignement
    run = paragraphe.add_run(texte)
    run.bold = gras
    run.italic = italique
    if taille is not None:
        run.font.size = Pt(taille)
    if couleur is not None:
        run.font.color.rgb = couleur
    return paragraphe


def _rendre_element_cv(document: Any, element: ElementCV, cfg: dict[str, Any]) -> None:
    accent: RGBColor = cfg["accent"]
    if element.titre and element.description:
        paragraphe = document.add_paragraph()
        run = paragraphe.add_run(element.titre)
        run.bold = True
        if accent != NOIR:
            run.font.color.rgb = accent
        paragraphe.add_run(f" : {element.description}")
    elif element.titre:
        paragraphe = document.add_paragraph()
        run = paragraphe.add_run(element.titre)
        run.bold = accent != NOIR
    elif element.description:
        document.add_paragraph(element.description)

    extras = [
        valeur
        for valeur in (
            element.sous_titre,
            element.organisation,
            element.lieu,
            element.dates,
        )
        if valeur
    ]
    if extras:
        _ajouter_paragraphe(document, " | ".join(extras), italique=True, couleur=GRIS)
    for puce in element.puces:
        paragraphe = document.add_paragraph(style="List Bullet")
        paragraphe.add_run(puce)


def rendre_cv_docx(doc: DocumentCV, template: str, chemin: Path) -> Path:
    """Rend un CV structuré en DOCX selon le template demandé."""
    nom_template = normaliser_template_cv(template)
    cfg = _STYLES_CV[nom_template]
    document = _nouveau_document(
        cfg["police"],
        cfg["taille"],
        cfg["marge"],
        cfg["interligne"],
        cfg["espace_apres"],
    )
    accent: RGBColor = cfg["accent"]

    if doc.nom:
        _ajouter_paragraphe(
            document,
            doc.nom,
            taille=cfg["taille_entete"],
            gras=True,
            couleur=accent,
        )
    if doc.titre:
        if nom_template == "moderne":
            taille_titre = 15 if doc.nom else cfg["taille_entete"]
        else:
            taille_titre = cfg["taille_titre"]
        _ajouter_paragraphe(
            document,
            doc.titre,
            taille=taille_titre,
            gras=nom_template != "compact",
            couleur=accent if nom_template == "moderne" else NOIR,
        )
    if doc.coordonnees:
        _ajouter_paragraphe(
            document,
            " | ".join(doc.coordonnees),
            taille=None if nom_template != "compact" else 8.5,
            couleur=GRIS if nom_template != "ats" else NOIR,
        )

    modules_visibles = sorted(
        (module for module in doc.modules if module.visible), key=lambda module: module.ordre
    )
    for module in modules_visibles:
        entete = _ajouter_paragraphe(
            document,
            module.titre,
            taille=cfg["taille_titre"],
            gras=True,
            couleur=accent,
        )
        if cfg["filet"]:
            _filet_bas(entete, "1F4E79")
        for element in module.elements:
            _rendre_element_cv(document, element, cfg)

    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(chemin))
    return chemin


def _rendre_bloc_lettre(document: Any, bloc: Any, cfg: dict[str, Any], template: str) -> None:
    accent: RGBColor = cfg["accent"]
    taille = cfg["taille"]
    paragraphe = document.add_paragraph()
    if bloc.type == "objet":
        paragraphe.add_run(bloc.texte).bold = True
        if template == "moderne":
            paragraphe.runs[-1].font.color.rgb = accent
            paragraphe.runs[-1].font.size = Pt(taille + 1)
    elif bloc.type == "formule" and template == "classique":
        paragraphe.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        paragraphe.add_run(bloc.texte)
    elif bloc.type == "sources":
        run = paragraphe.add_run(bloc.texte)
        run.italic = True
        run.font.size = Pt(max(7.5, taille - 1.5))
        run.font.color.rgb = GRIS
    else:
        lignes = bloc.texte.split("\n")
        for index, ligne in enumerate(lignes):
            if index:
                paragraphe.add_run().add_break()
            paragraphe.add_run(ligne)


def rendre_lettre_docx(doc: DocumentLettre, template: str, chemin: Path) -> Path:
    """Rend une lettre structurée en DOCX selon le template demandé."""
    nom_template = normaliser_template_lettre(template)
    cfg = _STYLES_LETTRE[nom_template]
    document = _nouveau_document(
        cfg["police"],
        cfg["taille"],
        cfg["marge"],
        cfg["interligne"],
        cfg["espace_apres"],
    )
    accent: RGBColor = cfg["accent"]

    if doc.titre_offre:
        _ajouter_paragraphe(
            document,
            doc.titre_offre,
            taille=cfg["taille_entete"],
            gras=True,
            couleur=accent,
        )
    if doc.offre_id:
        _ajouter_paragraphe(
            document,
            doc.offre_id,
            taille=max(8.0, cfg["taille"] - 2),
            couleur=GRIS,
        )
    if nom_template == "moderne" and document.paragraphs:
        _filet_bas(document.paragraphs[-1], "1F4E79")

    for bloc in doc.blocs:
        _rendre_bloc_lettre(document, bloc, cfg, nom_template)

    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(chemin))
    return chemin
