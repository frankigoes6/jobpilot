from __future__ import annotations

import re
from html import unescape
from typing import Any
from urllib.parse import urlparse

_CODE_TEXTE = re.compile(r"\bO\d{3}\b")
_CODE_PASSAGE = re.compile(r"^(O\d{3})§")
_BALISE = re.compile(r"<[^>]+>")
_ESPACES = re.compile(r"\s+")

CHAMPS_OFFRE = (
    "code",
    "titre",
    "entreprise",
    "ville",
    "contrat",
    "url",
    "source",
    "source_label",
    "description",
)


def url_sure(url: Any) -> str:
    """Ne garde une URL que si c'est une URL http/https absolue."""
    if not isinstance(url, str):
        return ""
    valeur = url.strip()
    if not valeur:
        return ""
    try:
        parsed = urlparse(valeur)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return valeur


def _nettoyer_description(texte: Any) -> str:
    brut = str(texte or "")
    sans_balises = _BALISE.sub(" ", unescape(brut))
    return _ESPACES.sub(" ", sans_balises).strip()[:300]


def decrire_offre(code: str, offre: Any) -> dict[str, Any]:
    from src.rag.corpus import inferer_contrat

    raw = getattr(offre, "raw", None)
    source_raw = raw.get("source") if isinstance(raw, dict) else None
    source = str(getattr(offre, "source", "") or "")
    if isinstance(source_raw, str) and source_raw.strip():
        source_label = source_raw.strip()
    else:
        source_label = source
    return {
        "code": str(code),
        "titre": str(getattr(offre, "titre", "") or ""),
        "entreprise": str(getattr(offre, "entreprise", "") or ""),
        "ville": str(getattr(offre, "ville", "") or ""),
        "contrat": str(inferer_contrat(offre) or ""),
        "url": url_sure(getattr(offre, "url", "")),
        "source": source,
        "source_label": source_label,
        "description": _nettoyer_description(getattr(offre, "description", "")),
    }


def normaliser_offre(offre: Any) -> dict[str, Any] | None:
    if not isinstance(offre, dict):
        return None
    code = str(offre.get("code", "") or "").strip()
    if not code:
        return None
    source = str(offre.get("source", "") or "")
    source_label = str(offre.get("source_label", "") or "").strip() or source
    return {
        "code": code,
        "titre": str(offre.get("titre", "") or ""),
        "entreprise": str(offre.get("entreprise", "") or ""),
        "ville": str(offre.get("ville", "") or ""),
        "contrat": str(offre.get("contrat", "") or ""),
        "url": url_sure(offre.get("url", "")),
        "source": source,
        "source_label": source_label,
        "description": _nettoyer_description(offre.get("description", "")),
    }


def normaliser_offres(offres: Any) -> list[dict[str, Any]]:
    resultat: list[dict[str, Any]] = []
    if not isinstance(offres, (list, tuple)):
        return resultat
    for offre in offres:
        normalisee = normaliser_offre(offre)
        if normalisee is not None:
            resultat.append(normalisee)
    return resultat


def _codes_depuis_resultat(resultat: dict[str, Any]) -> list[str]:
    codes: list[str] = []
    for cle in ("offres", "classement", "resultats"):
        valeurs = resultat.get(cle)
        if not isinstance(valeurs, list):
            continue
        for item in valeurs:
            if isinstance(item, dict):
                code = item.get("offre_id") or item.get("code")
            elif isinstance(item, str):
                code = item
            else:
                code = None
            if isinstance(code, str) and code.strip():
                codes.append(code.strip())
    offre_id = resultat.get("offre_id")
    if isinstance(offre_id, str) and offre_id.strip():
        codes.append(offre_id.strip())
    passages = resultat.get("passages")
    if isinstance(passages, list):
        for passage in passages:
            if isinstance(passage, dict):
                identifiant = passage.get("passage_id")
            elif isinstance(passage, str):
                identifiant = passage
            else:
                identifiant = None
            if isinstance(identifiant, str):
                correspondance = _CODE_PASSAGE.match(identifiant.strip())
                if correspondance:
                    codes.append(correspondance.group(1))
    return codes


def collecter_offres(
    ctx_offres: dict[str, Any],
    codes_ou_resultats: Any,
    texte_final: str = "",
) -> list[dict[str, Any]]:
    """Décrit les offres connues référencées par les outils ou le texte final."""
    codes: list[str] = []
    if isinstance(codes_ou_resultats, dict):
        codes.extend(_codes_depuis_resultat(codes_ou_resultats))
    elif isinstance(codes_ou_resultats, str):
        codes.append(codes_ou_resultats)
    elif codes_ou_resultats:
        for item in codes_ou_resultats:
            if isinstance(item, dict):
                codes.extend(_codes_depuis_resultat(item))
            elif isinstance(item, str):
                codes.append(item)
    if isinstance(texte_final, str):
        codes.extend(_CODE_TEXTE.findall(texte_final))

    resultat: list[dict[str, Any]] = []
    vus: set[str] = set()
    for code in codes:
        if code in vus:
            continue
        offre = ctx_offres.get(code) if hasattr(ctx_offres, "get") else None
        if offre is None:
            continue
        vus.add(code)
        resultat.append(decrire_offre(code, offre))
    return resultat
