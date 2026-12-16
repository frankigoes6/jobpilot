from __future__ import annotations

import copy
import json
import re
import uuid
from typing import Any

from src.memoire import preparer_conversation

TITRE_DEFAUT = "Nouvelle conversation"
LONGUEUR_TITRE = 40
# Format courant c_<12 hex> ; anciens ids séquentiels cN (sauvegardes) tolérés car sans séparateur.
ID_CONVERSATION = re.compile(r"^(?:c_[0-9a-f]{12}|c[0-9]+)$")


def est_id_conversation_sur(valeur: Any) -> bool:
    return isinstance(valeur, str) and ID_CONVERSATION.fullmatch(valeur) is not None


def etat_vide() -> dict[str, Any]:
    return {"conversations": {}, "active_id": "", "compteur": 0}


def _nouvel_id() -> str:
    return f"c_{uuid.uuid4().hex[:12]}"


def _conversation_vide(conv_id: str) -> dict[str, Any]:
    return {
        "id": conv_id,
        "titre": TITRE_DEFAUT,
        "messages": [],
        "memoire": [],
        "resume": "",
        "cv": None,
    }


def _messages_valides(valeur: Any) -> list[dict[str, str]]:
    if not isinstance(valeur, list):
        return []
    messages: list[dict[str, str]] = []
    for message in valeur:
        if not isinstance(message, dict):
            continue
        role = message.get("role")
        contenu = message.get("content")
        if role in ("user", "assistant") and isinstance(contenu, str):
            messages.append({"role": role, "content": contenu})
    return messages


def _etat_avec_conversation_vide(etat: dict[str, Any] | None = None) -> dict[str, Any]:
    base = copy.deepcopy(etat) if isinstance(etat, dict) else etat_vide()
    compteur = base.get("compteur", 0)
    if not isinstance(compteur, int) or isinstance(compteur, bool):
        compteur = 0
    base.setdefault("conversations", {})
    conv_id = _nouvel_id()
    while conv_id in base["conversations"]:
        conv_id = _nouvel_id()
    base["compteur"] = compteur + 1
    base["conversations"][conv_id] = _conversation_vide(conv_id)
    base["active_id"] = conv_id
    return base


def normaliser_etat(valeur: Any) -> dict[str, Any]:
    """Valide un état (dict ou JSON) et garantit une conversation active."""
    if isinstance(valeur, str):
        try:
            valeur = json.loads(valeur) if valeur.strip() else None
        except (json.JSONDecodeError, TypeError):
            valeur = None
    if not isinstance(valeur, dict):
        return _etat_avec_conversation_vide()

    brutes = valeur.get("conversations")
    if isinstance(brutes, dict):
        items = list(brutes.items())
    elif isinstance(brutes, list):
        items = [
            (item.get("id") if isinstance(item, dict) else None, item) for item in brutes
        ]
    else:
        items = []

    conversations: dict[str, dict[str, Any]] = {}
    correspondance: dict[str, str] = {}
    for cle, brute in items:
        if not isinstance(brute, dict):
            continue
        cid_brut = brute.get("id") if isinstance(brute.get("id"), str) else ""
        if not cid_brut and isinstance(cle, str):
            cid_brut = cle
        if not cid_brut:
            continue
        cid = cid_brut if est_id_conversation_sur(cid_brut) else ""
        if not cid or cid in conversations:
            cid = _nouvel_id()
            while cid in conversations:
                cid = _nouvel_id()
        correspondance.setdefault(cid_brut, cid)
        titre = brute.get("titre")
        cv_brut = brute.get("cv")
        cv = None
        if (
            isinstance(cv_brut, dict)
            and isinstance(cv_brut.get("nom"), str)
            and isinstance(cv_brut.get("markdown"), str)
            and cv_brut["markdown"].strip()
        ):
            cv = {"nom": cv_brut["nom"], "markdown": cv_brut["markdown"]}
        conversations[cid] = {
            "id": cid,
            "titre": titre if isinstance(titre, str) and titre.strip() else TITRE_DEFAUT,
            "messages": _messages_valides(brute.get("messages")),
            "memoire": _messages_valides(brute.get("memoire")),
            "resume": brute.get("resume") if isinstance(brute.get("resume"), str) else "",
            "cv": cv,
        }

    compteur = valeur.get("compteur")
    if not isinstance(compteur, int) or isinstance(compteur, bool) or compteur < 0:
        compteur = 0

    active_brut = valeur.get("active_id")
    active_id = ""
    if isinstance(active_brut, str):
        if active_brut in conversations:
            active_id = active_brut
        elif active_brut in correspondance:
            active_id = correspondance[active_brut]
    if not active_id:
        active_id = next(iter(conversations), "")

    etat = {"conversations": conversations, "active_id": active_id, "compteur": compteur}
    if not conversations:
        return _etat_avec_conversation_vide(etat)
    return etat


def serialiser(etat: dict[str, Any]) -> str:
    return json.dumps(normaliser_etat(etat), ensure_ascii=False)


def deserialiser(texte: Any) -> dict[str, Any]:
    if not isinstance(texte, str) or not texte.strip():
        return _etat_avec_conversation_vide()
    try:
        valeur = json.loads(texte)
    except (json.JSONDecodeError, TypeError):
        return _etat_avec_conversation_vide()
    return normaliser_etat(valeur)


def conversation_active(etat: dict[str, Any]) -> dict[str, Any]:
    etat = normaliser_etat(etat)
    return etat["conversations"][etat["active_id"]]


def _copie(etat: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(normaliser_etat(etat))


def nouvelle_conversation(etat: dict[str, Any]) -> dict[str, Any]:
    etat = _copie(etat)
    conv_id = _nouvel_id()
    while conv_id in etat["conversations"]:
        conv_id = _nouvel_id()
    etat["compteur"] += 1
    etat["conversations"][conv_id] = _conversation_vide(conv_id)
    etat["active_id"] = conv_id
    return etat


def selectionner_conversation(etat: dict[str, Any], conv_id: str | None) -> dict[str, Any]:
    etat = _copie(etat)
    if isinstance(conv_id, str) and conv_id in etat["conversations"]:
        etat["active_id"] = conv_id
    return etat


def supprimer_conversation(
    etat: dict[str, Any], conv_id: str | None = None
) -> dict[str, Any]:
    etat = _copie(etat)
    cible = conv_id if isinstance(conv_id, str) and conv_id in etat["conversations"] else etat["active_id"]
    etat["conversations"].pop(cible, None)
    if not etat["conversations"]:
        return _etat_avec_conversation_vide(etat)
    if etat["active_id"] not in etat["conversations"]:
        etat["active_id"] = next(iter(etat["conversations"]))
    return etat


def titre_depuis_texte(texte: str) -> str:
    propre = " ".join(str(texte or "").split())
    if not propre:
        return TITRE_DEFAUT
    if len(propre) > LONGUEUR_TITRE:
        return propre[:LONGUEUR_TITRE].rstrip() + "…"
    return propre


def ajouter_message(etat: dict[str, Any], role: str, contenu: str) -> dict[str, Any]:
    etat = _copie(etat)
    conv = etat["conversations"][etat["active_id"]]
    role = role if role in ("user", "assistant") else "user"
    if role == "user" and not any(m["role"] == "user" for m in conv["messages"]):
        conv["titre"] = titre_depuis_texte(contenu)
    conv["messages"].append({"role": role, "content": str(contenu)})
    return etat


def maj_message(
    etat: dict[str, Any], index: int, contenu: str, conv_id: str | None = None
) -> dict[str, Any]:
    etat = _copie(etat)
    cible = conv_id if isinstance(conv_id, str) and conv_id in etat["conversations"] else etat["active_id"]
    messages = etat["conversations"][cible]["messages"]
    if 0 <= index < len(messages):
        messages[index]["content"] = str(contenu)
    return etat


def maj_memoire(
    etat: dict[str, Any],
    memoire: list[dict[str, str]],
    resume: str,
    conv_id: str | None = None,
) -> dict[str, Any]:
    etat = _copie(etat)
    cible = conv_id if isinstance(conv_id, str) and conv_id in etat["conversations"] else etat["active_id"]
    conv = etat["conversations"][cible]
    conv["memoire"] = _messages_valides(memoire)
    conv["resume"] = str(resume or "")
    return etat


def attacher_cv(
    etat: dict[str, Any], nom: str, markdown: str, conv_id: str | None = None
) -> dict[str, Any]:
    etat = _copie(etat)
    cible = conv_id if isinstance(conv_id, str) and conv_id in etat["conversations"] else etat["active_id"]
    etat["conversations"][cible]["cv"] = {"nom": str(nom), "markdown": str(markdown)}
    return etat


def retirer_cv(etat: dict[str, Any], conv_id: str | None = None) -> dict[str, Any]:
    etat = _copie(etat)
    cible = conv_id if isinstance(conv_id, str) and conv_id in etat["conversations"] else etat["active_id"]
    etat["conversations"][cible]["cv"] = None
    return etat


def choix_conversations(etat: dict[str, Any]) -> list[tuple[str, str]]:
    etat = normaliser_etat(etat)
    return [
        (conv["titre"], cid) for cid, conv in etat["conversations"].items()
    ]


def preparer_tour(
    client: Any,
    memoire: list[dict[str, str]],
    resume: str,
    question: str,
) -> tuple[list[dict[str, str]], str]:
    """Prépare historique (messages avant la question) et résumé pour un tour."""
    memoire_propre = _messages_valides(memoire)
    messages = [*memoire_propre, {"role": "user", "content": str(question)}]
    recent, nouveau_resume = preparer_conversation(client, messages, str(resume or ""))
    return recent[:-1], nouveau_resume
