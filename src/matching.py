from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.config import ROOT
from src.rag.corpus import inferer_contrat, sections_markdown
from src.rag.tokenize import normaliser
from src.schemas import CVProfil, MatchResult, Offre

# ---------------------------------------------------------------------------
# Compétences : un nom canonique, plusieurs formulations acceptées.
# Le matching est déterministe et gratuit ; le LLM n'intervient pas ici.
# ---------------------------------------------------------------------------

COMPETENCES: dict[str, tuple[str, ...]] = {
    "python": ("python",),
    "sql": ("sql",),
    "r": ("r",),
    "java": ("java",),
    "c": ("c",),
    "c++": ("c++", "cpp"),
    "c#": ("c#", "csharp"),
    "scala": ("scala",),
    "matlab": ("matlab",),
    "sas": ("sas",),
    "vba": ("vba",),
    "javascript": ("javascript", "js"),
    "typescript": ("typescript",),
    "html": ("html",),
    "php": ("php",),
    "css": ("css",),
    "jquery": ("jquery",),
    "bootstrap": ("bootstrap", "boostrap"),
    "api": ("api", "rest"),
    "tests": ("tests unitaires", "pytest", "testing"),
    "linux": ("linux",),
    "llm": ("llm", "large language model", "grands modeles de langage"),
    "rag": ("rag", "retrieval augmented generation"),
    "ci/cd": ("ci/cd", "ci cd"),
    "mlops": ("mlops",),
    "data warehouse": ("data warehouse", "entrepot de donnees"),
    "pandas": ("pandas",),
    "numpy": ("numpy",),
    "scikit-learn": ("scikit-learn", "scikit", "sklearn"),
    "machine learning": ("machine learning", "apprentissage automatique"),
    "deep learning": ("deep learning", "apprentissage profond"),
    "nlp": ("nlp", "traitement du langage naturel"),
    "computer vision": ("computer vision", "vision par ordinateur"),
    "spark": ("spark",),
    "hadoop": ("hadoop",),
    "airflow": ("airflow",),
    "docker": ("docker",),
    "kubernetes": ("kubernetes", "k8s"),
    "git": ("git",),
    "aws": ("aws", "amazon web services"),
    "gcp": ("gcp", "google cloud"),
    "azure": ("azure",),
    "power bi": ("power bi", "powerbi"),
    "tableau": ("tableau",),
    "looker": ("looker",),
    "excel": ("excel",),
    "etl": ("etl", "elt"),
    "bigquery": ("bigquery",),
    "snowflake": ("snowflake",),
    "postgresql": ("postgresql", "postgres"),
    "mysql": ("mysql",),
    "mongodb": ("mongodb",),
    "tensorflow": ("tensorflow",),
    "pytorch": ("pytorch",),
    "keras": ("keras",),
    "opencv": ("opencv",),
    "arduino": ("arduino",),
    "fpga": ("fpga",),
    "statistiques": ("statistiques", "statistique"),
    "data visualisation": ("data visualisation", "dataviz", "visualisation de donnees"),
}


def _motif(alias: str) -> re.Pattern[str]:
    # Bornes manuelles : « c » et « r » ne doivent pas matcher dans « React ».
    return re.compile(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])")


MOTIFS: dict[str, tuple[re.Pattern[str], ...]] = {
    canon: tuple(_motif(alias) for alias in alias_liste)
    for canon, alias_liste in COMPETENCES.items()
}


def extraire_competences(texte: str) -> set[str]:
    """Compétences canoniques présentes dans un texte (déterministe)."""
    normalise = normaliser(texte or "")
    return {
        canon
        for canon, motifs in MOTIFS.items()
        if any(motif.search(normalise) for motif in motifs)
    }


# ---------------------------------------------------------------------------
# Profil du candidat
# ---------------------------------------------------------------------------


def charger_profil_texte(texte: str) -> CVProfil:
    _, sections = sections_markdown(texte)
    par_section = {nom: contenu for nom, contenu in sections}

    nom = ""
    titre = ""
    lignes = [ligne.strip() for ligne in texte.splitlines()]
    if "## Contacts" in lignes:
        debut = lignes.index("## Contacts") + 1
        bloc = []
        for ligne in lignes[debut:]:
            if ligne.startswith("## "):
                break
            if ligne:
                bloc.append(ligne)
        if bloc:
            nom = bloc[0].title()
        if len(bloc) > 1:
            titre = bloc[1]
    else:
        contenu = [
            ligne.strip()
            for ligne in texte.splitlines()
            if ligne.strip() and not ligne.lstrip().startswith("#")
        ]
        if contenu:
            nom = contenu[0].title()
        if len(contenu) > 1:
            titre = contenu[1]

    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", texte)
    telephone = re.search(r"\+\d[\d\s().-]{7,}\d", texte)
    # Le CV liste l'adresse après l'école : on prend la dernière occurrence
    # « Ville (code postal) », qui correspond au domicile.
    occurrences = re.findall(
        r"([A-ZÉÈÀ][\w'-]+(?:-[A-ZÉÈÀ][\w'-]+)*)\s*\((\d{5})\)", texte
    )
    ville = occurrences[-1] if occurrences else None

    def section_ou_vide(nom_section: str) -> list[str]:
        contenu_section = par_section.get(nom_section, "")
        return [contenu_section] if contenu_section else []

    return CVProfil(
        nom=nom,
        email=email.group(0) if email else "",
        telephone=telephone.group(0) if telephone else "",
        ville=f"{ville[0]} ({ville[1]})" if ville else "",
        titre=titre,
        formations=section_ou_vide("Formation en cours"),
        experiences=section_ou_vide("Expériences professionnelles"),
        competences=sorted(extraire_competences(texte)),
        langues=section_ou_vide("Langues"),
        interets=section_ou_vide("Centres d'intérêt"),
        texte_brut=texte,
    )


def charger_profil_cv(chemin: Path) -> CVProfil:
    return charger_profil_texte(chemin.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Scoring déterministe
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PoidsMatching:
    titre: float = 0.25
    competences: float = 0.45
    lieu: float = 0.15
    contrat: float = 0.15
    penalite: float = 0.05


POIDS_DEFAUT = PoidsMatching()

TERMES_DATA = (
    "data",
    "ia",
    "intelligence artificielle",
    "machine learning",
    "ml",
    "nlp",
    "vision",
    "bi",
    "business intelligence",
    "analyste",
    "analyst",
    "scientist",
    "engineer",
    "ingenieur",
    "python",
    "sql",
    "statistique",
)

VILLES_IDF = (
    "paris",
    "defense",
    "boulogne",
    "montreuil",
    "clichy",
    "levallois",
    "courbevoie",
    "nanterre",
    "saint-denis",
    "creteil",
    "versailles",
    "velizy",
    "rueil",
    "issy",
    "puteaux",
    "gennevilliers",
    "bobigny",
    "vitry",
    "argenteuil",
    "suresnes",
    "colombes",
    "asnieres",
)

MOTIF_DEPARTEMENT_IDF = re.compile(r"\b(7[5-8]|9[1-5])(?:\d{3})?\b")


def charger_poids(chemin: Path | None = None) -> PoidsMatching:
    chemin = chemin or ROOT / "configs" / "pipeline.yaml"
    if not chemin.exists():
        return POIDS_DEFAUT
    data = yaml.safe_load(chemin.read_text(encoding="utf-8"))["matching"]
    return PoidsMatching(
        titre=float(data["poids_titre"]),
        competences=float(data["poids_competences"]),
        lieu=float(data["poids_lieu"]),
        contrat=float(data["poids_contrat"]),
        penalite=float(data["penalite_competence_manquante"]),
    )


def _contient(texte: str, terme: str) -> bool:
    if len(terme) <= 3:
        return _motif(terme).search(texte) is not None
    return terme in texte


def score_titre(titre: str) -> float:
    normalise = normaliser(titre or "")
    if any(_contient(normalise, terme) for terme in TERMES_DATA):
        return 1.0
    if "informatique" in normalise or "developpeur" in normalise:
        return 0.4
    return 0.0


def score_lieu(ville: str) -> float:
    normalise = normaliser(ville or "")
    if not normalise:
        return 0.5
    if "teletravail" in normalise or "remote" in normalise:
        return 1.0
    if any(_contient(normalise, terme) for terme in VILLES_IDF):
        return 1.0
    if MOTIF_DEPARTEMENT_IDF.search(normalise):
        return 1.0
    if "lyon" in normalise:
        return 0.6
    return 0.2


def score_contrat(contrat: str) -> float:
    normalise = normaliser(contrat or "")
    if not normalise or "non precise" in normalise:
        return 0.5
    if "alternance" in normalise or "apprentissage" in normalise:
        return 1.0
    if "stage" in normalise:
        return 1.0
    if any(terme in normalise for terme in ("cdi", "cdd", "interim", "temps plein")):
        return 0.0
    return 0.3


def multiplicateur_politique(offre: Offre, score_lieu: float) -> float:
    """Politique du candidat : stage/alternance, Paris/IDF, Lyon toléré, pas de CDI/senior."""
    contrat = normaliser(inferer_contrat(offre))
    titre = normaliser(offre.titre)
    multiplicateur = 1.0
    if any(terme in contrat for terme in ("cdi", "cdd", "temps plein", "interim")):
        multiplicateur *= 0.5
    if any(
        terme in titre
        for terme in ("senior", "confirme", "experimente", "lead", "principal", "expert")
    ):
        multiplicateur *= 0.6
    if score_lieu <= 0.2:
        multiplicateur *= 0.5
    return multiplicateur


def score_competences(
    competences_offre: set[str],
    competences_cv: set[str],
    penalite: float,
) -> tuple[float, list[str], list[str]]:
    if not competences_offre:
        return 0.5, [], []
    matchees = sorted(competences_offre & competences_cv)
    manquantes = sorted(competences_offre - competences_cv)
    base = len(matchees) / len(competences_offre)
    score = max(0.0, base - penalite * len(manquantes))
    return score, matchees, manquantes


def scorer_offre(
    offre: Offre,
    profil: CVProfil,
    poids: PoidsMatching | None = None,
) -> MatchResult:
    poids = poids or POIDS_DEFAUT
    competences_offre = extraire_competences(f"{offre.titre} {offre.description}")
    score_comp, matchees, manquantes = score_competences(
        competences_offre, set(profil.competences), poids.penalite
    )
    s_titre = score_titre(offre.titre)
    s_lieu = score_lieu(offre.ville)
    s_contrat = score_contrat(inferer_contrat(offre))

    total = (
        poids.titre * s_titre
        + poids.competences * score_comp
        + poids.lieu * s_lieu
        + poids.contrat * s_contrat
    )
    multiplicateur = multiplicateur_politique(offre, s_lieu)
    total *= multiplicateur
    return MatchResult(
        offre_id=offre.id,
        score=round(total, 4),
        score_titre=round(s_titre, 4),
        score_competences=round(score_comp, 4),
        score_lieu=round(s_lieu, 4),
        score_contrat=round(s_contrat, 4),
        competences_matchees=matchees,
        competences_manquantes=manquantes,
        explication=(
            f"titre {s_titre:.2f}, compétences {score_comp:.2f} "
            f"({len(matchees)}/{len(competences_offre)}), lieu {s_lieu:.2f}, "
            f"contrat {s_contrat:.2f}, politique x{multiplicateur:.2f}"
        ),
    )


def classer_offres(
    offres: list[Offre],
    profil: CVProfil,
    poids: PoidsMatching | None = None,
    limite: int | None = None,
) -> list[MatchResult]:
    resultats = [scorer_offre(offre, profil, poids) for offre in offres]
    resultats.sort(key=lambda resultat: resultat.score, reverse=True)
    return resultats[:limite] if limite else resultats
