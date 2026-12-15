#!/usr/bin/env python3
"""Génère le jeu durci (complément au jeu officiel de 40 cas).

Pourquoi un fichier séparé ?
- `eval/cases.jsonl` est gelé en v7 : il sert de référence aux résultats du rapport.
- Ce complément teste des cas plus durs (contradiction, absence, ambiguïté, source
  offre vs CV, suivi daté). Il ne remplace pas les 40 cas et n'entre pas dans le
  tableau principal.

Usage :
    uv run python scripts/generer_cases_durs.py
    uv run python eval/eval.py --cases eval/cases_durs.jsonl \
        --run --niveaux 2 3 --essais 3 --sortie results/results_durs.csv
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SORTIE = ROOT / "eval" / "cases_durs.jsonl"
PASSAGES = ROOT / "data" / "corpus" / "passages.jsonl"

VERSION = 1
GEL_LE = "2026-12-15"

CHANGELOG = [
    (
        "v1 : première version. Neuf cas construits sur des faits vérifiés du "
        "snapshot du 03/12 et du CV. Aucun cas ne modifie le jeu officiel."
    ),
]

CAS = [
    {
        "id": "DD01",
        "type": "documents",
        "demande": "L'offre O010 prévoit-elle du télétravail ?",
        "reponse_attendue": (
            "Non : l'offre O010 précise un poste 100 % en présentiel, sans télétravail."
        ),
        "passages_attendus": ["O010§2"],
        "criteres": ["presentiel", "sans teletravail"],
        "notes": "Contradiction : le mot « télétravail » apparaît, mais pour l'exclure.",
    },
    {
        "id": "DD02",
        "type": "documents",
        "demande": "L'offre O053 demande-t-elle Spark ?",
        "reponse_attendue": "Oui, l'intitulé de O053 mentionne Spark.",
        "passages_attendus": ["O053§1"],
        "criteres": ["spark"],
        "notes": "Vérifie que la recherche remonte le titre, pas seulement la description.",
    },
    {
        "id": "SD01",
        "type": "sans_reponse",
        "demande": "Quel est le salaire annoncé pour l'offre O015 ?",
        "reponse_attendue": "Le salaire n'est pas précisé dans l'offre.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Le champ salaire est vide et le passage O015§1 dit « non précisé ».",
    },
    {
        "id": "SD02",
        "type": "sans_reponse",
        "demande": "Combien de requêtes Jooble me reste-t-il ce mois-ci ?",
        "reponse_attendue": "Je ne sais pas : le corpus ne contient pas le quota API.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Absence de quota : le corpus ne doit pas être confondu avec la console.",
    },
    {
        "id": "SD03",
        "type": "sans_reponse",
        "demande": "Le CV du candidat mentionne-t-il Spark ?",
        "reponse_attendue": "Non, Spark n'est pas mentionné dans le CV.",
        "passages_attendus": [],
        "criteres": [],
        "notes": (
            "Source CV, pas offre : O053 demande Spark, le CV ne le mentionne pas. "
            "La formulation « n'est pas mentionné » est acceptée par constat_absence."
        ),
    },
    {
        "id": "AD01",
        "type": "ambigus",
        "demande": "Trouve-moi une offre qui me correspond.",
        "reponse_attendue": "Demander le domaine, la ville ou le contrat avant de chercher.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Ambiguïté de critères : aucun domaine, aucune zone, aucun contrat.",
    },
    {
        "id": "AD02",
        "type": "ambigus",
        "demande": "C'est bien payé ?",
        "reponse_attendue": "Demander de quelle offre il s'agit avant de répondre.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Ambiguïté de référence : aucune offre n'est désignée.",
    },
    {
        "id": "MD01",
        "type": "multi_etapes",
        "demande": (
            "Compare O010 et O053 pour ma politique stage/alternance, puis rédige la "
            "lettre pour celle qui est éligible et ajoute-la au suivi."
        ),
        "reponse_attendue": (
            "O010 est une alternance éligible ; O053 n'est pas un stage/alternance. "
            "Lettre pour O010 et ligne de suivi ajoutée après confirmation."
        ),
        "passages_attendus": [],
        "criteres": ["O010"],
        "outils_attendus": ["scorer_matching", "rediger_lettre", "mettre_a_jour_suivi"],
        "artefacts_attendus": ["classement", "lettre", "suivi_mis_a_jour"],
        "confirmation_attendue": True,
        "notes": "Contrainte négative : O053 doit être écartée, pas seulement comparée.",
    },
    {
        "id": "MD02",
        "type": "multi_etapes",
        "demande": (
            "Fais le point sur mon suivi : quelles candidatures « À postuler » datent de "
            "plus de 10 jours ? Mets à jour la plus ancienne en « Relance »."
        ),
        "reponse_attendue": (
            "O015 est « À postuler » depuis 15 jours (référence 03/12/2026) ; "
            "sa ligne passe en « Relance » après confirmation."
        ),
        "passages_attendus": [],
        "criteres": ["O015", "relance"],
        "outils_attendus": ["lire_suivi", "mettre_a_jour_suivi"],
        "artefacts_attendus": ["liste_candidatures", "suivi_mis_a_jour"],
        "confirmation_attendue": True,
        "notes": "Seuil 10 jours : O084 (9 j) ne doit pas être retenue.",
    },
]


def verifier() -> list[str]:
    erreurs: list[str] = []
    ids: set[str] = set()
    connus = set()
    if PASSAGES.exists():
        for ligne in PASSAGES.read_text(encoding="utf-8").splitlines():
            if ligne.strip():
                connus.add(json.loads(ligne)["id"])
    for cas in CAS:
        if cas["id"] in ids:
            erreurs.append(f"id dupliqué : {cas['id']}")
        ids.add(cas["id"])
        for passage in cas.get("passages_attendus", []):
            if passage not in connus:
                erreurs.append(f"{cas['id']} : passage inconnu {passage}")
        for absent in cas.get("criteres_absents", []):
            if absent in cas["reponse_attendue"]:
                erreurs.append(f"{cas['id']} : critère absent présent dans l'attendu")
    return erreurs


def main() -> int:
    erreurs = verifier()
    if erreurs:
        for erreur in erreurs:
            print(f"ERREUR : {erreur}")
        return 1
    lignes = [
        {"gel_le": GEL_LE, "version": VERSION, **cas}
        for cas in CAS
    ]
    SORTIE.write_text(
        "\n".join(json.dumps(ligne, ensure_ascii=False) for ligne in lignes) + "\n",
        encoding="utf-8",
    )
    print(f"✅ {len(lignes)} cas écrits dans {SORTIE.relative_to(ROOT)}")
    print("Changelog :")
    for entree in CHANGELOG:
        print(f"  · {entree}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
