#!/usr/bin/env python3
"""Prépare la revue des 20 lettres (double lecture indépendante + pré-contrôles).

Le script ne remplace pas les lecteurs : il produit une grille CSV où deux
lecteurs indépendants (humains ou assistés par IA) notent la fidélité de chaque
lettre, et il pré-remplit les contrôles automatiques (citations existantes,
citations hors offre, compétences non sourcées).

Deux modes :
- hors ligne (défaut) : utilise les lettres déjà présentes dans `out/` ;
- `--generer` : génère les lettres manquantes pour les 20 meilleures offres
  (nécessite une clé OpenCode Go valide) ;
- `--verifier` : lance le critique LLM sur chaque lettre (nécessite la clé).

Usage :
    uv run python scripts/revue_lettres.py
    uv run python scripts/revue_lettres.py --generer --verifier
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agent.tools import (
    ContexteAgent,
    rediger_lettre,
    verifier_lettre,
)
from src.citations import extraire_citations
from src.config import ROOT
from src.matching import (
    charger_poids,
    charger_profil_cv,
    classer_offres,
    extraire_competences,
)
from src.rag.corpus import charger_corpus, charger_snapshot

SORTIE = ROOT / "out" / "revue"
GRILLE = ROOT / "results" / "revue_lettres.csv"
SNAPSHOT = ROOT / "data" / "snapshot" / "offers_2026-12-03.json"
CV = ROOT / "data" / "cv" / "cv.md"

COLONNES = [
    "offre_id",
    "entreprise",
    "poste",
    "ville",
    "contrat",
    "score",
    "chemin_lettre",
    "citations",
    "citations_inconnues",
    "citations_hors_offre",
    "competences_lettre",
    "competences_non_sources",
    "verdict_auto",
    "problemes_auto",
    "lecteur_1",
    "fidelite_1",
    "commentaire_1",
    "lecteur_2",
    "fidelite_2",
    "commentaire_2",
    "arbitre",
    "fidelite_arbitre",
    "commentaire_arbitre",
    "accord",
    "fidelite_retenue",
]

COLONNES_REVUE = [
    "lecteur_1",
    "fidelite_1",
    "commentaire_1",
    "lecteur_2",
    "fidelite_2",
    "commentaire_2",
    "arbitre",
    "fidelite_arbitre",
    "commentaire_arbitre",
    "accord",
    "fidelite_retenue",
]


def charger_revue_existante(chemin: Path) -> dict[str, dict[str, str]]:
    """Conserve les annotations déjà saisies quand la grille est régénérée."""
    if not chemin.exists():
        return {}
    with chemin.open(newline="", encoding="utf-8") as handle:
        return {
            ligne["offre_id"]: {cle: ligne.get(cle, "") for cle in COLONNES_REVUE}
            for ligne in csv.DictReader(handle)
            if ligne.get("offre_id")
        }


def construire_contexte() -> ContexteAgent:
    passages, docs = charger_corpus(ROOT / "data" / "corpus")
    offres = charger_snapshot(SNAPSHOT)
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
    return ContexteAgent(
        offres=offres_par_code,
        passages=passages,
        profil=charger_profil_cv(CV),
        suivi_path=ROOT / "out" / "revue" / "suivi.xlsx",
        sortie_dir=SORTIE,
        date_reference=date(2026, 12, 3),
    )


def meilleures_offres(ctx: ContexteAgent, limite: int = 20) -> list:
    offres = list(ctx.offres.values())
    return classer_offres(offres, ctx.profil, charger_poids(), limite=limite)


def chercher_lettre(ctx: ContexteAgent, code: str) -> Path | None:
    """Cherche la lettre la plus récente pour une offre (out/eval puis out/revue)."""
    candidats = [
        ctx.sortie_dir / "lettres" / f"{code}_lettre.md",
        ROOT / "out" / "eval" / "lettres" / f"{code}_lettre.md",
    ]
    candidats.extend(sorted(ROOT.glob(f"out/*/lettres/{code}_lettre.md")))
    existants = [chemin for chemin in candidats if chemin.exists()]
    if not existants:
        return None
    return max(existants, key=lambda chemin: chemin.stat().st_mtime)


def analyser(ctx: ContexteAgent, code: str, chemin: Path) -> dict:
    lettre = chemin.read_text(encoding="utf-8")
    offre = ctx.offres[code]
    citations = list(dict.fromkeys(extraire_citations(lettre)))
    connus = {passage.id for passage in ctx.passages}
    competences_lettre = extraire_competences(lettre)
    competences_offre = extraire_competences(f"{offre.titre} {offre.description}")
    competences_cv = set(ctx.profil.competences)

    inconnues = [citation for citation in citations if citation not in connus]
    hors_offre = [
        citation
        for citation in citations
        if citation.startswith("O") and not citation.startswith(code)
    ]
    non_sources = sorted(competences_lettre - competences_cv - competences_offre)
    problemes = []
    if inconnues:
        problemes.append(f"citations inconnues : {', '.join(inconnues)}")
    if hors_offre:
        problemes.append(f"citations d'une autre offre : {', '.join(hors_offre)}")
    if non_sources:
        problemes.append(f"compétences non sourcées : {', '.join(non_sources)}")

    return {
        "citations": ";".join(citations),
        "citations_inconnues": ";".join(inconnues),
        "citations_hors_offre": ";".join(hors_offre),
        "competences_lettre": ";".join(sorted(competences_lettre)),
        "competences_non_sources": ";".join(non_sources),
        "verdict_auto": "a_relire" if problemes else "ok",
        "problemes_auto": " | ".join(problemes),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limite", type=int, default=20)
    parser.add_argument("--generer", action="store_true", help="génère les lettres manquantes")
    parser.add_argument("--verifier", action="store_true", help="lance le critique LLM")
    parser.add_argument("--sortie", type=Path, default=GRILLE)
    args = parser.parse_args()

    ctx = construire_contexte()
    SORTIE.mkdir(parents=True, exist_ok=True)
    if args.generer or args.verifier:
        from src.llm.client import LLMClient

        ctx.client = LLMClient()

    classement = meilleures_offres(ctx, args.limite)
    revue_existante = charger_revue_existante(args.sortie)
    lignes = []
    for resultat in classement:
        code = next(
            code for code, offre in ctx.offres.items() if offre.id == resultat.offre_id
        )
        offre = ctx.offres[code]
        chemin = chercher_lettre(ctx, code)

        if chemin is None and args.generer:
            resultat_lettre = rediger_lettre(ctx, code)
            if "chemin" in resultat_lettre:
                chemin = Path(resultat_lettre["chemin"])
        if chemin is None:
            continue

        analyse = analyser(ctx, code, chemin)
        if args.verifier and ctx.client is not None:
            # verifier_lettre lit out/revue/lettres : on y copie la lettre choisie.
            cible = SORTIE / "lettres" / f"{code}_lettre.md"
            cible.parent.mkdir(parents=True, exist_ok=True)
            if chemin.resolve() != cible.resolve():
                cible.write_text(chemin.read_text(encoding="utf-8"), encoding="utf-8")
            verdict = verifier_lettre(ctx, code)
            analyse["verdict_auto"] = verdict.get("verdict", "indetermine")
            analyse["problemes_auto"] = " | ".join(
                str(probleme) for probleme in verdict.get("problemes", [])
            )

        lignes.append(
            {
                "offre_id": code,
                "entreprise": offre.entreprise,
                "poste": offre.titre,
                "ville": offre.ville,
                "contrat": offre.contrat,
                "score": resultat.score,
                "chemin_lettre": str(chemin.relative_to(ROOT)),
                **analyse,
                **{
                    cle: revue_existante.get(code, {}).get(cle, "")
                    for cle in COLONNES_REVUE
                },
            }
        )

    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    with args.sortie.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLONNES)
        writer.writeheader()
        writer.writerows(lignes)

    if ctx.client is not None:
        ctx.client.close()

    resume = SORTIE / "resume_revue.md"
    resume.write_text(
        f"""# Revue des lettres — état de préparation

- Date : {date.today().isoformat()}
- Lettres trouvées : **{len(lignes)} / {args.limite}**
- Grille : `{args.sortie.resolve().relative_to(ROOT)}`
- Génération : {'oui' if args.generer else 'non (mode hors ligne)'}
- Critique LLM : {'oui' if args.verifier else 'non'}

## Protocole de double lecture indépendante

1. Deux lecteurs indépendants (humains ou assistés par IA) notent chaque lettre,
   sans se concerter. Les lecteurs IA sont explicitement signalés comme non humains.
2. Échelle de fidélité : **2** = chaque affirmation est soutenue par une citation
   correcte ; **1** = tout est soutenu mais une formulation dépasse la source ;
   **0** = au moins une affirmation inventée ou une citation incorrecte.
3. `accord` vaut `oui` si les deux notes sont identiques, `non` sinon.
4. En cas de désaccord, un troisième lecteur indépendant arbitre et sa note est
   retenue dans `fidelite_retenue` (`fidelite_arbitre`). En cas d'accord,
   `fidelite_retenue` reprend la note commune et l'arbitrage reste vide.
5. Le critère de la fiche de thème est **0 affirmation non sourcée sur les 20 lettres**.

Les colonnes `verdict_auto` et `problemes_auto` sont des **pré-contrôles**, pas la
revue indépendante : ils détectent les citations inexistantes ou hors offre et les
compétences absentes du CV et de l'offre. Ils ne remplacent pas un lecteur humain
ou IA indépendant.
""",
        encoding="utf-8",
    )
    print(f"✅ {len(lignes)} lettres dans {args.sortie.resolve().relative_to(ROOT)}")
    print(f"   synthèse : {resume.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
