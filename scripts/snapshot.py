#!/usr/bin/env python3
"""Fige un snapshot d'offres Jooble pour une évaluation reproductible.

Chaque requête consomme 1 appel sur la limite Jooble (100/j annoncée).
Le snapshot est la source de vérité de l'éval : le live ne sert qu'à la démo N2.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import ROOT, settings
from src.sources.base import dedupliquer
from src.sources.jooble import JoobleSource

REQUETES = [
    ("alternance data", "Paris"),
    ("stage data analyst", "Paris"),
    ("alternance intelligence artificielle", "Paris"),
    ("stage machine learning", "Île-de-France"),
    ("alternance data engineer", "Lyon"),
    ("stage data science", "France"),
    ("alternance data scientist", "Paris"),
    ("stage ia", "Paris"),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", type=int, default=len(REQUETES))
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--page", type=int, default=None, help="force une seule page")
    parser.add_argument("--sortie", type=Path, default=None)
    args = parser.parse_args()

    if not settings.has_jooble:
        print("❌ JOOBLE_API_KEY absente : renseigner la clé dans .env")
        return 1

    pages = [args.page] if args.page else list(range(1, args.pages + 1))
    source = JoobleSource()
    offres = []
    for keywords, location in REQUETES[: args.queries]:
        for page in pages:
            lot = source.search(keywords, location, page=page)
            print(f"   {keywords!r} @ {location} p{page} : {len(lot)} offres")
            offres.extend(lot)

    uniques = dedupliquer(offres)
    sortie = args.sortie or ROOT / "data" / "snapshot" / f"offers_{date.today().isoformat()}.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(
        json.dumps(
            {
                "meta": {
                    "source": "jooble",
                    "recupere_le": datetime.now(UTC).isoformat(timespec="seconds"),
                    "requetes": [
                        {"keywords": k, "location": l, "page": p}
                        for k, l in REQUETES[: args.queries]
                        for p in pages
                    ],
                    "licence": "API Jooble, usage académique — pas de redistribution",
                    "brut": len(offres),
                    "uniques": len(uniques),
                },
                "offres": [o.model_dump() for o in uniques],
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"\n✅ {sortie} — {len(uniques)} offres uniques ({len(offres)} brutes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
