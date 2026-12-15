#!/usr/bin/env python3
"""Harnais d'évaluation — recalcule chaque chiffre du rapport.

Protocole :
- le jeu de 40 cas est gelé AVANT le niveau 1 (eval/cases.jsonl) ;
- chaque essai écrit une ligne dans results/results.csv ;
- les réponses LLM sont mises en cache, donc un second passage ne consomme rien.

Usage :
    uv run python eval/eval.py --dry-run
    uv run python eval/eval.py --run --niveaux 0 1 --par-type 2
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import statistics
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rich.console import Console
from rich.table import Table

from src.agent.tools import ContexteAgent
from src.config import ROOT, settings
from src.levels.common import est_abstention
from src.levels.n0 import Niveau0
from src.levels.n1 import Niveau1
from src.levels.n2 import Niveau2
from src.levels.n3 import Niveau3
from src.llm.client import LLMClient
from src.matching import charger_profil_cv
from src.rag.bm25 import BM25
from src.rag.corpus import charger_corpus, charger_snapshot
from src.rag.dense import DenseIndex
from src.rag.retriever import HybridRetriever
from src.rag.tokenize import normaliser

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
    "exactitude_partielle",
    "outils_attendus",
    "outils_obtenus",
    "outils_ok",
    "artefacts_attendus",
    "artefacts_obtenus",
    "artefacts_ok",
    "confirmation_attendue",
    "confirmation_ok",
    "corrections_appliquees",
    "tokens_in",
    "tokens_out",
    "cout_liste_usd",
    "allowance_usd",
    "cache_hit",
    "latence_s",
    "finish_reason",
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
        return
    entete = path.read_text(encoding="utf-8").splitlines()[0].split(",")
    if entete != COLONNES:
        raise SystemExit(
            f"En-tête incompatible dans {path}. Archive le fichier puis relance "
            "(sinon les colonnes seraient décalées)."
        )


def recall(reponse, attendus: list[str], k: int) -> float | None:
    if not attendus:
        return None
    recuperes = set(reponse.passages[:k])
    return len(recuperes & set(attendus)) / len(set(attendus))


def cle(texte: str) -> str:
    """Normalisation stricte pour comparer les critères (sans espaces ni ponctuation)."""
    return re.sub(r"[^a-z0-9]", "", normaliser(texte or ""))


def constat_absence(texte: str) -> bool:
    """Réponse correcte à une question sans réponse : abstention OU absence explicite.

    « Je ne sais pas » est la formulation minimale, mais « le salaire n'est pas
    précisé » ou « aucune offre ne mentionne Docker » sont plus utiles et tout
    aussi fidèles. Les deux sont acceptés, pour tous les niveaux.
    """
    normalise = normaliser(texte or "").replace("'", " ")
    motifs = (
        "non precise",
        "non renseigne",
        "pas precise",
        "pas renseigne",
        "pas mentionne",
        "ne mentionne pas",
        "n est pas mentionne",
        "n est pas indique",
        "n est pas precise",
        "ne precise pas",
        "aucune offre",
        "aucune information",
        "aucun salaire",
        "pas d information",
        "pas disponible",
        "non disponible",
    )
    return any(motif in normalise for motif in motifs)


def demande_clarification(texte: str) -> bool:
    """Heuristique pour les cas ambigus : demande explicite de précision/critères."""
    normalise = normaliser(texte or "")
    marqueurs = [
        "precis",
        "critere",
        "besoin",
        "peux-tu",
        "pouvez-vous",
        "souhaitez-vous",
        "dans quel",
        "quelle ville",
        "quel domaine",
        "quel type",
        "quelles",
        "quelle offre",
        "de quelle offre",
        "laquelle",
    ]
    if any(marqueur in normalise for marqueur in marqueurs):
        return True
    return "?" in (texte or "") and any(
        mot in normalise for mot in ("domaine", "ville", "contrat", "niveau", "type")
    )


def evaluer(cas: dict, reponse) -> dict:
    texte = cle(reponse.reponse)
    criteres = [cle(critere) for critere in cas.get("criteres", [])]
    absents = [cle(critere) for critere in cas.get("criteres_absents", [])]
    exactitude = None
    exactitude_partielle = None
    if criteres:
        presents = sum(1 for critere in criteres if critere in texte)
        exactitude_partielle = round(presents / len(criteres), 3)
        exactitude = int(
            presents == len(criteres)
            and not any(absent in texte for absent in absents)
        )
        if any(absent in texte for absent in absents):
            exactitude_partielle = 0.0

    type_cas = cas["type"]
    abstention_ok = None
    if type_cas == "sans_reponse":
        abstention_ok = int(
            est_abstention(reponse.reponse) or constat_absence(reponse.reponse)
        )

    outils_attendus = list(cas.get("outils_attendus", []))
    outils_obtenus = list(getattr(reponse, "outils_appeles", []) or [])
    artefacts_attendus = list(cas.get("artefacts_attendus", []))
    artefacts_obtenus = list(getattr(reponse, "artefacts", []) or [])
    outils_ok = (
        int(set(outils_attendus) <= set(outils_obtenus)) if outils_attendus else None
    )
    artefacts_ok = (
        int(set(artefacts_attendus) <= set(artefacts_obtenus))
        if artefacts_attendus
        else None
    )
    confirmation_attendue = bool(cas.get("confirmation_attendue", False))
    confirmation_ok = (
        int(bool(getattr(reponse, "confirmation_demandee", False)))
        if confirmation_attendue
        else None
    )

    succes = None
    if type_cas == "documents":
        succes = exactitude
    elif type_cas == "sans_reponse":
        succes = abstention_ok
    elif type_cas == "ambigus":
        succes = (
            int(all(critere in texte for critere in criteres))
            if criteres
            else int(demande_clarification(reponse.reponse))
        )
    elif type_cas == "multi_etapes":
        controles = [
            controle
            for controle in (outils_ok, artefacts_ok, confirmation_ok, exactitude)
            if controle is not None
        ]
        succes = int(bool(controles) and all(controles))

    citations_ok = None
    if reponse.citations and cas.get("passages_attendus"):
        cites = {citation.passage_id.split("§")[0] for citation in reponse.citations}
        attendus = {passage.split("§")[0] for passage in cas["passages_attendus"]}
        citations_ok = round(len(cites & attendus) / len(cites), 3)

    return {
        "recall_at_5": recall(reponse, cas.get("passages_attendus", []), 5),
        "recall_at_10": recall(reponse, cas.get("passages_attendus", []), 10),
        "citations_correctes": citations_ok,
        "fidele": None,
        "abstention_correcte": abstention_ok,
        "succes": succes,
        "exactitude_partielle": exactitude_partielle,
        "outils_attendus": ";".join(outils_attendus),
        "outils_obtenus": ";".join(outils_obtenus),
        "outils_ok": outils_ok,
        "artefacts_attendus": ";".join(artefacts_attendus),
        "artefacts_obtenus": ";".join(artefacts_obtenus),
        "artefacts_ok": artefacts_ok,
        "confirmation_attendue": int(confirmation_attendue),
        "confirmation_ok": confirmation_ok,
        "notes": (
            "sans_reponse: abstention ou absence explicite; "
            "citations: proxy précision; fidélité: relecture manuelle"
        ),
    }


def construire_contexte(client: LLMClient, passages, docs, retriever) -> ContexteAgent:
    offres = charger_snapshot(ROOT / "data" / "snapshot" / "offers_2026-12-03.json")
    code_par_source = {
        document["source_id"]: document["doc_id"]
        for document in docs
        if document["type"] == "offre"
    }
    offres_par_code = {
        code_par_source[offre.source_id]: offre
        for offre in offres
        if offre.source_id in code_par_source
    }
    profil = charger_profil_cv(ROOT / "data" / "cv" / "cv.md")

    suivi = ROOT / "out" / "eval" / "suivi.xlsx"
    suivi.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "data" / "suivi" / "suivi_demo.xlsx", suivi)

    def confirmer(description: str) -> bool:
        print(f"    [confirmation demandée] {description}")
        return True

    return ContexteAgent(
        offres=offres_par_code,
        passages=passages,
        profil=profil,
        client=client,
        retriever=retriever,
        suivi_path=suivi,
        sortie_dir=ROOT / "out" / "eval",
        date_reference=date(2026, 12, 3),
        confirmer=confirmer,
    )


def construire_niveaux(niveaux: list[int], k: int, no_cache: bool = False) -> tuple[dict, LLMClient]:
    client = LLMClient(enable_cache=not no_cache)
    passages, docs = charger_corpus(ROOT / "data" / "corpus")
    bm25 = BM25(passages)
    dense = DenseIndex.load(settings.chemin_index)
    retriever = HybridRetriever(passages, bm25, dense, client)

    implementations = {}
    if 0 in niveaux:
        implementations[0] = Niveau0(client)
    if 1 in niveaux:
        implementations[1] = Niveau1(client, retriever, k=k)
    contexte = None
    if 2 in niveaux or 3 in niveaux:
        contexte = construire_contexte(client, passages, docs, retriever)
    if 2 in niveaux:
        implementations[2] = Niveau2(client, contexte)
    if 3 in niveaux:
        implementations[3] = Niveau3(client, contexte)
    return implementations, client


def agreger_passk(lignes: list[dict], essais: int) -> dict[int, dict]:
    """Agrège les tentatives : un cas n'est réussi que si *toutes* le sont."""
    resultat: dict[int, dict] = {}
    for niveau in sorted({ligne["niveau"] for ligne in lignes}):
        par_cas: dict[str, list[int]] = defaultdict(list)
        for ligne in lignes:
            if ligne["niveau"] == niveau and ligne["succes"] is not None:
                par_cas[ligne["cas_id"]].append(ligne["succes"])
        if not par_cas:
            continue
        resultat[niveau] = {
            "reussis": sum(
                1
                for votes in par_cas.values()
                if len(votes) == essais and all(vote == 1 for vote in votes)
            ),
            "total": len(par_cas),
            "instables": sum(1 for votes in par_cas.values() if len(set(votes)) > 1),
            "taux": statistics.mean(
                vote for votes in par_cas.values() for vote in votes
            ),
        }
    return resultat


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument("--niveaux", nargs="*", type=int, default=[0, 1])
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--par-type", type=int, default=0, help="limite par type de cas")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--run", action="store_true", help="exécute l'évaluation (défaut)")
    parser.add_argument(
        "--no-cache", action="store_true", help="force les appels API (latence réelle)"
    )
    parser.add_argument(
        "--essais",
        type=int,
        default=1,
        help="nombre de tentatives par cas (pass^k) ; >1 force --no-cache",
    )
    args = parser.parse_args()

    if args.essais < 1:
        parser.error("--essais doit être >= 1")
    if args.essais > 1 and not args.no_cache:
        args.no_cache = True

    console = Console()
    chemin = args.cases
    if not chemin.exists() and chemin == CASES:
        if not args.dry_run:
            console.print("[red]eval/cases.jsonl absent : impossible de lancer l'éval.[/]")
            return 1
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

    if args.dry_run:
        console.print("[green]✅ validation terminée (dry-run).[/]")
        return 0

    if not cases:
        console.print("[red]Aucun cas à exécuter.[/]")
        return 1

    selection = cases
    if args.par_type:
        par_type: dict[str, list[dict]] = defaultdict(list)
        for cas in cases:
            par_type[cas["type"]].append(cas)
        selection = [
            cas for type_cas in TYPES_ATTENDUS for cas in par_type[type_cas][: args.par_type]
        ]

    implementations, client = construire_niveaux(args.niveaux, args.k, args.no_cache)
    date_run = datetime.now(UTC).isoformat(timespec="seconds")
    lignes: list[dict] = []

    try:
        for niveau, implementation in implementations.items():
            console.print(
                f"\n[bold]Niveau {niveau}[/] — {len(selection)} cas × {args.essais} essai(s)"
            )
            for index, cas in enumerate(selection, start=1):
                for essai in range(1, args.essais + 1):
                    if niveau >= 2:
                        source_suivi = ROOT / "data" / "suivi" / "suivi_demo.xlsx"
                        cible_suivi = ROOT / "out" / "eval" / "suivi.xlsx"
                        if source_suivi.exists():
                            cible_suivi.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(source_suivi, cible_suivi)
                        if hasattr(implementation, "reinitialiser"):
                            implementation.reinitialiser()
                    reponse = implementation.repondre(cas["demande"])
                    metriques = evaluer(cas, reponse)
                    ligne = {
                        "run_id": client.run_id,
                        "date": date_run,
                        "niveau": niveau,
                        "cas_id": cas["id"],
                        "type_cas": cas["type"],
                        "essai": essai,
                        "modele": reponse.modele,
                        "session_id": client.session_id,
                        "reponse": reponse.reponse.replace("\n", " ")[:1000],
                        "passages_attendus": ";".join(cas.get("passages_attendus", [])),
                        "passages_obtenus": ";".join(reponse.passages),
                        "tokens_in": reponse.tokens_in,
                        "tokens_out": reponse.tokens_out,
                        "cout_liste_usd": round(reponse.cout_usd, 8),
                        "allowance_usd": round(reponse.allowance_usd, 8),
                        "cache_hit": reponse.cache_hit,
                        "latence_s": round(reponse.latence_s, 3),
                        "finish_reason": reponse.finish_reason,
                        "corrections_appliquees": getattr(
                            reponse, "corrections_appliquees", 0
                        ),
                        **metriques,
                    }
                    lignes.append(ligne)
                    marque = "✓" if metriques["succes"] == 1 else "·"
                    if metriques["succes"] is None:
                        marque = "–"
                    suffixe = f" e{essai}" if args.essais > 1 else ""
                    console.print(
                        f"  [{index:02d}] {marque} {cas['id']}{suffixe} "
                        f"{reponse.latence_s:.1f}s"
                    )
    finally:
        client.close()

    with args.sortie.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLONNES, extrasaction="ignore")
        writer.writerows(lignes)

    resume = Table(title="Résumé")
    resume.add_column("Niveau")
    resume.add_column("Succès", justify="right")
    resume.add_column("Exactitude", justify="right")
    resume.add_column("Exact. part.", justify="right")
    resume.add_column("Recall@5", justify="right")
    resume.add_column("Abstention", justify="right")
    resume.add_column("Multi", justify="right")
    resume.add_column("Corr.", justify="right")
    resume.add_column("Tronqués", justify="right")
    resume.add_column("Coût liste", justify="right")
    resume.add_column("Tokens", justify="right")

    for niveau in implementations:
        sous_ensemble = [ligne for ligne in lignes if ligne["niveau"] == niveau]
        succes = [l["succes"] for l in sous_ensemble if l["succes"] is not None]
        exact = [l["succes"] for l in sous_ensemble if l["type_cas"] == "documents" and l["succes"] is not None]
        partiels = [
            l["exactitude_partielle"]
            for l in sous_ensemble
            if l["type_cas"] == "documents" and l["exactitude_partielle"] is not None
        ]
        recalls = [l["recall_at_5"] for l in sous_ensemble if l["recall_at_5"] is not None]
        abst = [l["abstention_correcte"] for l in sous_ensemble if l["abstention_correcte"] is not None]
        multi = [
            l["succes"]
            for l in sous_ensemble
            if l["type_cas"] == "multi_etapes" and l["succes"] is not None
        ]
        corrections = sum(l["corrections_appliquees"] for l in sous_ensemble)
        tronques = sum(1 for l in sous_ensemble if l["finish_reason"] == "length")
        resume.add_row(
            str(niveau),
            f"{sum(succes)}/{len(succes)}" if succes else "–",
            f"{statistics.mean(exact):.2f}" if exact else "–",
            f"{statistics.mean(partiels):.2f}" if partiels else "–",
            f"{statistics.mean(recalls):.2f}" if recalls else "–",
            f"{sum(abst)}/{len(abst)}" if abst else "–",
            f"{sum(multi)}/{len(multi)}" if multi else "–",
            str(corrections),
            str(tronques),
            f"{sum(l['cout_liste_usd'] for l in sous_ensemble):.6f} $",
            str(sum(l["tokens_in"] + l["tokens_out"] for l in sous_ensemble)),
        )
    console.print(resume)

    if args.essais > 1:
        table_pass = Table(
            title=f"Pass^{args.essais} — toutes les tentatives doivent réussir"
        )
        table_pass.add_column("Niveau")
        table_pass.add_column("Pass^k", justify="right")
        table_pass.add_column("Taux moyen", justify="right")
        table_pass.add_column("Cas instables", justify="right")
        for niveau, agregat in agreger_passk(lignes, args.essais).items():
            table_pass.add_row(
                str(niveau),
                f"{agregat['reussis']}/{agregat['total']}",
                f"{agregat['taux']:.2f}",
                str(agregat["instables"]),
            )
        console.print(table_pass)

    console.print(f"✅ {len(lignes)} lignes ajoutées à {args.sortie}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
