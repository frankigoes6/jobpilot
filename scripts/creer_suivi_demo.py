#!/usr/bin/env python3
"""Crée l'Excel de suivi de démonstration, à dates gelées.

Le cas M09 demande « quelles offres sont au statut À postuler depuis plus de
7 jours ? ». Sans date de référence fixe, la réponse changerait chaque jour.
Ce fichier fournit donc un jeu stable au 3 décembre 2026 :

- O015 : À postuler depuis 15 jours  → doit apparaître
- O084 : À postuler depuis 9 jours   → doit apparaître
- O053 : À postuler depuis 7 jours   → ne doit PAS apparaître (strictement > 7)
- O101 : À postuler depuis 4 jours   → ne doit pas apparaître
- O248 : À postuler depuis 2 jours   → ne doit pas apparaître

    uv run python scripts/creer_suivi_demo.py
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openpyxl import Workbook
from openpyxl.styles import Font

from src.config import ROOT

DATE_REFERENCE = date(2026, 12, 3)

LIGNES = [
    # (offre, entreprise, poste, ville, statut, ajoutée il y a N jours, notes)
    ("O055", "Thales", "Stage Data Engineer Power BI", "Vélizy-Villacoublay", "Postulé", 23, "Relance envoyée"),
    ("O015", "ISCOD", "Alternance Data Analyst", "Paris", "À postuler", 15, "À traiter en priorité"),
    ("O084", "Studi", "Alternance Data Engineer", "Lyon", "À postuler", 9, "Salaire 504–1 867 €"),
    ("O006", "LNE", "Stage Intelligence Artificielle / NLP", "Paris", "Refus", 13, "Réponse négative"),
    ("O268", "AlumnForce", "Stage Product Builder IA SQL LLM", "Paris", "Entretien", 7, "Entretien le 8/12"),
    ("O053", "Ingeniance", "Data Engineer Python / Spark", "Paris", "À postuler", 7, "Exactement 7 jours"),
    ("O101", "Banque de France", "Analyste Data Engineer (SQL Python R)", "Paris", "À postuler", 4, ""),
    ("O248", "ISCOD", "Alternance Chargé Data & IA", "Lyon", "À postuler", 2, ""),
    ("O265", "Consort Group", "Data Scientist Senior", "Paris", "Repéré", 1, "Salaire 70–75 k€"),
]

COLONNES = [
    ("date_ajout", 14),
    ("offre_id", 10),
    ("entreprise", 18),
    ("poste", 42),
    ("ville", 22),
    ("statut", 12),
    ("date_maj", 14),
    ("notes", 28),
]


def main() -> int:
    sortie = ROOT / "data" / "suivi" / "suivi_demo.xlsx"
    sortie.parent.mkdir(parents=True, exist_ok=True)

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Suivi"

    for colonne, (nom, largeur) in enumerate(COLONNES, start=1):
        cellule = feuille.cell(row=1, column=colonne, value=nom)
        cellule.font = Font(bold=True)
        feuille.column_dimensions[cellule.column_letter].width = largeur

    for ligne, (offre, entreprise, poste, ville, statut, anciennete, notes) in enumerate(
        LIGNES, start=2
    ):
        date_ajout = DATE_REFERENCE - timedelta(days=anciennete)
        valeurs = (
            date_ajout,
            offre,
            entreprise,
            poste,
            ville,
            statut,
            date_ajout,
            notes,
        )
        for colonne, valeur in enumerate(valeurs, start=1):
            cellule = feuille.cell(row=ligne, column=colonne, value=valeur)
            if colonne in (1, 7):
                cellule.number_format = "yyyy-mm-dd"

    feuille.freeze_panes = "A2"
    feuille.auto_filter.ref = f"A1:{feuille.cell(row=len(LIGNES) + 1, column=len(COLONNES)).coordinate}"

    meta = classeur.create_sheet("_meta")
    meta["A1"] = "date_reference"
    meta["B1"] = DATE_REFERENCE
    meta["B1"].number_format = "yyyy-mm-dd"
    meta["A2"] = "objet"
    meta["B2"] = "Jeu de démonstration pour le cas M09 (gelé pour l'évaluation)."
    meta["A3"] = "regle"
    meta["B3"] = "Compter les statuts « À postuler » dont date_ajout < date_reference − 7 jours."

    classeur.save(sortie)
    print(f"✅ {sortie} — {len(LIGNES)} candidatures, référence {DATE_REFERENCE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
