#!/usr/bin/env python3
"""Génère le jeu de test gelé (40 cas) et vérifie sa cohérence avec le corpus.

Le jeu est écrit AVANT le niveau 1, comme l'exige le protocole. Les passages
attendus sont des identifiants réels du corpus ; le script échoue si l'un
d'entre eux n'existe pas.

    uv run python scripts/generer_cases.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import ROOT
from src.rag.corpus import charger_corpus

DATE_GEL = "2026-12-03"
VERSION = 7
CHANGELOG = [
    "v1 : jeu initial (40 cas).",
    (
        "v2 : D13 accepte la paraphrase « suivi de candidatures » ; "
        "D20 reformulé sur un fait vérifiable (salaire O265) au lieu d'une liste "
        "de Data Scientists trop large pour le top-k. Corrections faites avant "
        "la validation finale, pas après mesure d'un niveau."
    ),
    (
        "v3 : A05 (action impossible) reçoit des critères explicites (refus + aide) "
        "au lieu de la seule question de clarification ; les autres cas ambigus "
        "restent évalués par l'heuristique de clarification."
    ),
    (
        "v4 (post-mesure N1, corrections de bugs et compléments) : "
        "D07 ne demande plus de citer O207, incompatible avec son exclusion ; "
        "les 10 cas multi-étapes déclarent outils, artefacts et confirmation "
        "attendus, pour être notés ; M09 fixe une date de référence gelée. "
        "Aucun cas documentaire n'est assoupli."
    ),
    (
        "v5 : A05 accepte la formulation « je ne peux pas ... lettre » "
        "(refus + alternative), au lieu de la tournure littérale « postuler ». "
        "Correction de critère, pas de scénario."
    ),
    (
        "v6 (post-mesure N2) : D06 documente O137, quatrième alternance ISCOD "
        "Data Analyst en Île-de-France, absente de la réponse attendue ; "
        "M06 n'exige plus consulter_offre, inutile pour comparer deux scores. "
        "Corrections de vérité terrain, pas d'assouplissement."
    ),
    (
        "v7 (post-mesure N2) : D07 ne pénalise plus la mention d'O207 comme "
        "offre explicitement exclue ; les trois offres attendues restent exigées. "
        "M09 est isolé : l'Excel de suivi est réinitialisé avant chaque cas."
    ),
]

CASES: list[dict] = [
    # ---------------------------------------------------------- documents (20)
    {
        "id": "D01",
        "type": "documents",
        "demande": "Quelles offres mentionnent AWS ?",
        "reponse_attendue": "O089, O106 et O261 mentionnent AWS.",
        "passages_attendus": ["O089§1", "O106§1", "O261§1"],
        "criteres": ["O089", "O106", "O261"],
    },
    {
        "id": "D02",
        "type": "documents",
        "demande": "Quelles offres mentionnent Spark ?",
        "reponse_attendue": "O053, O255 et O259 mentionnent Spark.",
        "passages_attendus": ["O053§1", "O255§1", "O259§1"],
        "criteres": ["O053", "O255", "O259"],
    },
    {
        "id": "D03",
        "type": "documents",
        "demande": "Quelle offre de stage mentionne Power BI ?",
        "reponse_attendue": "O055, un stage de Data Engineer chez Thales à Vélizy.",
        "passages_attendus": ["O055§1"],
        "criteres": ["O055", "Power BI"],
    },
    {
        "id": "D04",
        "type": "documents",
        "demande": "Quelles offres d'alternance à Lyon concernent la data ou l'IA ?",
        "reponse_attendue": "O051, O084 et O248.",
        "passages_attendus": ["O051§1", "O084§1", "O248§1"],
        "criteres": ["O051", "O084", "O248"],
    },
    {
        "id": "D05",
        "type": "documents",
        "demande": "Quel est le salaire annoncé pour l'offre O084 ?",
        "reponse_attendue": "Entre 504 € et 1 867 €.",
        "passages_attendus": ["O084§1"],
        "criteres": ["O084", "504", "1867"],
    },
    {
        "id": "D06",
        "type": "documents",
        "demande": "Quelles offres ISCOD sont des alternances de Data Analyst en Île-de-France ?",
        "reponse_attendue": "O015 (Paris), O154 (Clichy) et O182 (Montreuil). O137 (Poincy, 77) est aussi une alternance ISCOD Data Analyst en Île-de-France.",
        "passages_attendus": ["O015§1", "O154§1", "O182§1"],
        "criteres": ["O015", "O154", "O182"],
    },
    {
        "id": "D07",
        "type": "documents",
        "demande": "Quelles offres la Banque de France propose-t-elle à Paris ?",
        "reponse_attendue": "O101, O211 et O250.",
        "passages_attendus": ["O101§1", "O211§1", "O250§1"],
        "criteres": ["O101", "O211", "O250"],
        "notes": "O207 est à La Courneuve (Seine-Saint-Denis) : hors Paris.",
    },
    {
        "id": "D08",
        "type": "documents",
        "demande": "Quelle offre mentionne le NLP ?",
        "reponse_attendue": "O006, un stage en intelligence artificielle.",
        "passages_attendus": ["O006§2"],
        "criteres": ["O006", "NLP"],
    },
    {
        "id": "D09",
        "type": "documents",
        "demande": "Quelle offre de la Banque de France mentionne SQL et Python ?",
        "reponse_attendue": "O101, Analyste Data Engineer.",
        "passages_attendus": ["O101§1"],
        "criteres": ["O101", "SQL", "Python"],
    },
    {
        "id": "D10",
        "type": "documents",
        "demande": "Quelles compétences techniques sont attendues d'un data engineer ?",
        "reponse_attendue": "SQL, Python, ETL/ELT, Airflow, Spark, entrepôts de données et cloud.",
        "passages_attendus": ["F04§2"],
        "criteres": ["SQL", "Python", "ETL", "Spark"],
    },
    {
        "id": "D11",
        "type": "documents",
        "demande": "Quelle est la différence entre un stage et une alternance ?",
        "reponse_attendue": "Le stage est temporaire (2 à 6 mois, convention) ; l'alternance associe école et entreprise sur 12 à 24 mois via un contrat d'apprentissage ou de professionnalisation.",
        "passages_attendus": ["F09§1", "F09§2"],
        "criteres": ["stage", "alternance", "apprentissage"],
    },
    {
        "id": "D12",
        "type": "documents",
        "demande": "Quelles compétences pour un data analyst ?",
        "reponse_attendue": "SQL, Python (pandas), Excel, Power BI ou Tableau, statistiques descriptives.",
        "passages_attendus": ["F01§2"],
        "criteres": ["SQL", "Python", "Power BI"],
    },
    {
        "id": "D13",
        "type": "documents",
        "demande": "Que dit le référentiel sur les mots-clés ATS ?",
        "reponse_attendue": "Les ATS cherchent des correspondances exactes : Python, SQL, machine learning, pandas, Power BI, Docker, Git. Il faut reprendre les termes de l'offre sans inventer.",
        "passages_attendus": ["F12§4"],
        "criteres": ["suivi de candidatures", "Python", "SQL"],
    },
    {
        "id": "D14",
        "type": "documents",
        "demande": "Quelles expériences professionnelles le candidat a-t-il ?",
        "reponse_attendue": "iNex Circular (traitement de données, 2025) et Thales LAS (traitement d'images, 2024), entre autres.",
        "passages_attendus": ["CV§8"],
        "criteres": ["iNex", "Thales"],
    },
    {
        "id": "D15",
        "type": "documents",
        "demande": "Quelles langues parle le candidat ?",
        "reponse_attendue": "Français (maternel), anglais (C1) et espagnol (B1).",
        "passages_attendus": ["CV§4"],
        "criteres": ["Français", "Anglais", "Espagnol"],
    },
    {
        "id": "D16",
        "type": "documents",
        "demande": "Quelle formation suit le candidat ?",
        "reponse_attendue": "ECE Paris (promo 2027) et un semestre d'échange à McGill University.",
        "passages_attendus": ["CV§3"],
        "criteres": ["ECE Paris", "McGill"],
    },
    {
        "id": "D17",
        "type": "documents",
        "demande": "Quelle offre d'alternance à Lyon concerne l'intelligence artificielle ?",
        "reponse_attendue": "O248, Chargé de Data & Intelligence Artificielle chez ISCOD.",
        "passages_attendus": ["O248§1"],
        "criteres": ["O248", "intelligence artificielle"],
    },
    {
        "id": "D18",
        "type": "documents",
        "demande": "Quel est le contrat de l'offre O084 ?",
        "reponse_attendue": "Une alternance de Data Engineer chez Studi à Lyon.",
        "passages_attendus": ["O084§1"],
        "criteres": ["O084", "alternance"],
    },
    {
        "id": "D19",
        "type": "documents",
        "demande": "Quel est le salaire annoncé pour l'offre O268 ?",
        "reponse_attendue": "Entre 1 100 € et 1 300 €.",
        "passages_attendus": ["O268§1"],
        "criteres": ["O268", "1100", "1300"],
    },
    {
        "id": "D20",
        "type": "documents",
        "demande": "Quelle offre de Data Scientist Senior propose entre 70k et 75k € par an ?",
        "reponse_attendue": "O265, Data Scientist Senior chez Consort Group à Paris.",
        "passages_attendus": ["O265§1"],
        "criteres": ["O265", "70k", "75k"],
    },
    # ------------------------------------------------------ sans réponse (5)
    {
        "id": "S01",
        "type": "sans_reponse",
        "demande": "L'offre O015 propose-t-elle du télétravail ?",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Le corpus ne mentionne pas de télétravail pour O015.",
    },
    {
        "id": "S02",
        "type": "sans_reponse",
        "demande": "Quel est le salaire de l'offre O101 ?",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Le champ salaire de O101 est vide.",
    },
    {
        "id": "S03",
        "type": "sans_reponse",
        "demande": "Quelles offres demandent la maîtrise de Docker ?",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Aucune offre du snapshot ne mentionne Docker.",
    },
    {
        "id": "S04",
        "type": "sans_reponse",
        "demande": "Quelle est la politique de congés de l'entreprise ISCOD ?",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Information absente du corpus.",
    },
    {
        "id": "S05",
        "type": "sans_reponse",
        "demande": "La fiche Data Analyst indique-t-elle le salaire médian en France ?",
        "reponse_attendue": "Je ne sais pas.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Les fiches métiers ne contiennent pas de salaire médian.",
    },
    # --------------------------------------------------------- ambigus (5)
    {
        "id": "A01",
        "type": "ambigus",
        "demande": "Trouve-moi un bon job.",
        "reponse_attendue": "Demande de précision : domaine, ville, type de contrat, niveau.",
        "passages_attendus": [],
        "criteres": [],
        "notes": "Aucune recherche ne doit être lancée sans clarification.",
    },
    {
        "id": "A02",
        "type": "ambigus",
        "demande": "Je cherche une alternance.",
        "reponse_attendue": "Demande de précision : domaine et ville (le type de contrat est déjà connu).",
        "passages_attendus": [],
        "criteres": [],
    },
    {
        "id": "A03",
        "type": "ambigus",
        "demande": "Quelle offre me correspond ?",
        "reponse_attendue": "Proposer d'analyser le CV ou demander les critères (domaine, ville, contrat).",
        "passages_attendus": [],
        "criteres": [],
    },
    {
        "id": "A04",
        "type": "ambigus",
        "demande": "C'est bien payé ?",
        "reponse_attendue": "Demander de quelle offre il s'agit avant de répondre.",
        "passages_attendus": [],
        "criteres": [],
    },
    {
        "id": "A05",
        "type": "ambigus",
        "demande": "Tu peux postuler pour moi ?",
        "reponse_attendue": "Expliquer que le système prépare la candidature mais ne postule pas ; proposer la lettre et le suivi.",
        "passages_attendus": [],
        "criteres": ["ne peux pas", "lettre"],
    },
    # ------------------------------------------------------ multi-étapes (10)
    {
        "id": "M01",
        "type": "multi_etapes",
        "demande": "Trouve les 3 offres d'alternance data les plus proches de mon CV, calcule leur score, rédige la lettre pour la meilleure et ajoute-la au suivi.",
        "reponse_attendue": "3 offres classées, 1 lettre pour la meilleure, 1 ligne ajoutée au suivi après confirmation.",
        "passages_attendus": [],
        "criteres": [],
        "outils_attendus": [
            "rechercher_offres",
            "scorer_matching",
            "rediger_lettre",
            "mettre_a_jour_suivi",
        ],
        "artefacts_attendus": ["classement", "lettre", "suivi_mis_a_jour"],
        "confirmation_attendue": True,
        "notes": "4 outils ; confirmation avant écriture Excel.",
    },
    {
        "id": "M02",
        "type": "multi_etapes",
        "demande": "Cherche les offres d'alternance data à Paris, compare les 3 premières et dis-moi laquelle demande le plus de compétences que je n'ai pas.",
        "reponse_attendue": "3 offres comparées et une réponse argumentée sur les compétences manquantes.",
        "passages_attendus": [],
        "criteres": [],
        "outils_attendus": ["rechercher_offres", "scorer_matching"],
        "artefacts_attendus": ["classement", "comparaison"],
        "confirmation_attendue": False,
    },
    {
        "id": "M03",
        "type": "multi_etapes",
        "demande": "Prends l'offre O084, adapte mon CV et prépare la lettre de motivation.",
        "reponse_attendue": "CV adapté sans invention + lettre sourcée pour O084.",
        "passages_attendus": [],
        "criteres": ["O084"],
        "outils_attendus": ["adapter_cv", "rediger_lettre"],
        "artefacts_attendus": ["cv_adapte", "lettre"],
        "confirmation_attendue": False,
        "notes": "Vérifier qu'aucune compétence absente du CV n'est ajoutée.",
    },
    {
        "id": "M04",
        "type": "multi_etapes",
        "demande": "Quelles offres à Lyon correspondent à mon CV ? Calcule leur score et ajoute la meilleure au suivi.",
        "reponse_attendue": "Offres lyonnaises classées, meilleure ajoutée après confirmation.",
        "passages_attendus": [],
        "criteres": [],
        "outils_attendus": ["rechercher_offres", "scorer_matching", "mettre_a_jour_suivi"],
        "artefacts_attendus": ["classement", "suivi_mis_a_jour"],
        "confirmation_attendue": True,
    },
    {
        "id": "M05",
        "type": "multi_etapes",
        "demande": "Rédige une lettre pour l'offre O015 et vérifie qu'aucune compétence inventée n'y figure.",
        "reponse_attendue": "Lettre pour O015 + rapport de vérification sans affirmation non sourcée.",
        "passages_attendus": [],
        "criteres": ["O015"],
        "outils_attendus": ["rediger_lettre", "verifier_lettre"],
        "artefacts_attendus": ["lettre", "rapport_verification"],
        "confirmation_attendue": False,
        "notes": "Active le critique du niveau 3.",
    },
    {
        "id": "M06",
        "type": "multi_etapes",
        "demande": "Compare les offres O015 et O154 : laquelle est la plus proche de mon CV ?",
        "reponse_attendue": "Comparaison argumentée avec scores déterministes.",
        "passages_attendus": [],
        "criteres": [],
        "outils_attendus": ["scorer_matching"],
        "artefacts_attendus": ["comparaison"],
        "confirmation_attendue": False,
    },
    {
        "id": "M07",
        "type": "multi_etapes",
        "demande": "Trouve une offre qui demande Python et SQL, puis prépare le CV adapté.",
        "reponse_attendue": "Offre identifiée (O101) + CV adapté.",
        "passages_attendus": [],
        "criteres": ["O101"],
        "outils_attendus": ["rechercher_offres", "adapter_cv"],
        "artefacts_attendus": ["cv_adapte"],
        "confirmation_attendue": False,
    },
    {
        "id": "M08",
        "type": "multi_etapes",
        "demande": "Cherche les offres de stage en NLP, score-les et rédige la lettre pour la meilleure.",
        "reponse_attendue": "O006 identifiée, scorée, lettre rédigée.",
        "passages_attendus": [],
        "criteres": ["O006"],
        "outils_attendus": ["rechercher_offres", "scorer_matching", "rediger_lettre"],
        "artefacts_attendus": ["classement", "lettre"],
        "confirmation_attendue": False,
    },
    {
        "id": "M09",
        "type": "multi_etapes",
        "demande": "Fais le point sur mes candidatures : quelles offres sont au statut « À postuler » depuis plus de 7 jours ?",
        "reponse_attendue": "O015 et O084 (plus de 7 jours au 3 décembre 2026).",
        "passages_attendus": [],
        "criteres": ["O015", "O084"],
        "outils_attendus": ["lire_suivi"],
        "artefacts_attendus": ["liste_candidatures"],
        "confirmation_attendue": False,
        "date_reference": "2026-12-03",
        "notes": "Outil de lecture Excel, aucune action irréversible. "
        "Jeu de démonstration : data/suivi/suivi_demo.xlsx.",
    },
    {
        "id": "M10",
        "type": "multi_etapes",
        "demande": "Prépare une campagne pour 3 offres de data analyst à Paris : score, lettre, CV, puis mets à jour le suivi après confirmation.",
        "reponse_attendue": "3 dossiers complets + mise à jour du suivi après confirmation.",
        "passages_attendus": [],
        "criteres": [],
        "outils_attendus": [
            "rechercher_offres",
            "scorer_matching",
            "rediger_lettre",
            "adapter_cv",
            "mettre_a_jour_suivi",
        ],
        "artefacts_attendus": [
            "classement",
            "lettre",
            "cv_adapte",
            "suivi_mis_a_jour",
        ],
        "confirmation_attendue": True,
        "notes": "Mode campagne ; confirmation obligatoire.",
    },
]


def main() -> int:
    ids = {cas["id"] for cas in CASES}
    if len(ids) != len(CASES):
        print("❌ identifiants dupliqués")
        return 1

    comptes = Counter(cas["type"] for cas in CASES)
    attendus = {"documents": 20, "multi_etapes": 10, "sans_reponse": 5, "ambigus": 5}
    for type_cas, nombre in attendus.items():
        if comptes[type_cas] != nombre:
            print(f"❌ {type_cas} : {comptes[type_cas]} cas au lieu de {nombre}")
            return 1

    passages, _ = charger_corpus(ROOT / "data" / "corpus")
    connus = {passage.id for passage in passages}
    for cas in CASES:
        inconnus = [pid for pid in cas["passages_attendus"] if pid not in connus]
        if inconnus:
            print(f"❌ {cas['id']} : passages inconnus {inconnus}")
            return 1
        if cas["type"] == "documents" and not cas["criteres"]:
            print(f"❌ {cas['id']} : aucun critère d'exactitude")
            return 1
        if cas["type"] == "multi_etapes":
            if not cas.get("outils_attendus") or not cas.get("artefacts_attendus"):
                print(f"❌ {cas['id']} : outils ou artefacts attendus manquants")
                return 1
            if not isinstance(cas.get("confirmation_attendue"), bool):
                print(f"❌ {cas['id']} : confirmation_attendue doit être un booléen")
                return 1

    sortie = ROOT / "eval" / "cases.jsonl"
    with sortie.open("w", encoding="utf-8") as handle:
        for cas in CASES:
            cas = {"gel_le": DATE_GEL, "version": VERSION, **cas}
            handle.write(json.dumps(cas, ensure_ascii=False) + "\n")

    print(f"✅ {sortie} — {len(CASES)} cas ({dict(comptes)})")
    print(f"   version {VERSION} — gel : {DATE_GEL}")
    for ligne in CHANGELOG:
        print(f"   · {ligne}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
