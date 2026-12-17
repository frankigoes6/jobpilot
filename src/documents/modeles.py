from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

TEMPLATES_CV = ("ats", "moderne", "compact")
TEMPLATE_CV_DEFAUT = "ats"
TEMPLATES_LETTRE = ("classique", "moderne", "compact")
TEMPLATE_LETTRE_DEFAUT = "classique"


def _normaliser_choix(valeur: Any, templates: tuple[str, ...], defaut: str) -> str:
    """Retourne un template valide (casse et espaces ignorés), sinon le défaut."""
    if isinstance(valeur, str):
        candidat = valeur.strip().lower()
        if candidat in templates:
            return candidat
    return defaut


def normaliser_template_cv(valeur: Any) -> str:
    """Normalise un nom de template CV parmi TEMPLATES_CV."""
    return _normaliser_choix(valeur, TEMPLATES_CV, TEMPLATE_CV_DEFAUT)


def normaliser_template_lettre(valeur: Any) -> str:
    """Normalise un nom de template de lettre parmi TEMPLATES_LETTRE."""
    return _normaliser_choix(valeur, TEMPLATES_LETTRE, TEMPLATE_LETTRE_DEFAUT)


class ElementCV(BaseModel):
    """Élément structuré d'un module de CV."""

    id: str
    titre: str = ""
    sous_titre: str = ""
    organisation: str = ""
    lieu: str = ""
    dates: str = ""
    description: str = ""
    puces: list[str] = Field(default_factory=list)


TypeModuleCV = Literal[
    "contacts",
    "profil",
    "experiences",
    "formation",
    "competences",
    "projets",
    "langues",
    "interets",
    "certifications",
    "autre",
]


class ModuleCV(BaseModel):
    """Module (section) du CV : contacts, expériences, compétences, etc."""

    id: str
    type: TypeModuleCV
    titre: str
    visible: bool = True
    ordre: int
    elements: list[ElementCV] = Field(default_factory=list)


class DocumentCV(BaseModel):
    """CV structuré, indépendant du template de rendu."""

    titre: str = ""
    nom: str = ""
    coordonnees: list[str] = Field(default_factory=list)
    modules: list[ModuleCV] = Field(default_factory=list)


TypeBlocLettre = Literal["objet", "introduction", "corps", "conclusion", "formule", "sources"]


class BlocLettre(BaseModel):
    """Bloc de texte d'une lettre de motivation."""

    id: str
    type: TypeBlocLettre
    texte: str


class DocumentLettre(BaseModel):
    """Lettre de motivation structurée en blocs ordonnés."""

    offre_id: str
    titre_offre: str = ""
    template: str = "classique"
    version: int = 1
    blocs: list[BlocLettre] = Field(default_factory=list)
