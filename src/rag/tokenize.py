from __future__ import annotations

import re
import unicodedata

STOPWORDS = {
    # français
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "dans", "pour",
    "par", "sur", "avec", "sans", "au", "aux", "ce", "cette", "ces", "il", "elle",
    "ils", "elles", "je", "tu", "nous", "vous", "on", "est", "sont", "a", "ont",
    "que", "qui", "quoi", "dont", "ou", "mais", "donc", "car", "ne", "pas", "plus",
    "moins", "tres", "bien", "tout", "tous", "toute", "toutes", "son", "sa", "ses",
    "leur", "leurs", "mon", "ma", "mes", "ton", "ta", "tes", "notre", "nos",
    "votre", "vos", "y", "d", "l", "s", "c", "n", "j", "m", "t", "qu", "aujourd",
    "hui", "etre", "avoir", "fait", "faire", "comme", "aussi", "meme", "entre",
    "chez", "lors", "alors", "cela", "ceci", "celui", "celle", "ceux",
    # anglais courant
    "the", "an", "of", "to", "in", "for", "and", "or", "is", "are", "with",
    "at", "by", "as", "be", "this", "that",
}


def normaliser(texte: str) -> str:
    texte = texte.replace("’", "'").replace("«", " ").replace("»", " ")
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return texte.lower()


def racine(mot: str) -> str:
    """Racinisation minimale : pluriel en -s (français/anglais)."""
    if len(mot) > 4 and mot.endswith("s"):
        return mot[:-1]
    return mot


def tokeniser(texte: str) -> list[str]:
    """Tokenisation simple : minuscules, sans accents, sans ponctuation ni stopwords."""
    return [
        racine(mot)
        for mot in re.findall(r"[a-z0-9]+", normaliser(texte))
        if mot not in STOPWORDS
    ]


def mots_cles(texte: str, limite: int = 12) -> list[str]:
    """Mots-clés fréquents d'un texte, pour l'affichage et le matching."""
    from collections import Counter

    return [mot for mot, _ in Counter(tokeniser(texte)).most_common(limite)]
