from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Offre(BaseModel):
    """Offre normalisée, indépendante de la source."""

    id: str
    source: Literal["jooble", "adzuna", "labonnealternance"]
    source_id: str
    titre: str
    entreprise: str = ""
    ville: str = ""
    contrat: str = ""
    description: str = ""
    salaire: str = ""
    url: str = ""
    date_publication: str = ""
    competences: list[str] = Field(default_factory=list)
    recupere_le: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    raw: dict[str, Any] = Field(default_factory=dict)

    def cle_dedup(self) -> str:
        """Clé de dédoublonnage : titre + entreprise + ville, normalisés."""
        import re
        import unicodedata

        def norm(value: str) -> str:
            value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
            value = re.sub(r"[^a-z0-9]+", " ", value.lower())
            return re.sub(r"\s+", " ", value).strip()

        return "|".join((norm(self.titre), norm(self.entreprise), norm(self.ville)))


class Passage(BaseModel):
    """Passage numéroté du corpus (unité de citation du RAG)."""

    id: str
    offre_id: str
    section: str
    numero: int
    texte: str
    tokens_estimes: int = 0


class PassageDoc(BaseModel):
    """Passage du corpus hétérogène : offre, fiche métier ou CV."""

    id: str
    doc_id: str
    doc_type: Literal["offre", "fiche", "cv"]
    offre_id: str = ""
    section: str
    numero: int
    texte: str
    tokens_estimes: int = 0


class CVProfil(BaseModel):
    """Profil extrait du CV, utilisé par le matching et la rédaction."""

    nom: str = ""
    email: str = ""
    telephone: str = ""
    ville: str = ""
    titre: str = ""
    formations: list[str] = Field(default_factory=list)
    experiences: list[str] = Field(default_factory=list)
    competences: list[str] = Field(default_factory=list)
    langues: list[str] = Field(default_factory=list)
    interets: list[str] = Field(default_factory=list)
    texte_brut: str = ""


class Citation(BaseModel):
    passage_id: str
    extrait: str = ""
    usage: str = ""


class Lettre(BaseModel):
    offre_id: str
    niveau: int
    contenu: str
    citations: list[Citation] = Field(default_factory=list)
    modele: str = ""
    genere_le: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )


class ReponseRAG(BaseModel):
    demande: str
    niveau: int
    reponse: str
    passages: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    abstention: bool = False
    modele: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cout_usd: float = 0.0
    allowance_usd: float = 0.0
    latence_s: float = 0.0
    cache_hit: bool = False
    finish_reason: str = ""
    # Traçabilité de l'agent (niveaux 2 et 3) ; vides pour N0 et N1.
    outils_appeles: list[str] = Field(default_factory=list)
    artefacts: list[str] = Field(default_factory=list)
    offres: list[dict[str, Any]] = Field(default_factory=list)
    confirmation_demandee: bool = False
    corrections_appliquees: int = 0


class MatchResult(BaseModel):
    offre_id: str
    score: float
    score_titre: float = 0.0
    score_competences: float = 0.0
    score_lieu: float = 0.0
    score_contrat: float = 0.0
    competences_matchees: list[str] = Field(default_factory=list)
    competences_manquantes: list[str] = Field(default_factory=list)
    explication: str = ""


class StatutCandidature(str, Enum):
    REPERE = "Repéré"
    A_POSTULER = "À postuler"
    POSTULE = "Postulé"
    RELANCE = "Relance"
    ENTRETIEN = "Entretien"
    REFUS = "Refus"
    OFFRE = "Offre"


class Candidature(BaseModel):
    id: str
    date: str
    entreprise: str
    poste: str
    ville: str = ""
    source: str = ""
    url: str = ""
    score: float = 0.0
    competences_matchees: list[str] = Field(default_factory=list)
    competences_manquantes: list[str] = Field(default_factory=list)
    lettre_path: str = ""
    cv_path: str = ""
    statut: StatutCandidature = StatutCandidature.REPERE
    date_relance: str = ""
    prochaine_action: str = ""
    notes: str = ""
    cout_usd: float = 0.0
    latence_s: float = 0.0
