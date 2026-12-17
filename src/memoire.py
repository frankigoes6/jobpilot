from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

FENETRE_MESSAGES = 10
MAX_CARACTERES_MESSAGE = 2000
MAX_CARACTERES_TOTAL = 12000

PROMPT_RESUME_SYSTEME = (
    "Tu mets à jour le résumé mémoire d'une conversation entre un candidat et un assistant "
    "de recherche d'emploi. Réponds en français par un résumé factuel et concis. "
    "Conserve les prénoms, les codes d'offres (format O###), les décisions, les contraintes "
    "et les préférences exprimées. N'invente rien : n'ajoute aucune information absente du "
    "résumé précédent ou des nouveaux messages."
)

__all__ = [
    "FENETRE_MESSAGES",
    "PROMPT_RESUME_SYSTEME",
    "construire_messages",
    "fusionner_resume",
    "preparer_conversation",
]


def fusionner_resume(
    client: Any,
    ancien_resume: str,
    messages: list[dict[str, str]],
    *,
    tags: dict[str, Any] | None = None,
    reasoning_effort: str | None = None,
) -> str | None:
    """Fusionne l'ancien résumé et des messages hors fenêtre en un nouveau résumé.

    Retourne le nouveau résumé (str non vide) ou None en cas d'échec (exception API,
    réponse vide...) sans jamais lever.
    """
    lignes: list[str] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = message.get("role", "?")
        contenu = str(message.get("content", ""))[:MAX_CARACTERES_MESSAGE]
        lignes.append(f"{role} : {contenu}")
    nouveaux_messages = "\n".join(lignes)[:MAX_CARACTERES_TOTAL]

    ancien = (ancien_resume or "").strip() or "(aucun)"
    prompt = (
        f"Résumé précédent :\n{ancien}\n\n"
        f"Nouveaux messages à intégrer :\n{nouveaux_messages or '(aucun)'}\n\n"
        "Produis le résumé mis à jour, factuel et concis, uniquement à partir de ces "
        "éléments. Ne rien inventer."
    )
    messages_llm = [
        {"role": "system", "content": PROMPT_RESUME_SYSTEME},
        {"role": "user", "content": prompt},
    ]
    kwargs: dict[str, Any] = {
        "max_tokens": 400,
        "tags": {"memoire": True, **(tags or {})},
    }
    if reasoning_effort is not None:
        kwargs["reasoning_effort"] = reasoning_effort
    try:
        resultat = client.chat(messages_llm, **kwargs)
        texte = (resultat.text or "").strip()
    except Exception as exc:  # noqa: BLE001 - la mémoire ne doit jamais bloquer la réponse
        logger.warning("Fusion du résumé mémoire échouée : %s", type(exc).__name__)
        return None
    return texte or None


def preparer_conversation(
    client: Any | None,
    messages: list[dict[str, str]],
    resume: str,
    *,
    reasoning_effort: str | None = None,
) -> tuple[list[dict[str, str]], str]:
    """Sépare la fenêtre récente des messages à résumer.

    Au-delà de FENETRE_MESSAGES, tente de fusionner le dépassement dans le résumé.
    En cas d'échec (client absent, exception, réponse vide), conserve l'ancien résumé et
    tous les messages afin qu'ils soient retentés au tour suivant.
    """
    if len(messages) <= FENETRE_MESSAGES:
        return list(messages), resume

    depassement = messages[:-FENETRE_MESSAGES]
    recents = messages[-FENETRE_MESSAGES:]
    if client is None:
        return list(messages), resume

    try:
        nouveau_resume = fusionner_resume(
            client, resume, depassement, reasoning_effort=reasoning_effort
        )
    except Exception as exc:  # noqa: BLE001 - défense si le client contourne fusionner_resume
        logger.warning("Compression mémoire échouée : %s", type(exc).__name__)
        nouveau_resume = None

    if nouveau_resume is None:
        return list(messages), resume
    return list(recents), nouveau_resume


def construire_messages(
    systeme: str,
    question: str,
    historique: list[dict[str, str]] | None = None,
    resume: str = "",
) -> list[dict[str, str]]:
    """Construit les messages chat : système, résumé éventuel, historique récent, question."""
    messages: list[dict[str, str]] = [{"role": "system", "content": systeme}]

    resume_propre = (resume or "").strip()
    if resume_propre:
        messages.append(
            {
                "role": "system",
                "content": f"Résumé de la conversation précédente :\n{resume_propre}",
            }
        )

    valides = [
        {"role": message["role"], "content": message["content"]}
        for message in (historique or [])
        if isinstance(message, dict)
        and message.get("role") in ("user", "assistant")
        and isinstance(message.get("content"), str)
        and message["content"].strip()
    ]
    messages.extend(valides[-FENETRE_MESSAGES:])
    messages.append({"role": "user", "content": question})
    return messages
