from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from src.citations import extraire_citations
from src.config import ROOT, settings
from src.cv import normaliser_cv_markdown, passages_cv
from src.documents import (
    TEMPLATE_CV_DEFAUT,
    TEMPLATE_LETTRE_DEFAUT,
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
from src.llm.client import normaliser_effort_raisonnement
from src.matching import (
    PoidsMatching,
    charger_poids,
    charger_profil_texte,
    extraire_competences,
    score_lieu,
    scorer_offre,
)
from src.rag.bm25 import BM25
from src.rag.corpus import inferer_contrat
from src.rag.tokenize import normaliser
from src.schemas import CVProfil, Offre, PassageDoc

COLONNES_SUIVI = [
    "date_ajout",
    "offre_id",
    "entreprise",
    "poste",
    "ville",
    "statut",
    "date_maj",
    "notes",
]

OUTILS_IRREVERSIBLES = {"mettre_a_jour_suivi"}

SYSTEME_LETTRE = (
    "Tu rédiges des lettres de motivation en français pour un étudiant en data et IA. "
    "Tu ne dois jamais inventer une compétence, une expérience ou un diplôme. "
    "Tu t'appuies uniquement sur le CV et sur l'offre fournis. "
    "Tu cites tes sources entre crochets, par exemple [O084§1] ou [CV§8]."
)


# ---------------------------------------------------------------------------
# Contexte partagé par les outils
# ---------------------------------------------------------------------------


@dataclass
class ContexteAgent:
    offres: dict[str, Offre]  # code O001 -> offre
    passages: list[PassageDoc]
    profil: CVProfil
    client: Any | None = None
    retriever: Any | None = None
    suivi_path: Path = ROOT / "data" / "suivi" / "suivi.xlsx"
    sortie_dir: Path = ROOT / "out"
    date_reference: date | None = None
    confirmer: Callable[[str], bool] | None = None
    poids: PoidsMatching = field(default_factory=charger_poids)
    cv_markdown: str | None = None
    cv_source: str = ""
    recherche_live: Any | None = None
    repli_snapshot: bool = True
    base_codes_live: int = 0
    template_cv: str = TEMPLATE_CV_DEFAUT
    template_lettre: str = TEMPLATE_LETTRE_DEFAUT
    reasoning_effort: str = "low"
    _codes: list[str] = field(default_factory=list, repr=False)
    _bm25: BM25 | None = field(default=None, repr=False)
    _cache_outils: dict[str, dict[str, Any]] = field(default_factory=dict, repr=False)
    _ajouts_live: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
        self.reasoning_effort = normaliser_effort_raisonnement(self.reasoning_effort)
        self.template_cv = normaliser_template_cv(self.template_cv)
        self.template_lettre = normaliser_template_lettre(self.template_lettre)
        if self.cv_markdown is not None:
            self.cv_markdown = normaliser_cv_markdown(self.cv_markdown)
            self.passages = [
                p for p in self.passages if p.doc_type != "cv"
            ] + passages_cv(self.cv_markdown)
            self.profil = charger_profil_texte(self.cv_markdown)
        self._reconstruire_index()

    def _reconstruire_index(self) -> None:
        self._codes = sorted(self.offres)
        documents = []
        for code in self._codes:
            offre = self.offres[code]
            # Token de région : « Clichy, Hauts-de-Seine » doit matcher « IDF ».
            region = " ile-de-france idf" if score_lieu(offre.ville) == 1.0 else ""
            documents.append(
                PassageDoc(
                    id=code,
                    doc_id=code,
                    doc_type="offre",
                    section="offre",
                    numero=1,
                    texte=(
                        f"{offre.titre} {offre.entreprise} {offre.ville} "
                        f"{offre.contrat}{region} {offre.description}"
                    ),
                )
            )
        self._bm25 = BM25(documents)

    def ajouter_offre_live(self, offre: Offre) -> str:
        """Ajoute une offre live avec un code Oxxx stable (ou "" si plafond atteint)."""
        for code, existante in self.offres.items():
            if existante.id == offre.id:
                return code
        if self._ajouts_live >= 100:
            return ""
        numeros = [
            int(code[1:])
            for code in self.offres
            if len(code) == 4 and code.startswith("O") and code[1:].isdigit()
        ]
        base = max([int(self.base_codes_live or 0), *numeros, 0])
        code = f"O{base + 1:03d}"
        self.offres[code] = offre
        self._ajouts_live += 1
        self._reconstruire_index()
        return code

    def resoudre(self, offre_id: str) -> str | None:
        """Accepte O084, jooble:..., labonnealternance:..., ou l'identifiant source brut."""
        valeur = (offre_id or "").strip()
        if valeur in self.offres:
            return valeur
        for prefixe in ("jooble:", "labonnealternance:"):
            if valeur.startswith(prefixe):
                valeur = valeur.split(":", 1)[1]
                break
        for code, offre in self.offres.items():
            if offre.source_id == valeur or offre.id == offre_id:
                return code
        return None


# ---------------------------------------------------------------------------
# Outils de lecture
# ---------------------------------------------------------------------------


NOMS_SOURCES_LIVE = {
    "jooble": "Jooble",
    "labonnealternance": "La bonne alternance",
}


def _rechercher_offres_strict(
    ctx: ContexteAgent,
    requete: str,
    contrat: str,
    ville: str,
    limite: int,
) -> dict[str, Any]:
    """Recherche live uniquement : jamais de repli ni de fusion snapshot."""
    if ctx.recherche_live is None:
        return {
            "requete": requete,
            "nombre": 0,
            "offres": [],
            "erreur": (
                "recherche live indisponible : clés Jooble et La bonne alternance "
                "absentes ou recherche live désactivée (JOBPILOT_LIVE_JOBS=0) ; "
                "aucune offre snapshot n'est utilisée."
            ),
        }
    try:
        if hasattr(ctx.recherche_live, "rechercher_detail"):
            resultat_live = ctx.recherche_live.rechercher_detail(
                requete, contrat=contrat, ville=ville, limite=limite
            )
        else:
            resultat_live = ctx.recherche_live.rechercher(
                requete, contrat=contrat, ville=ville, limite=limite
            )
    except Exception as exc:  # noqa: BLE001 - message sûr sans détail sensible
        return {
            "requete": requete,
            "nombre": 0,
            "offres": [],
            "erreur": (
                f"échec de la recherche live ({type(exc).__name__}) : "
                "aucune offre snapshot n'est utilisée."
            ),
        }
    if not isinstance(resultat_live, dict):
        return {
            "requete": requete,
            "nombre": 0,
            "offres": [],
            "erreur": (
                "aucune offre live trouvée : réponse de recherche live vide ; "
                "aucune offre snapshot n'est utilisée."
            ),
        }
    if resultat_live.get("erreur"):
        return {
            "requete": requete,
            "nombre": 0,
            "offres": [],
            "erreur": str(resultat_live["erreur"]),
        }
    offres_live = resultat_live.get("offres") or []
    resultats_live: list[dict[str, Any]] = []
    vus: set[str] = set()
    for position, offre in enumerate(offres_live):
        if len(resultats_live) >= limite:
            break
        cle = offre.cle_dedup()
        if cle in vus:
            continue
        code = ctx.ajouter_offre_live(offre)
        if not code:
            continue
        vus.add(cle)
        resultats_live.append(
            {
                "offre_id": code,
                "titre": offre.titre,
                "entreprise": offre.entreprise,
                "ville": offre.ville,
                "contrat": inferer_contrat(offre),
                "salaire": offre.salaire,
                "score_pertinence": round(max(1.0 - position * 0.01, 0.0), 3),
                "source": NOMS_SOURCES_LIVE.get(offre.source, offre.source),
            }
        )
    if not resultats_live:
        return {
            "requete": requete,
            "nombre": 0,
            "offres": [],
            "erreur": (
                "aucune offre live trouvée (ou plafond de codes live atteint) ; "
                "aucune offre snapshot n'est utilisée."
            ),
        }
    sources_raw = resultat_live.get("sources") or (
        [resultat_live.get("source")] if resultat_live.get("source") else []
    )
    noms = resultat_live.get("noms_sources") or [
        NOMS_SOURCES_LIVE.get(str(source), str(source)) for source in sources_raw
    ]
    noms = list(dict.fromkeys(str(nom) for nom in noms if nom))
    if not noms:
        noms = list(dict.fromkeys(str(item["source"]) for item in resultats_live))
    return {
        "requete": requete,
        "nombre": len(resultats_live),
        "offres": resultats_live,
        "source": " + ".join(noms),
        "sources": noms,
        "live": True,
    }


def rechercher_offres(
    ctx: ContexteAgent,
    requete: str,
    contrat: str = "tous",
    ville: str = "",
    limite: int = 8,
) -> dict[str, Any]:
    assert ctx._bm25 is not None
    if not getattr(ctx, "repli_snapshot", True):
        return _rechercher_offres_strict(ctx, requete, contrat, ville, limite)
    hits = ctx._bm25.search(requete, k=len(ctx._codes))
    resultats_snapshot: list[dict[str, Any]] = []
    ville_normalisee = normaliser(ville or "")

    for index, score in hits:
        code = ctx._codes[index]
        offre = ctx.offres[code]
        contrat_offre = inferer_contrat(offre)
        if contrat == "stage" and contrat_offre != "Stage":
            continue
        if contrat == "alternance" and contrat_offre != "Alternance":
            continue
        if contrat == "stage_ou_alternance" and contrat_offre not in ("Stage", "Alternance"):
            continue
        if ville_normalisee:
            if ville_normalisee in ("paris", "idf", "ile-de-france"):
                if score_lieu(offre.ville) != 1.0:
                    continue
            elif ville_normalisee not in normaliser(offre.ville):
                continue

        resultats_snapshot.append(
            {
                "offre_id": code,
                "titre": offre.titre,
                "entreprise": offre.entreprise,
                "ville": offre.ville,
                "contrat": contrat_offre,
                "salaire": offre.salaire,
                "score_pertinence": round(float(score), 3),
            }
        )
        if len(resultats_snapshot) >= limite:
            break

    if ctx.recherche_live is None:
        return {"requete": requete, "nombre": len(resultats_snapshot), "offres": resultats_snapshot}

    try:
        resultat_live = ctx.recherche_live.rechercher(
            requete, contrat=contrat, ville=ville, limite=limite
        )
    except Exception:  # noqa: BLE001 - repli snapshot si le live échoue
        resultat_live = None
    offres_live = (resultat_live or {}).get("offres") or []
    if not resultat_live or not offres_live:
        return {"requete": requete, "nombre": len(resultats_snapshot), "offres": resultats_snapshot}

    resultats_live: list[dict[str, Any]] = []
    vus: set[str] = set()
    for position, offre in enumerate(offres_live):
        if len(resultats_live) >= limite:
            break
        cle = offre.cle_dedup()
        if cle in vus:
            continue
        code = ctx.ajouter_offre_live(offre)
        if not code:
            continue
        vus.add(cle)
        resultats_live.append(
            {
                "offre_id": code,
                "titre": offre.titre,
                "entreprise": offre.entreprise,
                "ville": offre.ville,
                "contrat": inferer_contrat(offre),
                "salaire": offre.salaire,
                "score_pertinence": round(max(1.0 - position * 0.01, 0.0), 3),
            }
        )

    if not resultats_live:
        return {"requete": requete, "nombre": len(resultats_snapshot), "offres": resultats_snapshot}

    offres_snapshot = [
        item
        for item in resultats_snapshot
        if ctx.offres[item["offre_id"]].cle_dedup() not in vus
    ]
    resultats = (resultats_live + offres_snapshot)[:limite]
    return {
        "requete": requete,
        "nombre": len(resultats),
        "offres": resultats,
        "source": resultat_live.get("source"),
    }


def rechercher_corpus(
    ctx: ContexteAgent,
    question: str,
    k: int = 8,
) -> dict[str, Any]:
    if ctx.retriever is None:
        return {"erreur": "recherche hybride indisponible dans ce contexte"}
    resultats = ctx.retriever.search(question, k=k)
    return {
        "question": question,
        "passages": [
            {
                "passage_id": resultat.passage.id,
                "section": resultat.passage.section,
                "texte": resultat.passage.texte,
                "score": round(resultat.score, 4),
            }
            for resultat in resultats
        ],
    }


def consulter_offre(ctx: ContexteAgent, offre_id: str) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    cle = f"offre:{code}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]
    offre = ctx.offres[code]
    passages = [
        {"passage_id": p.id, "section": p.section, "texte": p.texte}
        for p in ctx.passages
        if p.doc_id == code
    ]
    resultat = {
        "offre_id": code,
        "titre": offre.titre,
        "entreprise": offre.entreprise,
        "ville": offre.ville,
        "contrat": inferer_contrat(offre),
        "salaire": offre.salaire,
        "url": offre.url,
        "competences": sorted(extraire_competences(f"{offre.titre} {offre.description}")),
        "passages": passages,
    }
    ctx._cache_outils[cle] = resultat
    return resultat


def scorer_matching(
    ctx: ContexteAgent,
    offre_ids: list[str] | None = None,
    limite: int = 10,
) -> dict[str, Any]:
    codes = [ctx.resoudre(identifiant) for identifiant in (offre_ids or [])]
    codes = [code for code in codes if code]
    if not codes:
        codes = ctx._codes
    cle = f"score:{','.join(codes)}:{limite}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]

    resultats = [
        scorer_offre(ctx.offres[code], ctx.profil, ctx.poids) for code in codes
    ]
    resultats.sort(key=lambda resultat: resultat.score, reverse=True)
    classement = []
    for resultat in resultats[:limite]:
        code = next(
            code
            for code in codes
            if ctx.offres[code].id == resultat.offre_id
        )
        offre = ctx.offres[code]
        classement.append(
            {
                "offre_id": code,
                "titre": offre.titre,
                "entreprise": offre.entreprise,
                "ville": offre.ville,
                "contrat": inferer_contrat(offre),
                "score": resultat.score,
                "competences_matchees": resultat.competences_matchees,
                "competences_manquantes": resultat.competences_manquantes,
                "explication": resultat.explication,
            }
        )

    artefacts = ["classement"]
    if len(classement) >= 2:
        artefacts.append("comparaison")
    resultat = {"classement": classement, "artefacts": artefacts}
    ctx._cache_outils[cle] = resultat
    return resultat


def lire_suivi(ctx: ContexteAgent) -> dict[str, Any]:
    if not ctx.suivi_path.exists():
        return {"erreur": f"fichier de suivi absent : {ctx.suivi_path}"}

    classeur = load_workbook(ctx.suivi_path, data_only=True)
    feuille = classeur["Suivi"] if "Suivi" in classeur.sheetnames else classeur.active
    entete = [cellule.value for cellule in feuille[1]]
    reference = ctx.date_reference or date.today()

    lignes = []
    for ligne in feuille.iter_rows(min_row=2, values_only=True):
        valeurs = dict(zip(entete, ligne))
        if not valeurs.get("offre_id"):
            continue
        date_ajout = valeurs.get("date_ajout")
        if isinstance(date_ajout, datetime):
            date_ajout = date_ajout.date()
        if isinstance(date_ajout, date):
            valeurs["date_ajout"] = date_ajout.isoformat()
            valeurs["jours_depuis_ajout"] = (reference - date_ajout).days
        date_maj = valeurs.get("date_maj")
        if isinstance(date_maj, datetime):
            valeurs["date_maj"] = date_maj.date().isoformat()
        lignes.append(valeurs)

    return {
        "date_reference": reference.isoformat(),
        "nombre": len(lignes),
        "candidatures": lignes,
        "artefacts": ["liste_candidatures"],
    }


def mettre_a_jour_suivi(
    ctx: ContexteAgent,
    offre_id: str,
    statut: str,
    notes: str = "",
) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    offre = ctx.offres[code]
    reference = ctx.date_reference or date.today()

    if ctx.suivi_path.exists():
        classeur = load_workbook(ctx.suivi_path)
        feuille = classeur["Suivi"] if "Suivi" in classeur.sheetnames else classeur.active
    else:
        ctx.suivi_path.parent.mkdir(parents=True, exist_ok=True)
        classeur = Workbook()
        feuille = classeur.active
        feuille.title = "Suivi"
        feuille.append(COLONNES_SUIVI)

    entete = [cellule.value for cellule in feuille[1]]
    index_offre = entete.index("offre_id") + 1
    cible = None
    for numero in range(2, feuille.max_row + 1):
        if feuille.cell(row=numero, column=index_offre).value == code:
            cible = numero
            break

    valeurs = {
        "date_ajout": reference,
        "offre_id": code,
        "entreprise": offre.entreprise,
        "poste": offre.titre,
        "ville": offre.ville,
        "statut": statut,
        "date_maj": reference,
        "notes": notes,
    }
    if cible is None:
        feuille.append([valeurs.get(colonne, "") for colonne in entete])
        action = "ajoutée"
    else:
        for colonne, valeur in valeurs.items():
            if colonne in entete:
                feuille.cell(row=cible, column=entete.index(colonne) + 1, value=valeur)
        action = "mise à jour"

    classeur.save(ctx.suivi_path)
    return {
        "ok": True,
        "action": action,
        "offre_id": code,
        "statut": statut,
        "chemin": str(ctx.suivi_path),
        "artefacts": ["suivi_mis_a_jour"],
    }


# ---------------------------------------------------------------------------
# Outils de rédaction
# ---------------------------------------------------------------------------


def _passages_offre(ctx: ContexteAgent, code: str) -> list[PassageDoc]:
    return [p for p in ctx.passages if p.doc_id == code]


def rediger_lettre(
    ctx: ContexteAgent,
    offre_id: str,
    consignes: str = "",
) -> dict[str, Any]:
    if ctx.client is None:
        return {"erreur": "client LLM indisponible"}
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    cle = f"lettre:{code}:{consignes}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]
    offre = ctx.offres[code]
    passages_offre = _passages_offre(ctx, code)
    if passages_offre:
        passages = "\n\n".join(f"[{p.id}] {p.texte}" for p in passages_offre)
        note_live = ""
    else:
        passages = f"Description : {offre.description}"
        note_live = (
            "\n- Offre sans passage indexé : ne cite pas de source [Oxxx§n] pour cette "
            "offre ; appuie-toi sur sa description.\n"
        )
    cv = "\n\n".join(
        f"[{p.id}] {p.texte}" for p in ctx.passages if p.doc_type == "cv"
    )

    prompt = f"""OFFRE [{code}]
Titre : {offre.titre}
Entreprise : {offre.entreprise}
Ville : {offre.ville}
Contrat : {inferer_contrat(offre)}
Passages de l'offre :
{passages}

CV DU CANDIDAT :
{cv}

CONSIGNES :
- Rédige une lettre de motivation en français, 250 à 350 mots, une page.
- Adresse-la à l'entreprise et au poste exacts.
- Relie deux ou trois exigences de l'offre à des éléments précis du CV.
- N'invente aucune compétence, expérience ou diplôme.
- Termine par une section « Sources » listant les passages utilisés, par exemple [O084§1], [CV§8].{note_live}
{consignes}"""

    resultat = ctx.client.chat(
        [
            {"role": "system", "content": SYSTEME_LETTRE},
            {"role": "user", "content": prompt},
        ],
        max_tokens=settings.max_tokens_letter,
        reasoning_effort=normaliser_effort_raisonnement(
            getattr(ctx, "reasoning_effort", "low")
        ),
        tags={"outil": "rediger_lettre", "offre": code},
    )
    if not resultat.text.strip():
        return {
            "erreur": (
                "réponse vide : le budget de tokens a été consommé par le "
                f"raisonnement (finish_reason={resultat.finish_reason})."
            )
        }

    template = normaliser_template_lettre(
        getattr(ctx, "template_lettre", TEMPLATE_LETTRE_DEFAUT)
    )
    doc = analyser_lettre(
        resultat.text, code, titre_offre=offre.titre, template=template
    )
    dossier = ctx.sortie_dir / "lettres"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / f"{code}_lettre.md"
    json_path = dossier / f"{code}_lettre.json"
    docx_path = dossier / f"{code}_lettre.docx"
    chemin.write_text(lettre_vers_markdown(doc), encoding="utf-8")
    ecrire_document_lettre(doc, json_path)
    rendre_lettre_docx(doc, template, docx_path)

    connus = {p.id for p in _passages_offre(ctx, code)} | {
        p.id for p in ctx.passages if p.doc_type == "cv"
    }
    citations = [
        identifiant
        for identifiant in dict.fromkeys(extraire_citations(resultat.text))
        if identifiant in connus
    ]
    sortie = {
        "offre_id": code,
        "chemin": str(chemin),
        "json": str(json_path),
        "docx": str(docx_path),
        "citations": citations,
        "citations_inconnues": [
            identifiant
            for identifiant in dict.fromkeys(extraire_citations(resultat.text))
            if identifiant not in connus
        ],
        "lettre": resultat.text,
        "tronquee": resultat.finish_reason == "length",
        "nb_mots": compter_mots_lettre(doc),
        "artefacts": ["lettre"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


_RE_BLOC = re.compile(r"\bB\d+\b")
_RE_CITATION = re.compile(r"\[[^\]]+§\d+\]")
_RE_CITATION_NUE = re.compile(r"^[^\[\]\s]+§\d+$")


def _charger_document_lettre(ctx: Any, code: str) -> tuple[Any | None, Path | None]:
    """Charge la lettre structurée (JSON sinon .md analysé), sinon (None, None)."""
    try:
        dossier = ctx.sortie_dir / "lettres"
    except Exception:  # noqa: BLE001 - contexte de test sans sortie_dir
        return None, None
    json_path = dossier / f"{code}_lettre.json"
    if json_path.exists():
        try:
            return lire_document_lettre(json_path), json_path
        except Exception:  # noqa: BLE001 - JSON illisible : repli sur le markdown
            json_path = None
    md_path = dossier / f"{code}_lettre.md"
    if md_path.exists():
        offre = getattr(ctx, "offres", {}).get(code) if getattr(ctx, "offres", None) else None
        titre = getattr(offre, "titre", "") if offre is not None else ""
        template = normaliser_template_lettre(
            getattr(ctx, "template_lettre", TEMPLATE_LETTRE_DEFAUT)
        )
        try:
            texte = md_path.read_text(encoding="utf-8")
            return analyser_lettre(texte, code, titre_offre=titre, template=template), None
        except Exception:  # noqa: BLE001
            return None, None
    return None, None


def _extraire_localisation(texte: str) -> tuple[str | None, str | None]:
    bloc = _RE_BLOC.search(texte)
    citation = _RE_CITATION.search(texte)
    return (bloc.group(0) if bloc else None, citation.group(0) if citation else None)


def _normaliser_probleme(probleme: Any) -> dict[str, str | None]:
    if isinstance(probleme, dict):
        message = probleme.get("message")
        if not isinstance(message, str) or not message.strip():
            message = str(probleme)
        bloc_id = probleme.get("bloc_id")
        bloc_id = str(bloc_id).strip() if bloc_id not in (None, "") else None
        citation = probleme.get("citation")
        if isinstance(citation, str):
            citation = citation.strip() or None
            if citation and _RE_CITATION_NUE.match(citation):
                citation = f"[{citation}]"
        else:
            citation = None
        bloc_extrait, citation_extraite = _extraire_localisation(message)
        if bloc_id is None:
            bloc_id = bloc_extrait
        if citation is None:
            citation = citation_extraite
        return {"bloc_id": bloc_id, "citation": citation, "message": message}
    texte = str(probleme)
    bloc_id, citation = _extraire_localisation(texte)
    return {"bloc_id": bloc_id, "citation": citation, "message": texte}


def _formater_probleme(probleme: dict[str, str | None]) -> str:
    bloc = probleme.get("bloc_id")
    citation = probleme.get("citation")
    message = str(probleme.get("message", ""))
    prefixe: list[str] = []
    if bloc and bloc not in message:
        prefixe.append(bloc)
    if citation and citation not in message:
        prefixe.append(citation)
    if prefixe:
        return f"{' '.join(prefixe)} : {message}"
    return message


def verifier_lettre(ctx: ContexteAgent, offre_id: str) -> dict[str, Any]:
    if ctx.client is None:
        return {"erreur": "client LLM indisponible"}
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    chemin = ctx.sortie_dir / "lettres" / f"{code}_lettre.md"
    doc, _json_path = _charger_document_lettre(ctx, code)
    if doc is None:
        return {"erreur": f"lettre absente : {chemin}. Appelle rediger_lettre d'abord."}

    lettre = lettre_vers_markdown(doc)
    cle = f"verif:{code}:{hashlib.sha256(lettre.encode()).hexdigest()[:12]}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]

    # 1) Contrôle déterministe localisé par bloc : les citations existent-elles ?
    passages_par_id = {p.id: p for p in ctx.passages}
    citations = list(
        dict.fromkeys(
            identifiant
            for bloc in doc.blocs
            for identifiant in extraire_citations(bloc.texte)
        )
    )
    problemes_localises: list[dict[str, str | None]] = []
    for bloc in doc.blocs:
        for identifiant in dict.fromkeys(extraire_citations(bloc.texte)):
            if identifiant not in passages_par_id:
                problemes_localises.append(
                    {
                        "bloc_id": bloc.id,
                        "citation": f"[{identifiant}]",
                        "message": f"citation inconnue : {identifiant}",
                    }
                )
    extraits = "\n\n".join(
        f"[{identifiant}] {passages_par_id[identifiant].texte[:700]}"
        for identifiant in citations
        if identifiant in passages_par_id
    )
    blocs_texte = "\n".join(
        f"[{bloc.id}] ({bloc.type}) {bloc.texte}" for bloc in doc.blocs
    )

    # 2) Contrôle LLM compact : uniquement les passages cités et les compétences du CV.
    prompt = f"""Vérifie la lettre. Réponds uniquement en JSON compact, sans texte autour.

COMPÉTENCES DU CV : {", ".join(ctx.profil.competences) or "aucune"}

PASSAGES CITÉS :
{extraits or "aucun"}

LETTRE (blocs identifiés) :
{blocs_texte}

Contrôle deux points :
1. chaque citation [X§n] soutient-elle la phrase où elle apparaît ?
2. chaque compétence ou expérience affirmée est-elle dans le CV ou les passages cités ?
Localise chaque problème par bloc et citation quand c'est possible.
Réponds : {{"verdict": "ok" ou "corriger", "problemes": [{{"bloc_id": "B2", "citation": "[O001§1]", "message": "..."}}]}}"""

    verdict: dict[str, Any] = {"verdict": "ok", "problemes": []}
    bruts_llm: list[Any] = []
    verdict_llm: str | None = None
    try:
        resultat = ctx.client.chat(
            [
                {"role": "system", "content": "Tu es un critique factuel. JSON uniquement."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=min(settings.max_tokens_critic, 2500),
            reasoning_effort=normaliser_effort_raisonnement(
                getattr(ctx, "reasoning_effort", "low")
            ),
            response_format={"type": "json_object"},
            tags={"outil": "verifier_lettre", "offre": code},
        )
        if resultat.text.strip():
            charge = _extraire_json_objet(resultat.text)
            if isinstance(charge, dict):
                verdict = charge
                if isinstance(charge.get("verdict"), str):
                    verdict_llm = charge["verdict"]
                bruts_llm = charge.get("problemes") or []
                if isinstance(bruts_llm, (str, dict)):
                    bruts_llm = [bruts_llm]
                elif not isinstance(bruts_llm, list):
                    bruts_llm = [str(bruts_llm)]
            else:
                bruts_llm = ["critique LLM illisible : objet JSON attendu"]
        else:
            bruts_llm = ["critique LLM indisponible (réponse vide)"]
    except Exception as exc:  # noqa: BLE001 - le rapport doit être produit malgré tout
        bruts_llm = [f"critique LLM en échec : {type(exc).__name__}"]

    for brut in bruts_llm:
        normalise = _normaliser_probleme(brut)
        cle_probleme = (
            normalise.get("bloc_id"),
            normalise.get("citation"),
            normalise.get("message"),
        )
        if any(
            (
                p.get("bloc_id"),
                p.get("citation"),
                p.get("message"),
            )
            == cle_probleme
            for p in problemes_localises
        ):
            continue
        problemes_localises.append(normalise)

    if verdict_llm == "corriger" and not problemes_localises:
        problemes_localises.append(
            {
                "bloc_id": None,
                "citation": None,
                "message": "verdict corriger sans problème détaillé",
            }
        )

    problemes = list(dict.fromkeys(_formater_probleme(p) for p in problemes_localises))
    verdict["problemes"] = problemes
    verdict["problemes_localises"] = problemes_localises
    if problemes:
        verdict["verdict"] = "corriger"
    elif verdict.get("verdict") not in ("ok", "corriger"):
        verdict["verdict"] = "indetermine"

    dossier = ctx.sortie_dir / "lettres"
    dossier.mkdir(parents=True, exist_ok=True)
    rapport = dossier / f"{code}_verification.md"
    rapport.write_text(
        "# Vérification - "
        f"{code}\n\n```json\n{json.dumps(verdict, ensure_ascii=False, indent=1)}\n```\n",
        encoding="utf-8",
    )
    sortie = {
        "offre_id": code,
        "verdict": verdict.get("verdict", "indetermine"),
        "problemes": problemes,
        "problemes_localises": problemes_localises,
        "chemin": str(rapport),
        "citations_verifiees": citations,
        "artefacts": ["rapport_verification"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


def lire_lettre(ctx: ContexteAgent, offre_id: str) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    doc, json_path = _charger_document_lettre(ctx, code)
    if doc is None:
        return {"erreur": f"Aucune lettre pour {code} : appelle rediger_lettre d'abord."}
    return {
        "offre_id": code,
        "titre_offre": doc.titre_offre,
        "template": doc.template,
        "version": doc.version,
        "nb_mots": compter_mots_lettre(doc),
        "blocs": [
            {"id": bloc.id, "type": bloc.type, "texte": bloc.texte}
            for bloc in doc.blocs
        ],
        "json": str(json_path) if json_path is not None else None,
    }


def _preparer_temp(
    dossier: Path, suffixe: str, ecrire: Callable[[Path], Any]
) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    fd, nom = tempfile.mkstemp(dir=dossier, suffix=suffixe)
    os.close(fd)
    chemin = Path(nom)
    try:
        ecrire(chemin)
    except Exception:
        chemin.unlink(missing_ok=True)
        raise
    return chemin


def _rendre_document_temp(
    dossier: Path, rendre: Callable[[Path], Any], suffixe: str = ".docx"
) -> Path:
    return _preparer_temp(dossier, suffixe, rendre)


def _nettoyer_dossiers_vides(dossiers: list[Path]) -> None:
    for dossier in dossiers:
        try:
            if dossier.exists() and not any(dossier.iterdir()):
                dossier.rmdir()
        except OSError:
            pass


def _committer_fichiers(fichiers: list[tuple[Path, Path]]) -> str | None:
    """Remplace des fichiers temporaires, restaure les originaux en cas d'échec."""
    originaux: dict[Path, bytes | None] = {}
    try:
        for _temp, final in fichiers:
            if final not in originaux:
                originaux[final] = final.read_bytes() if final.exists() else None
        for temp, final in fichiers:
            os.replace(temp, final)
    except Exception as exc:  # noqa: BLE001
        for final, original in originaux.items():
            try:
                if original is None:
                    final.unlink(missing_ok=True)
                else:
                    final.write_bytes(original)
            except OSError:
                continue
        for temp, _final in fichiers:
            temp.unlink(missing_ok=True)
        return f"{type(exc).__name__} : {exc}"
    return None


def _chemin_archive_unique(dossier_versions: Path, nom: str) -> Path:
    candidat = dossier_versions / nom
    if not candidat.exists():
        return candidat
    base = Path(nom)
    numero = 2
    while True:
        candidat = dossier_versions / f"{base.stem}_{numero}{base.suffix}"
        if not candidat.exists():
            return candidat
        numero += 1


def _invalider_cache_lettre(ctx: Any, code: str) -> None:
    cache = getattr(ctx, "_cache_outils", None)
    if not isinstance(cache, dict):
        return
    for cle in [cle for cle in cache if cle.startswith(f"lettre:{code}:")]:
        cache.pop(cle, None)


def modifier_lettre(
    ctx: ContexteAgent,
    offre_id: str,
    operations: list[dict[str, Any]],
) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    doc, _json_path = _charger_document_lettre(ctx, code)
    if doc is None:
        return {
            "erreur": f"Aucune lettre pour {code} : appelle rediger_lettre d'abord."
        }
    try:
        nouveau, journal = appliquer_operations_lettre(doc, operations)
    except ValueError as exc:
        return {"erreur": str(exc), "rollback": True}
    except Exception as exc:  # noqa: BLE001
        return {"erreur": f"{type(exc).__name__} : {exc}", "rollback": True}

    ancienne_version = int(doc.version or 1)
    nouveau.version = ancienne_version + 1
    template = normaliser_template_lettre(
        nouveau.template or getattr(ctx, "template_lettre", TEMPLATE_LETTRE_DEFAUT)
    )
    nouveau.template = template
    dossier = ctx.sortie_dir / "lettres"
    dossier.mkdir(parents=True, exist_ok=True)
    json_final = dossier / f"{code}_lettre.json"
    md_final = dossier / f"{code}_lettre.md"
    docx_final = dossier / f"{code}_lettre.docx"

    versions = dossier / "versions"
    versions_existait = versions.exists()
    temps: list[Path] = []
    try:
        temp_docx = _preparer_temp(
            dossier,
            ".docx",
            lambda chemin: rendre_lettre_docx(nouveau, template, chemin),
        )
        temps.append(temp_docx)
        contenu_md = lettre_vers_markdown(nouveau)
        temp_md = _preparer_temp(
            dossier, ".md", lambda chemin: chemin.write_text(contenu_md, encoding="utf-8")
        )
        temps.append(temp_md)
        temp_json = _preparer_temp(
            dossier, ".json", lambda chemin: ecrire_document_lettre(nouveau, chemin)
        )
        temps.append(temp_json)
        versions.mkdir(parents=True, exist_ok=True)
        archive = _chemin_archive_unique(
            versions, f"{code}_lettre_v{ancienne_version}.json"
        )
        temp_archive = _preparer_temp(
            versions, ".json", lambda chemin: ecrire_document_lettre(doc, chemin)
        )
        temps.append(temp_archive)
    except Exception as exc:  # noqa: BLE001 - aucun fichier existant n'a été touché
        for temp in temps:
            temp.unlink(missing_ok=True)
        if not versions_existait:
            _nettoyer_dossiers_vides([versions])
        return {"erreur": f"{type(exc).__name__} : {exc}", "rollback": True}

    erreur = _committer_fichiers(
        [
            (temp_archive, archive),
            (temp_json, json_final),
            (temp_md, md_final),
            (temp_docx, docx_final),
        ]
    )
    if erreur is not None:
        for temp in temps:
            temp.unlink(missing_ok=True)
        if not versions_existait:
            _nettoyer_dossiers_vides([versions])
        return {"erreur": erreur, "rollback": True}

    _invalider_cache_lettre(ctx, code)
    return {
        "offre_id": code,
        "version": nouveau.version,
        "nb_mots": compter_mots_lettre(nouveau),
        "journal": journal,
        "chemin": str(md_final),
        "json": str(json_final),
        "docx": str(docx_final),
        "lettre": lettre_vers_markdown(nouveau),
        "artefacts": ["lettre"],
    }


def _extraire_json_objet(texte: str) -> dict[str, Any] | None:
    texte = (texte or "").strip()
    candidats = [texte]
    for correspondance in re.finditer(r"```(?:json)?\s*(.*?)```", texte, re.DOTALL):
        candidats.append(correspondance.group(1).strip())
    debut = texte.find("{")
    fin = texte.rfind("}")
    if debut != -1 and fin > debut:
        candidats.append(texte[debut : fin + 1])
    for candidat in candidats:
        try:
            charge = json.loads(candidat)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(charge, dict):
            return charge
    return None


def proposer_patchs_lettre(
    ctx: Any,
    offre_id: str,
    problemes_localises: list[Any] | None = None,
    blocs: list[Any] | None = None,
) -> dict[str, Any]:
    """Propose des opérations modifier_lettre minimales via le LLM (helper interne)."""
    client = getattr(ctx, "client", None)
    if client is None or not callable(getattr(client, "chat", None)):
        return {"operations": [], "erreur": "client LLM indisponible"}
    try:
        code = ctx.resoudre(offre_id)
    except Exception as exc:  # noqa: BLE001
        return {"operations": [], "erreur": f"{type(exc).__name__} : {exc}"}
    if code is None:
        return {"operations": [], "erreur": f"offre inconnue : {offre_id}"}
    doc, _json_path = _charger_document_lettre(ctx, code)
    if doc is None:
        return {"operations": [], "erreur": f"Aucune lettre pour {code}"}

    blocs_effectifs = blocs
    if blocs_effectifs is None:
        blocs_effectifs = [
            {"id": bloc.id, "type": bloc.type, "texte": bloc.texte}
            for bloc in doc.blocs
        ]
    problemes = problemes_localises or []
    blocs_json = json.dumps(blocs_effectifs, ensure_ascii=False, indent=1)
    problemes_json = json.dumps(problemes, ensure_ascii=False, indent=1)
    prompt = f"""Propose des corrections ciblées pour la lettre de l'offre {code}.
Réponds STRICTEMENT en JSON : {{"operations": [...]}}, sans texte autour.

PROBLÈMES LOCALISÉS :
{problemes_json}

BLOCS ACTUELS DE LA LETTRE :
{blocs_json}

Opérations autorisées (une liste minimale, sans rien réécrire inutilement) :
- {{"op": "remplacer_texte", "bloc_id": "B2", "ancien": "...", "nouveau": "..."}}
- {{"op": "reecrire_bloc", "bloc_id": "B2", "texte": "..."}}
- {{"op": "inserer_bloc", "type": "corps", "texte": "...", "apres_bloc_id": "B2"}}
- {{"op": "supprimer_bloc", "bloc_id": "B2"}}
- {{"op": "deplacer_bloc", "bloc_id": "B2", "position": 0}}

Contraintes : n'invente aucun fait, aucune compétence ni aucune citation ; conserve les citations
valides et supprime ou corrige celles signalées. Retourne exactement {{"operations": [...]}}."""
    try:
        resultat = client.chat(
            [
                {"role": "system", "content": "Tu proposes des patchs JSON minimaux pour une lettre."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=min(settings.max_tokens_critic, 2000),
            reasoning_effort=normaliser_effort_raisonnement(
                getattr(ctx, "reasoning_effort", "low")
            ),
            response_format={"type": "json_object"},
            tags={"outil": "proposer_patchs_lettre", "offre": code},
        )
    except Exception as exc:  # noqa: BLE001
        return {"operations": [], "erreur": f"{type(exc).__name__} : {exc}"}
    texte = getattr(resultat, "text", "") or ""
    charge = _extraire_json_objet(texte)
    operations = charge.get("operations") if isinstance(charge, dict) else None
    if not isinstance(operations, list) or not operations:
        return {"operations": []}
    try:
        appliquer_operations_lettre(doc, operations)
    except ValueError:
        return {"operations": []}
    return {"operations": operations}


def _sections_texte(texte: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    courant = "presentation"
    for ligne in texte.splitlines():
        if ligne.startswith("## "):
            courant = ligne[3:].strip()
            sections[courant] = []
        elif ligne.startswith("# "):
            continue
        elif ligne.strip():
            sections.setdefault(courant, []).append(ligne.strip())
    return sections


def adapter_cv(ctx: ContexteAgent, offre_id: str) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    cle = f"cv:{code}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]
    offre = ctx.offres[code]
    if ctx.cv_markdown is not None:
        texte_cv = ctx.cv_markdown
        source_cv = ctx.cv_source or "CV importé"
    else:
        texte_cv = (ROOT / "data" / "cv" / "cv.md").read_text(encoding="utf-8")
        source_cv = ctx.cv_source or "`data/cv/cv.md`"
    competences_offre = extraire_competences(f"{offre.titre} {offre.description}")
    competences_cv = set(ctx.profil.competences)
    presentes = sorted(competences_offre & competences_cv)
    absentes = sorted(competences_offre - competences_cv)

    # CV structuré : réordonnancement des compétences utiles à l'offre en tête.
    doc_cv = analyser_cv_markdown(texte_cv)
    doc_cv = reordonner_competences(doc_cv, sorted(competences_offre))
    nom_candidat = ctx.profil.nom or "Candidat"
    doc_cv.nom = nom_candidat
    doc_cv.titre = f"{nom_candidat} - CV adapté"

    dossier = ctx.sortie_dir / "cv"
    dossier.mkdir(parents=True, exist_ok=True)
    json_path = dossier / f"{code}_cv.json"
    ecrire_document_cv(doc_cv, json_path)
    docx_path = dossier / f"{code}_cv_adapte.docx"
    template_cv = normaliser_template_cv(
        getattr(ctx, "template_cv", TEMPLATE_CV_DEFAUT)
    )
    rendre_cv_docx(doc_cv, template_cv, docx_path)

    rapport = dossier / f"{code}_ats_report.md"
    rapport.write_text(
        f"""# Rapport ATS - {code}

**Offre** : {offre.titre} - {offre.entreprise} ({offre.ville})
**Contrat** : {inferer_contrat(offre)}

## Compétences demandées par l'offre
{", ".join(sorted(competences_offre)) or "aucune compétence explicite détectée"}

## Présentes dans le CV
{", ".join(presentes) or "aucune"}

## Absentes du CV (non ajoutées)
{", ".join(absentes) or "aucune"}

## Modifications
- Réordonnancement des compétences pour placer celles de l'offre en premier.
- Aucun ajout de compétence, d'expérience ou de diplôme.
- Le texte provient uniquement du CV utilisé pour la conversation ({source_cv}).
""",
        encoding="utf-8",
    )
    sortie = {
        "offre_id": code,
        "docx": str(docx_path),
        "json": str(json_path),
        "rapport_ats": str(rapport),
        "competences_presentes": presentes,
        "competences_absentes": absentes,
        "artefacts": ["cv_adapte"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


def _prochaine_version_cv(ctx: ContexteAgent, code: str) -> int:
    dossier_versions = ctx.sortie_dir / "cv" / "versions"
    numeros: list[int] = []
    if dossier_versions.exists():
        motif = re.compile(rf"{re.escape(code)}_cv_v(\d+)\.json")
        for chemin in dossier_versions.iterdir():
            correspondance = motif.fullmatch(chemin.name)
            if correspondance:
                numeros.append(int(correspondance.group(1)))
    return max(numeros, default=0) + 1


def modifier_cv(
    ctx: ContexteAgent,
    offre_id: str,
    operations: list[dict[str, Any]],
) -> dict[str, Any]:
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    dossier = ctx.sortie_dir / "cv"
    json_path = dossier / f"{code}_cv.json"
    if not json_path.exists():
        return {"erreur": "CV structuré absent : appelle adapter_cv d'abord."}
    try:
        doc = lire_document_cv(json_path)
    except Exception as exc:  # noqa: BLE001
        return {"erreur": f"CV structuré illisible : {exc}", "rollback": True}
    try:
        nouveau, journal = appliquer_operations_cv(doc, operations)
    except ValueError as exc:
        return {"erreur": str(exc), "rollback": True}
    except Exception as exc:  # noqa: BLE001
        return {"erreur": f"{type(exc).__name__} : {exc}", "rollback": True}

    template_cv = normaliser_template_cv(
        getattr(ctx, "template_cv", TEMPLATE_CV_DEFAUT)
    )
    docx_path = dossier / f"{code}_cv_adapte.docx"
    versions = dossier / "versions"
    versions_existait = versions.exists()
    temps: list[Path] = []
    try:
        temp_docx = _preparer_temp(
            dossier,
            ".docx",
            lambda chemin: rendre_cv_docx(nouveau, template_cv, chemin),
        )
        temps.append(temp_docx)
        temp_json = _preparer_temp(
            dossier, ".json", lambda chemin: ecrire_document_cv(nouveau, chemin)
        )
        temps.append(temp_json)
        versions.mkdir(parents=True, exist_ok=True)
        ancienne_version = _prochaine_version_cv(ctx, code)
        archive = _chemin_archive_unique(
            versions, f"{code}_cv_v{ancienne_version}.json"
        )
        temp_archive = _preparer_temp(
            versions, ".json", lambda chemin: ecrire_document_cv(doc, chemin)
        )
        temps.append(temp_archive)
    except Exception as exc:  # noqa: BLE001 - aucun fichier existant n'a été touché
        for temp in temps:
            temp.unlink(missing_ok=True)
        if not versions_existait:
            _nettoyer_dossiers_vides([versions])
        return {"erreur": f"{type(exc).__name__} : {exc}", "rollback": True}

    nouvelle_version = ancienne_version + 1
    erreur = _committer_fichiers(
        [(temp_archive, archive), (temp_json, json_path), (temp_docx, docx_path)]
    )
    if erreur is not None:
        for temp in temps:
            temp.unlink(missing_ok=True)
        if not versions_existait:
            _nettoyer_dossiers_vides([versions])
        return {"erreur": erreur, "rollback": True}

    ctx._cache_outils.pop(f"cv:{code}", None)
    return {
        "offre_id": code,
        "json": str(json_path),
        "docx": str(docx_path),
        "version": nouvelle_version,
        "journal": journal,
        "artefacts": ["cv_adapte"],
    }


def _mot_present(mot: str, texte: str) -> bool:
    return normaliser(mot) in normaliser(texte)


# ---------------------------------------------------------------------------
# Résumés lisibles des outils (UI / streaming)
# ---------------------------------------------------------------------------


def resume_outil_debut(nom: str, arguments: dict[str, Any]) -> str:
    cible = ""
    if nom == "rechercher_offres":
        cible = " ".join(
            str(arguments.get(cle) or "")
            for cle in ("requete", "ville")
            if arguments.get(cle)
        )
    elif nom == "rechercher_corpus":
        cible = str(arguments.get("question") or "")
    elif nom == "scorer_matching":
        ids = arguments.get("offre_ids")
        if isinstance(ids, list) and ids:
            cible = ", ".join(str(identifiant) for identifiant in ids)
    elif nom == "lire_lettre":
        return f"Lecture de la lettre {arguments.get('offre_id', '')}…"[:300]
    elif nom == "modifier_lettre":
        operations = arguments.get("operations")
        nombre = len(operations) if isinstance(operations, list) else 0
        return (
            f"Modification ciblée de la lettre {arguments.get('offre_id', '')} "
            f"({nombre} opération(s))…"
        )[:300]
    elif nom == "modifier_cv":
        return (
            f"Modification ciblée du CV pour {arguments.get('offre_id', '')}…"
        )[:300]
    elif "offre_id" in arguments:
        cible = str(arguments.get("offre_id") or "")
        if nom == "mettre_a_jour_suivi" and arguments.get("statut"):
            cible = f"{cible} → {arguments['statut']}"
    if not cible:
        return nom[:300]
    return f"{nom} : {cible}"[:300]


def resume_outil_fin(nom: str, resultat: dict[str, Any]) -> str:
    if "erreur" in resultat:
        return str(resultat["erreur"])[:300]
    if nom == "rechercher_offres":
        nombre = resultat.get("nombre", 0)
        offres = resultat.get("offres") or []
        if resultat.get("live") or resultat.get("sources"):
            sources = " + ".join(str(s) for s in (resultat.get("sources") or []))
            libelle = "offre live" if nombre == 1 else "offres live"
            resume = f"{nombre} {libelle} ({sources})" if sources else f"{nombre} {libelle}"
        else:
            resume = f"{nombre} résultat(s)"
        if offres:
            ids = ", ".join(str(offre.get("offre_id", "")) for offre in offres[:5])
            resume += f" : {ids}"
        return resume[:300]
    if nom == "rechercher_corpus":
        return f"{len(resultat.get('passages') or [])} passage(s)"[:300]
    if nom == "consulter_offre":
        parties = [str(resultat.get("offre_id", "")), str(resultat.get("titre", ""))]
        return (" : ".join(partie for partie in parties if partie) or "ok")[:300]
    if nom == "scorer_matching":
        return f"{len(resultat.get('classement') or [])} offre(s) classée(s)"[:300]
    if nom == "lire_suivi":
        return f"{resultat.get('nombre', 0)} candidature(s)"[:300]
    if nom == "mettre_a_jour_suivi":
        return (
            f"{resultat.get('action', 'mise à jour')} : "
            f"{resultat.get('offre_id', '')} ({resultat.get('statut', '')})"
        )[:300]
    if nom == "rediger_lettre":
        return f"lettre {resultat.get('offre_id', '')} rédigée"[:300]
    if nom == "verifier_lettre":
        return f"verdict : {resultat.get('verdict', 'indetermine')}"[:300]
    if nom == "adapter_cv":
        return f"CV adapté {resultat.get('offre_id', '')}"[:300]
    if nom == "lire_lettre":
        return (
            f"lettre {resultat.get('offre_id', '')} : "
            f"{resultat.get('nb_mots', 0)} mot(s), "
            f"{len(resultat.get('blocs') or [])} bloc(s)"
        )[:300]
    if nom == "modifier_lettre":
        return (
            f"lettre {resultat.get('offre_id', '')} : version {resultat.get('version', '')}, "
            f"{len(resultat.get('journal') or [])} opération(s)"
        )[:300]
    if nom == "modifier_cv":
        return (
            f"CV {resultat.get('offre_id', '')} : version {resultat.get('version', '')}, "
            f"{len(resultat.get('journal') or [])} opération(s)"
        )[:300]
    return json.dumps(resultat, ensure_ascii=False)[:300]


# ---------------------------------------------------------------------------
# Schémas exposés au modèle
# ---------------------------------------------------------------------------

OUTILS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "rechercher_offres",
            "description": (
                "Recherche des offres dans le snapshot par mots-clés, contrat et ville. "
                "Par défaut, tous les contrats : utile pour une question factuelle. "
                "Pour une recherche de candidature, passe 'stage_ou_alternance'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "requete": {"type": "string", "description": "Mots-clés de recherche."},
                    "contrat": {
                        "type": "string",
                        "enum": ["stage", "alternance", "stage_ou_alternance", "tous"],
                        "default": "tous",
                    },
                    "ville": {"type": "string", "description": "Ville ou 'Paris'/'IDF'."},
                    "limite": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
                },
                "required": ["requete"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rechercher_corpus",
            "description": (
                "Recherche hybride dans tout le corpus (offres, fiches métiers, CV). "
                "À utiliser pour une question factuelle : compétences d'un métier, "
                "expériences du candidat, différence stage/alternance, etc. "
                "Renvoie des passages numérotés à citer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "k": {"type": "integer", "minimum": 1, "maximum": 15, "default": 8},
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consulter_offre",
            "description": "Renvoie le détail et les passages d'une offre (code O012).",
            "parameters": {
                "type": "object",
                "properties": {"offre_id": {"type": "string"}},
                "required": ["offre_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scorer_matching",
            "description": "Calcule le score déterministe CV/offre et les compétences manquantes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "offre_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Codes des offres ; vide = toutes les offres.",
                    },
                    "limite": {"type": "integer", "minimum": 1, "maximum": 30, "default": 10},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lire_suivi",
            "description": "Lit l'Excel de suivi des candidatures et calcule l'ancienneté.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mettre_a_jour_suivi",
            "description": (
                "Ajoute ou met à jour une candidature dans l'Excel de suivi. "
                "Action irréversible : demander confirmation à l'utilisateur avant."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "offre_id": {"type": "string"},
                    "statut": {
                        "type": "string",
                        "enum": [
                            "Repéré",
                            "À postuler",
                            "Postulé",
                            "Relance",
                            "Entretien",
                            "Refus",
                            "Offre",
                        ],
                    },
                    "notes": {"type": "string"},
                },
                "required": ["offre_id", "statut"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rediger_lettre",
            "description": "Rédige une lettre de motivation sourcée pour une offre.",
            "parameters": {
                "type": "object",
                "properties": {
                    "offre_id": {"type": "string"},
                    "consignes": {"type": "string"},
                },
                "required": ["offre_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verifier_lettre",
            "description": "Vérifie qu'aucune compétence inventée ne figure dans la lettre.",
            "parameters": {
                "type": "object",
                "properties": {"offre_id": {"type": "string"}},
                "required": ["offre_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "adapter_cv",
            "description": "Génère un CV DOCX adapté à l'offre et un rapport ATS, sans invention.",
            "parameters": {
                "type": "object",
                "properties": {"offre_id": {"type": "string"}},
                "required": ["offre_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lire_lettre",
            "description": (
                "Lit la lettre structurée d'une offre (blocs identifiés, version, nombre de mots)."
            ),
            "parameters": {
                "type": "object",
                "properties": {"offre_id": {"type": "string"}},
                "required": ["offre_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modifier_lettre",
            "description": (
                "Applique des opérations ciblées à la lettre structurée d'une offre "
                "(remplacer_texte, reecrire_bloc, inserer_bloc, supprimer_bloc, deplacer_bloc), "
                "archive la version précédente et re-rend JSON, Markdown et DOCX."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "offre_id": {"type": "string"},
                    "operations": {
                        "type": "array",
                        "description": (
                            "Opérations atomiques ; chacune est un objet avec une clé 'op' "
                            "et ses paramètres (bloc_id, ancien, nouveau, texte, type, "
                            "apres_bloc_id, position)."
                        ),
                        "items": {"type": "object"},
                    },
                },
                "required": ["offre_id", "operations"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "modifier_cv",
            "description": (
                "Applique des opérations ciblées au CV structuré d'une offre "
                "(activer_module, desactiver_module, reordonner_modules, modifier_element, "
                "modifier_titre), archive la version précédente et re-rend le DOCX."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "offre_id": {"type": "string"},
                    "operations": {
                        "type": "array",
                        "description": (
                            "Opérations atomiques ; chacune est un objet avec une clé 'op' "
                            "et ses paramètres (module_id, element_id, champs, titre, "
                            "module_ids)."
                        ),
                        "items": {"type": "object"},
                    },
                },
                "required": ["offre_id", "operations"],
            },
        },
    },
]

DESCRIPTION_RECHERCHER_OFFRES_LIVE = (
    "Recherche des offres en ligne (live) par mots-clés, contrat et ville. "
    "Par défaut, tous les contrats : utile pour une question factuelle. "
    "Pour une recherche de candidature, passe 'stage_ou_alternance'."
)


def outils_pour(repli_snapshot: bool = True) -> list[dict[str, Any]]:
    if repli_snapshot:
        return OUTILS
    return [
        (
            {
                **outil,
                "function": {
                    **outil["function"],
                    "description": DESCRIPTION_RECHERCHER_OFFRES_LIVE,
                },
            }
            if outil["function"]["name"] == "rechercher_offres"
            else outil
        )
        for outil in OUTILS
    ]


OUTILS_PAR_NOM: dict[str, Callable[..., dict[str, Any]]] = {
    "rechercher_offres": rechercher_offres,
    "rechercher_corpus": rechercher_corpus,
    "consulter_offre": consulter_offre,
    "scorer_matching": scorer_matching,
    "lire_suivi": lire_suivi,
    "mettre_a_jour_suivi": mettre_a_jour_suivi,
    "rediger_lettre": rediger_lettre,
    "verifier_lettre": verifier_lettre,
    "adapter_cv": adapter_cv,
    "lire_lettre": lire_lettre,
    "modifier_lettre": modifier_lettre,
    "modifier_cv": modifier_cv,
}


def executer(ctx: ContexteAgent, nom: str, arguments: dict[str, Any]) -> dict[str, Any]:
    outil = OUTILS_PAR_NOM.get(nom)
    if outil is None:
        return {"erreur": f"outil inconnu : {nom}"}
    try:
        return outil(ctx, **arguments)
    except TypeError as exc:
        return {"erreur": f"arguments invalides pour {nom} : {exc}"}
    except Exception as exc:  # noqa: BLE001 - l'agent doit voir l'erreur, pas planter
        return {"erreur": f"{type(exc).__name__} : {exc}"}
