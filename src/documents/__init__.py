"""Documents structurés (CV et lettres) : modèles, analyse, opérations et rendu DOCX."""

from __future__ import annotations

from src.documents.cv import (
    analyser_cv_markdown,
    appliquer_operations_cv,
    ecrire_document_cv,
    lire_document_cv,
    reordonner_competences,
)
from src.documents.lettres import (
    analyser_lettre,
    appliquer_operations_lettre,
    compter_mots_lettre,
    ecrire_document_lettre,
    lettre_vers_markdown,
    lire_document_lettre,
)
from src.documents.modeles import (
    TEMPLATE_CV_DEFAUT,
    TEMPLATE_LETTRE_DEFAUT,
    TEMPLATES_CV,
    TEMPLATES_LETTRE,
    BlocLettre,
    DocumentCV,
    DocumentLettre,
    ElementCV,
    ModuleCV,
    normaliser_template_cv,
    normaliser_template_lettre,
)
from src.documents.rendu import rendre_cv_docx, rendre_lettre_docx

__all__ = [
    "TEMPLATES_CV",
    "TEMPLATES_LETTRE",
    "TEMPLATE_CV_DEFAUT",
    "TEMPLATE_LETTRE_DEFAUT",
    "BlocLettre",
    "DocumentCV",
    "DocumentLettre",
    "ElementCV",
    "ModuleCV",
    "analyser_cv_markdown",
    "analyser_lettre",
    "appliquer_operations_cv",
    "appliquer_operations_lettre",
    "compter_mots_lettre",
    "ecrire_document_cv",
    "ecrire_document_lettre",
    "lettre_vers_markdown",
    "lire_document_cv",
    "lire_document_lettre",
    "normaliser_template_cv",
    "normaliser_template_lettre",
    "rendre_cv_docx",
    "rendre_lettre_docx",
    "reordonner_competences",
]
