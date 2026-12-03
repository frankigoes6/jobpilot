#!/usr/bin/env python3
"""Harnais d'évaluation — recalcule chaque chiffre du rapport.

Protocole :
- le jeu de 40 cas est gelé AVANT le niveau 1 (eval/cases.jsonl) ;
- chaque essai écrit une ligne dans results/results.csv ;
- les réponses LLM sont mises en cache, donc un second passage ne consomme rien.

Usage :
    uv run python eval/eval.py --dry-run
    uv run python eval/eval.py --run --niveaux 0 1
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "eval" / "cases.jsonl"
CASES_EXEMPLE = ROOT / "eval" / "cases.example.jsonl"
SORTIE = ROOT / "results" / "results.csv"

TYPES_ATTENDUS = {
    "documents": 20,
    "multi_etapes": 10,
    "sans_reponse": 5,
    "ambigus": 5,
}

COLONNES = [
    "run_id",
    "date",
    "niveau",
    "cas_id",
    "type_cas",
    "essai",
    "modele",
    "session_id",
    "reponse",
    "passages_attendus",
    "passages_obtenus",
    "recall_at_5",
    "recall_at_10",
    "citations_correctes",
    "fidele",
    "abstention_correcte",
    "succes",
    "tokens_in",
    "tokens_out",
    "cout_liste_usd",
    "allowance_usd",
    "cache_hit",
    "latence_s",
    "notes",
]

CHAMPS = ("id", "type", "demande", "reponse_attendue", "passages_attendus")


def charger(cases_path: Path) -> list[dict]:
    if not cases_path.exists():
        return []
    lignes = []
    for numero, ligne in enumerate(cases_path.read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip():
            continue
        try:
            lignes.append(json.loads(ligne))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{cases_path}:{numero} JSON invalide — {exc}") from exc
    return lignes


def valider(cases: list[dict]) -> list[str]:
    erreurs: list[str] = []
    ids: set[str] = set()
    for cas in cases:
        manquants = [champ for champ in CHAMPS if champ not in cas]
        if manquants:
            erreurs.append(f"{cas.get('id', '?')} : champs manquants {manquants}")
        if cas.get("id") in ids:
            erreurs.append(f"id dupliqué : {cas.get('id')}")
        ids.add(cas.get("id"))
        if cas.get("type") not in TYPES_ATTENDUS:
            erreurs.append(f"{cas.get('id')} : type inconnu {cas.get('type')!r}")
    return erreurs


def initialiser_csv(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerow(COLONNES)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument("--niveaux", nargs="*", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    console = Console()
    chemin = args.cases
    if not chemin.exists() and chemin == CASES:
        chemin = CASES_EXEMPLE
        console.print(f"[yellow]cases.jsonl absent — validation de {CASES_EXEMPLE.name}[/]")

    cases = charger(chemin)
    erreurs = valider(cases)
    compte = Counter(cas.get("type") for cas in cases)

    table = Table(title=f"Jeu de test — {chemin.name} ({len(cases)} cas)")
    table.add_column("Type")
    table.add_column("Attendu", justify="right")
    table.add_column("Présent", justify="right")
    table.add_column("Statut")
    for type_cas, attendu in TYPES_ATTENDUS.items():
        present = compte.get(type_cas, 0)
        statut = "[green]ok[/]" if present == attendu else "[yellow]à compléter[/]"
        table.add_row(type_cas, str(attendu), str(present), statut)
    console.print(table)

    if erreurs:
        console.print("[red]Erreurs de structure :[/]")
        for erreur in erreurs:
            console.print(f"  - {erreur}")
        return 1

    total = sum(TYPES_ATTENDUS.values())
    if len(cases) != total:
        console.print(
            f"[yellow]⚠️ {len(cases)} cas présents sur {total} attendus.[/] "
            "Le jeu doit être gelé avant le niveau 1."
        )

    initialiser_csv(args.sortie)
    console.print(f"CSV prêt : {args.sortie}")

    if args.dry_run:
        console.print("[green]✅ validation terminée (dry-run).[/]")
        return 0

    if not cases:
        console.print("[red]Aucun cas à exécuter.[/]")
        return 1

    console.print(
        "[yellow]Les runners des niveaux 0 à 3 ne sont pas encore branchés "
        "(lot 2/3). Le harnais, les colonnes et le cache sont prêts.[/]"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
