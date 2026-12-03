from __future__ import annotations

import re

from src.rag.retriever import Resultat
from src.rag.tokenize import normaliser

SYSTEM_PROMPT = (
    "Tu es un assistant de recherche d'emploi pour un étudiant en data et IA. "
    "Tu réponds en français, de façon concise, factuelle et vérifiable. "
    "Tu ne dois jamais inventer une information. "
    "Si tu ne disposes pas de l'information, tu réponds exactement : « Je ne sais pas. »"
)

MOTIF_CITATION = re.compile(r"\[((?:O\d{3}|F\d{2}|CV)§\d+)\]")


def formater_passages(resultats: list[Resultat]) -> str:
    return "\n\n".join(
        f"[{resultat.passage.id}] ({resultat.passage.section}) {resultat.passage.texte}"
        for resultat in resultats
    )


def prompt_n1(question: str, resultats: list[Resultat]) -> str:
    return f"""PASSAGES (extraits du corpus, identifiants entre crochets) :

{formater_passages(resultats)}

QUESTION : {question}

Consignes :
1. Réponds uniquement à partir des passages ci-dessus.
2. Cite chaque passage utilisé avec son identifiant entre crochets, par exemple [O101§1].
3. Ne cite que les passages qui contiennent directement l'information utilisée ; n'ajoute pas de citation décorative.
4. Si les passages ne permettent pas de répondre, réponds exactement : Je ne sais pas.
5. Sois concis : trois phrases maximum pour une question factuelle."""


def extraire_citations(texte: str) -> list[str]:
    return MOTIF_CITATION.findall(texte or "")


def est_abstention(texte: str) -> bool:
    return "je ne sais pas" in normaliser(texte or "")
