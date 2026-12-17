from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from docx import Document
from openpyxl import Workbook, load_workbook

from src.citations import extraire_citations
from src.config import ROOT, settings
from src.cv import normaliser_cv_markdown, passages_cv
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
    _codes: list[str] = field(default_factory=list, repr=False)
    _bm25: BM25 | None = field(default=None, repr=False)
    _cache_outils: dict[str, dict[str, Any]] = field(default_factory=dict, repr=False)
    _ajouts_live: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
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
        reasoning_effort="low",
        tags={"outil": "rediger_lettre", "offre": code},
    )
    if not resultat.text.strip():
        return {
            "erreur": (
                "réponse vide : le budget de tokens a été consommé par le "
                f"raisonnement (finish_reason={resultat.finish_reason})."
            )
        }

    dossier = ctx.sortie_dir / "lettres"
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / f"{code}_lettre.md"
    chemin.write_text(
        f"# Lettre - {code} - {offre.titre}\n\n{resultat.text}\n",
        encoding="utf-8",
    )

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
        "citations": citations,
        "citations_inconnues": [
            identifiant
            for identifiant in dict.fromkeys(extraire_citations(resultat.text))
            if identifiant not in connus
        ],
        "lettre": resultat.text,
        "tronquee": resultat.finish_reason == "length",
        "artefacts": ["lettre"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


def verifier_lettre(ctx: ContexteAgent, offre_id: str) -> dict[str, Any]:
    if ctx.client is None:
        return {"erreur": "client LLM indisponible"}
    code = ctx.resoudre(offre_id)
    if code is None:
        return {"erreur": f"offre inconnue : {offre_id}"}
    chemin = ctx.sortie_dir / "lettres" / f"{code}_lettre.md"
    if not chemin.exists():
        return {"erreur": f"lettre absente : {chemin}. Appelle rediger_lettre d'abord."}

    lettre = chemin.read_text(encoding="utf-8")
    cle = f"verif:{code}:{hashlib.sha256(lettre.encode()).hexdigest()[:12]}"
    if cle in ctx._cache_outils:
        return ctx._cache_outils[cle]

    # 1) Contrôle déterministe : les citations existent-elles ?
    citations = list(dict.fromkeys(extraire_citations(lettre)))
    passages_par_id = {p.id: p for p in ctx.passages}
    problemes = [
        f"citation inconnue : {identifiant}"
        for identifiant in citations
        if identifiant not in passages_par_id
    ]
    extraits = "\n\n".join(
        f"[{identifiant}] {passages_par_id[identifiant].texte[:700]}"
        for identifiant in citations
        if identifiant in passages_par_id
    )

    # 2) Contrôle LLM compact : uniquement les passages cités et les compétences du CV.
    prompt = f"""Vérifie la lettre. Réponds uniquement en JSON compact, sans texte autour.

COMPÉTENCES DU CV : {", ".join(ctx.profil.competences) or "aucune"}

PASSAGES CITÉS :
{extraits or "aucun"}

LETTRE :
{lettre}

Contrôle deux points :
1. chaque citation [X§n] soutient-elle la phrase où elle apparaît ?
2. chaque compétence ou expérience affirmée est-elle dans le CV ou les passages cités ?
Réponds : {{"verdict": "ok" ou "corriger", "problemes": ["..."]}}"""

    verdict: dict[str, Any] = {"verdict": "ok", "problemes": []}
    try:
        resultat = ctx.client.chat(
            [
                {"role": "system", "content": "Tu es un critique factuel. JSON uniquement."},
                {"role": "user", "content": prompt},
            ],
            max_tokens=min(settings.max_tokens_critic, 2500),
            reasoning_effort="low",
            response_format={"type": "json_object"},
            tags={"outil": "verifier_lettre", "offre": code},
        )
        if resultat.text.strip():
            charge = json.loads(resultat.text)
            if isinstance(charge, dict):
                verdict = charge
        else:
            problemes.append("critique LLM indisponible (réponse vide)")
    except json.JSONDecodeError as exc:
        problemes.append(f"critique LLM illisible : {exc}")
    except Exception as exc:  # noqa: BLE001 - le rapport doit être produit malgré tout
        problemes.append(f"critique LLM en échec : {type(exc).__name__}")

    problemes = list(
        dict.fromkeys(problemes + [str(p) for p in (verdict.get("problemes") or [])])
    )
    verdict["problemes"] = problemes
    if problemes:
        verdict["verdict"] = "corriger"

    dossier = ctx.sortie_dir / "lettres"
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
        "chemin": str(rapport),
        "citations_verifiees": citations,
        "artefacts": ["rapport_verification"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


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
    sections = _sections_texte(texte_cv)
    competences_offre = extraire_competences(f"{offre.titre} {offre.description}")
    competences_cv = set(ctx.profil.competences)
    presentes = sorted(competences_offre & competences_cv)
    absentes = sorted(competences_offre - competences_cv)

    # Réordonnancement : les compétences utiles à l'offre passent en premier.
    if "Compétences" in sections:
        sections["Compétences"] = sorted(
            sections["Compétences"],
            key=lambda ligne: not any(
                _mot_present(mot, ligne) for mot in competences_offre
            ),
        )

    document = Document()
    document.add_heading(f"{ctx.profil.nom or 'Candidat'} - CV adapté", level=0)
    contact = sections.get("Contacts", [])
    if contact:
        document.add_paragraph(" - ".join(contact[:2]))

    for nom, lignes in sections.items():
        if nom in ("Contacts", "presentation"):
            continue
        document.add_heading(nom, level=1)
        for ligne in lignes:
            document.add_paragraph(ligne, style="List Bullet" if nom == "Compétences" else None)

    dossier = ctx.sortie_dir / "cv"
    dossier.mkdir(parents=True, exist_ok=True)
    docx_path = dossier / f"{code}_cv_adapte.docx"
    document.save(docx_path)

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
        "rapport_ats": str(rapport),
        "competences_presentes": presentes,
        "competences_absentes": absentes,
        "artefacts": ["cv_adapte"],
    }
    ctx._cache_outils[cle] = sortie
    return sortie


def _mot_present(mot: str, texte: str) -> bool:
    return normaliser(mot) in normaliser(texte)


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
