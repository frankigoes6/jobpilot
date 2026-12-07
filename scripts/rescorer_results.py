#!/usr/bin/env python3
"""Renote un results.csv existant avec les règles d'évaluation courantes.

Utile quand seule la règle de notation change (pas les réponses) ou quand l'API
est indisponible : on relit les réponses archivées et on recalcule `succes`,
`abstention_correcte`, `exactitude_partielle`, etc.

    uv run python scripts/rescorer_results.py \
        --source results/archive/results_v3_nocache_2026-12-03.csv \
        --sortie results/results.csv
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import ROOT
from src.levels.common import extraire_citations
from src.schemas import Citation


def charger_harnais():
    spec = importlib.util.spec_from_file_location("eval_harness", ROOT / "eval" / "eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReponseArchivee:
    """Réponse reconstruite depuis une ligne de results.csv."""

    def __init__(
        self,
        texte: str,
        passages: list[str],
        citations: list[Citation],
    ) -> None:
        self.reponse = texte
        self.passages = passages
        self.citations = citations
        self.outils_appeles: list[str] = []
        self.artefacts: list[str] = []
        self.confirmation_demandee = False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--sortie", type=Path, default=ROOT / "results" / "results.csv")
    args = parser.parse_args()

    harnais = charger_harnais()
    cases = {cas["id"]: cas for cas in harnais.charger(harnais.CASES)}

    with args.source.open(newline="", encoding="utf-8") as handle:
        lignes = list(csv.DictReader(handle))

    resultats: list[dict] = []
    for ligne in lignes:
        cas = cases.get(ligne["cas_id"])
        if cas is None:
            print(f"❌ cas inconnu : {ligne['cas_id']}")
            return 1

        passages = [p for p in ligne.get("passages_obtenus", "").split(";") if p]
        texte = ligne.get("reponse", "")
        connus = set(passages)
        citations = [
            Citation(passage_id=identifiant)
            for identifiant in dict.fromkeys(extraire_citations(texte))
            if identifiant in connus
        ]
        metriques = harnais.evaluer(
            cas, ReponseArchivee(texte, passages, citations)
        )

        # La précision des citations n'est pas stockée séparément : on la
        # recalcule si possible, sinon on conserve la valeur d'origine.
        if metriques["citations_correctes"] is None and ligne.get("citations_correctes"):
            metriques["citations_correctes"] = float(ligne["citations_correctes"])

        resultats.append(
            {
                **ligne,
                **metriques,
                "notes": f"{metriques['notes']}; renoté v4 depuis {args.source.name}",
            }
        )

    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=harnais.COLONNES, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(resultats)

    for niveau in sorted({ligne["niveau"] for ligne in resultats}):
        sous_ensemble = [ligne for ligne in resultats if ligne["niveau"] == niveau]
        succes = sum(str(ligne["succes"]) == "1" for ligne in sous_ensemble)
        multi = sum(
            str(ligne["succes"]) == "1"
            for ligne in sous_ensemble
            if ligne["type_cas"] == "multi_etapes"
        )
        print(f"Niveau {niveau} : {succes}/{len(sous_ensemble)} succès, multi {multi}/10")

    print(f"✅ {len(resultats)} lignes renotées → {args.sortie}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
