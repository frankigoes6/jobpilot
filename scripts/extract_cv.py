#!/usr/bin/env python3
"""Extrait le CV DOCX en texte Markdown exploitable par le pipeline.

Le DOCX de départ met tout le contenu dans quelques paragraphes avec des
sauts de ligne `<w:br/>` et des zones de texte. On parcourt donc le XML
Word dans l'ordre du document, en traduisant sauts et tabulations.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lxml import etree

ROOT = Path(__file__).resolve().parents[1]
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TAG = lambda nom: f"{{{W}}}{nom}"

SECTIONS = {
    "contacts",
    "formation en cours",
    "langues",
    "competences",
    "centres d interet",
    "diplomes obtenus",
    "experiences professionelles",
    "experiences professionnelles",
}


def sans_accents(texte: str) -> str:
    texte = texte.replace("’", "'").replace("'", " ")
    return (
        unicodedata.normalize("NFKD", texte)
        .encode("ascii", "ignore")
        .decode()
        .lower()
    )


def texte_brut(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml")
    racine = etree.fromstring(xml)
    morceaux: list[str] = []
    for element in racine.iter():
        if element.tag == TAG("t"):
            morceaux.append(element.text or "")
        elif element.tag in (TAG("br"), TAG("cr")):
            morceaux.append("\n")
        elif element.tag == TAG("tab"):
            morceaux.append("\t")
        elif element.tag == TAG("p"):
            morceaux.append("\n")
    return "".join(morceaux)


TITRES = {
    "contacts": "Contacts",
    "formation en cours": "Formation en cours",
    "langues": "Langues",
    "competences": "Compétences",
    "centres d interet": "Centres d'intérêt",
    "diplomes obtenus": "Diplômes obtenus",
    "experiences professionelles": "Expériences professionnelles",
    "experiences professionnelles": "Expériences professionnelles",
}


def lignes_propres(texte: str) -> list[str]:
    """Nettoie et supprime les blocs dupliqués par les zones de texte Word."""
    lignes: list[str] = []
    for brute in texte.splitlines():
        ligne = re.sub(r"\s+", " ", brute).strip(" |\t")
        if not ligne:
            continue
        if ligne in lignes[-6:]:  # doublon immédiat (calques print/écran)
            continue
        lignes.append(ligne)
    return lignes


def mettre_en_forme(lignes: list[str]) -> str:
    sortie: list[str] = []
    for ligne in lignes:
        cle = sans_accents(ligne).strip()
        if cle in TITRES:
            sortie.append(f"\n## {TITRES[cle]}\n")
        elif re.match(r"^[-•]\s*", ligne):
            sortie.append(re.sub(r"^[-•]\s*", "- ", ligne))
        else:
            sortie.append(ligne)
    return "\n".join(sortie).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=None)
    parser.add_argument("--sortie", type=Path, default=ROOT / "data" / "cv" / "cv.md")
    args = parser.parse_args()

    if args.source is None:
        candidats = sorted((ROOT / "data" / "cv").glob("*.docx")) + sorted(ROOT.glob("*.docx"))
        if not candidats:
            print("❌ aucun .docx trouvé (data/cv/ ou racine)")
            return 1
        args.source = candidats[0]

    texte = mettre_en_forme(lignes_propres(texte_brut(args.source)))
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(
        f"# CV extrait — {args.source.name}\n\n{texte}\n", encoding="utf-8"
    )

    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", texte)
    telephone = re.search(r"(?:\+33|0)\s?[1-9](?:[\s.-]?\d{2}){4}", texte)
    sections = [l for l in texte.splitlines() if l.startswith("## ")]

    print(f"✅ {args.sortie} ({len(texte)} caractères, {len(texte.splitlines())} lignes)")
    print(f"   email      : {email.group(0) if email else 'non détecté'}")
    print(f"   téléphone  : {telephone.group(0) if telephone else 'non détecté'}")
    print(f"   sections   : {', '.join(s[3:] for s in sections) or 'aucune'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
