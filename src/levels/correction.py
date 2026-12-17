from __future__ import annotations

from collections.abc import Callable, Generator
from typing import Any

from src.agent.tools import (
    _charger_document_lettre,
    modifier_lettre,
    proposer_patchs_lettre,
    resume_outil_debut,
    resume_outil_fin,
)
from src.documents import (
    compter_mots_lettre,
    ecrire_document_lettre,
    lettre_vers_markdown,
    normaliser_template_lettre,
    rendre_lettre_docx,
)

MAX_PASSES_PATCH = 2


def _resoudre_code(ctx: Any, offre: str) -> str:
    resoudre = getattr(ctx, "resoudre", None)
    if callable(resoudre):
        try:
            code = resoudre(offre)
        except Exception:  # noqa: BLE001 - contexte mocké ou incomplet
            code = None
        if isinstance(code, str) and code:
            return code
    return offre


def _score(
    verification: dict[str, Any], nb_mots: int
) -> tuple[int, int, int]:
    verdict = str(verification.get("verdict", "indetermine"))
    if verdict == "ok" and not verification.get("erreur"):
        rang_verdict = 0
    elif verdict == "corriger" and not verification.get("erreur"):
        rang_verdict = 1
    else:
        rang_verdict = 2
    if verification.get("problemes_localises") is not None:
        nb_problemes = len(verification.get("problemes_localises") or [])
    else:
        nb_problemes = len(verification.get("problemes") or [])
    if 250 <= nb_mots <= 350:
        ecart = 0
    elif nb_mots < 250:
        ecart = 250 - nb_mots
    else:
        ecart = nb_mots - 350
    return (rang_verdict, nb_problemes, ecart)


def _capturer_snapshot(
    ctx: Any, code: str, verification: dict[str, Any]
) -> dict[str, Any]:
    doc = None
    try:
        doc, _json_path = _charger_document_lettre(ctx, code)
    except Exception:  # noqa: BLE001 - contexte de test sans fichiers
        doc = None
    if doc is not None:
        doc = doc.model_copy(deep=True)
        nb_mots = compter_mots_lettre(doc)
        version = int(doc.version or 1)
    else:
        nb_mots = 0
        version = 1
    verification_copie = dict(verification)
    return {
        "doc": doc,
        "verification": verification_copie,
        "nb_mots": nb_mots,
        "version": version,
        "score": _score(verification_copie, nb_mots),
    }


def _restaurer_snapshot(ctx: Any, code: str, snapshot: dict[str, Any]) -> bool:
    doc = snapshot.get("doc")
    if doc is None:
        return True
    try:
        dossier = ctx.sortie_dir / "lettres"
        dossier.mkdir(parents=True, exist_ok=True)
        ecrire_document_lettre(doc, dossier / f"{code}_lettre.json")
        (dossier / f"{code}_lettre.md").write_text(
            lettre_vers_markdown(doc), encoding="utf-8"
        )
        template = normaliser_template_lettre(
            doc.template or getattr(ctx, "template_lettre", None)
        )
        rendre_lettre_docx(doc, template, dossier / f"{code}_lettre.docx")
        return True
    except Exception:  # noqa: BLE001 - restauration best effort sur contexte mocké
        return False


def _problemes_pour_patch(verification: dict[str, Any]) -> list[dict[str, Any]]:
    localises = verification.get("problemes_localises")
    if isinstance(localises, list) and localises:
        return [dict(p) if isinstance(p, dict) else {"message": str(p)} for p in localises]
    return [{"message": str(p)} for p in (verification.get("problemes") or [])]


def _blocs_pour_patch(snapshot: dict[str, Any]) -> list[dict[str, Any]] | None:
    doc = snapshot.get("doc")
    if doc is None:
        return None
    return [
        {"id": bloc.id, "type": bloc.type, "texte": bloc.texte}
        for bloc in doc.blocs
    ]


def _evenement_debut(nom: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "outil",
        "nom": nom,
        "arguments": arguments,
        "statut": "debut",
        "resume": resume_outil_debut(nom, arguments),
    }


def _evenement_fin(
    nom: str, arguments: dict[str, Any], resultat: Any
) -> dict[str, Any]:
    if not isinstance(resultat, dict):
        resultat = {}
    return {
        "type": "outil",
        "nom": nom,
        "arguments": arguments,
        "statut": "erreur" if "erreur" in resultat else "ok",
        "resume": resume_outil_fin(nom, resultat),
    }


def _appeler_verification(
    verifier: Callable[..., Any], ctx: Any, offre: str
) -> dict[str, Any]:
    try:
        resultat = verifier(ctx, offre)
    except Exception as exc:  # noqa: BLE001
        return {"erreur": f"{type(exc).__name__} : {exc}"}
    if not isinstance(resultat, dict):
        return {"erreur": "réponse invalide de verifier_lettre"}
    return resultat


def corriger_lettre(
    ctx: Any,
    offre: str,
    *,
    verifier: Callable[..., Any],
    rediger: Callable[..., Any],
) -> Generator[dict[str, Any], None, dict[str, Any]]:
    """Boucle N3 partagée (patchs ciblés, meilleure version, dernier recours).

    Émet les événements de streaming et retourne le résultat final.
    """
    code = _resoudre_code(ctx, offre)
    arguments = {"offre_id": offre}
    yield {"type": "statut", "texte": f"Vérification de la lettre {offre}…"}
    yield _evenement_debut("verifier_lettre", arguments)
    verification = _appeler_verification(verifier, ctx, code)
    yield _evenement_fin("verifier_lettre", arguments, verification)
    if verification.get("verdict") != "corriger":
        return {"verification": verification, "corrigee": False, "message": ""}

    best = _capturer_snapshot(ctx, code, verification)
    restauration_echec = False
    passe = 0
    while best["verification"].get("verdict") == "corriger" and passe < MAX_PASSES_PATCH:
        passe += 1
        proposition = proposer_patchs_lettre(
            ctx,
            code,
            problemes_localises=_problemes_pour_patch(best["verification"]),
            blocs=_blocs_pour_patch(best),
        )
        if not isinstance(proposition, dict):
            proposition = {}
        operations = proposition.get("operations") or []
        if not isinstance(operations, list) or not operations:
            break

        yield {"type": "statut", "texte": f"Correction ciblée de la lettre {offre}…"}
        args_patch = {"offre_id": offre, "operations": operations}
        yield _evenement_debut("modifier_lettre", args_patch)
        try:
            resultat_patch = modifier_lettre(ctx, code, operations)
        except Exception as exc:  # noqa: BLE001
            resultat_patch = {"erreur": f"{type(exc).__name__} : {exc}"}
        if not isinstance(resultat_patch, dict):
            resultat_patch = {"erreur": "réponse invalide de modifier_lettre"}
        yield _evenement_fin("modifier_lettre", args_patch, resultat_patch)
        if "erreur" in resultat_patch:
            break

        yield {"type": "statut", "texte": "Nouvelle vérification…"}
        yield _evenement_debut("verifier_lettre", arguments)
        apres = _appeler_verification(verifier, ctx, code)
        yield _evenement_fin("verifier_lettre", arguments, apres)
        candidat = _capturer_snapshot(ctx, code, apres)
        if candidat["score"] < best["score"]:
            best = candidat
        else:
            if not _restaurer_snapshot(ctx, code, best):
                restauration_echec = True
            break

    if best["verification"].get("verdict") != "ok":
        problemes = "; ".join(
            str(p) for p in (best["verification"].get("problemes") or [])
        )
        consignes = (
            "Corrige la lettre précédente en supprimant les affirmations "
            f"non sourcées et les citations incorrectes. Problèmes : {problemes}"
        )
        yield {"type": "statut", "texte": f"Correction de la lettre {offre}…"}
        yield _evenement_debut("rediger_lettre", arguments)
        try:
            resultat_red = rediger(ctx, code, consignes=consignes)
        except Exception as exc:  # noqa: BLE001
            resultat_red = {"erreur": f"{type(exc).__name__} : {exc}"}
        if not isinstance(resultat_red, dict):
            resultat_red = {}
        yield _evenement_fin("rediger_lettre", arguments, resultat_red)

        yield {"type": "statut", "texte": "Nouvelle vérification…"}
        yield _evenement_debut("verifier_lettre", arguments)
        apres = _appeler_verification(verifier, ctx, code)
        yield _evenement_fin("verifier_lettre", arguments, apres)
        candidat = _capturer_snapshot(ctx, code, apres)
        if candidat["score"] < best["score"]:
            best = candidat
        else:
            if not _restaurer_snapshot(ctx, code, best):
                restauration_echec = True

    ajout = (
        f"\n\nVérification après correction ({offre}) : "
        f"{best['verification'].get('verdict', 'indetermine')}."
    )
    yield {"type": "token", "texte": ajout}
    resultat: dict[str, Any] = {
        "verification": best["verification"],
        "corrigee": True,
        "message": ajout,
    }
    if restauration_echec:
        resultat["erreur_restauration"] = (
            "restauration de la meilleure version en échec"
        )
    return resultat
