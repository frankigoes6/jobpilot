from __future__ import annotations

import re

from src.rag.tokenize import normaliser

MOTIF_CITATION = re.compile(
    r"\[((?:O\d{3}|F\d{2}|CV)§\d+)\]|\(((?:O\d{3}|F\d{2}|CV)§\d+)\)"
)


def extraire_citations(texte: str) -> list[str]:
    return [carre or rond for carre, rond in MOTIF_CITATION.findall(texte or "")]


def est_abstention(texte: str) -> bool:
    return "je ne sais pas" in normaliser(texte or "")
