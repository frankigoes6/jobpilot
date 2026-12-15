from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from src.config import ROOT
from src.ui import etat as etat_mod


def _copie_messages(conv: dict[str, Any]) -> list[dict[str, str]]:
    return [{"role": m["role"], "content": m["content"]} for m in conv["messages"]]


def appliquer_evenement(lignes: list[str], evenement: dict[str, Any]) -> list[str]:
    lignes = list(lignes)
    type_ev = evenement.get("type")
    if type_ev == "statut":
        texte = str(evenement.get("texte", "")).strip()
        if texte:
            lignes.append(f"⏳ {texte}")
    elif type_ev == "outil":
        nom = str(evenement.get("nom", ""))
        statut = evenement.get("statut", "")
        resume = str(evenement.get("resume", "") or nom)
        if statut == "debut":
            lignes.append(f"🔧 {resume} — en cours…")
        elif statut == "ok":
            lignes.append(f"✅ {nom} : {resume}")
        elif statut == "refus":
            lignes.append(f"🚫 {nom} : {resume}")
        else:
            lignes.append(f"⚠️ {nom} : {resume}")
    return lignes


def formater_activite(lignes: list[str]) -> str:
    if not lignes:
        return "_Aucune activité pour ce tour._"
    return "\n".join(f"- {ligne}" for ligne in lignes)


def snapshot_fichiers(dossier: Path | None) -> dict[str, tuple[int, int]]:
    if dossier is None:
        return {}
    dossier = Path(dossier)
    if not dossier.exists():
        return {}
    snapshot: dict[str, tuple[int, int]] = {}
    for fichier in dossier.rglob("*"):
        if fichier.is_file():
            try:
                stat = fichier.stat()
            except OSError:
                continue
            snapshot[str(fichier)] = (stat.st_mtime_ns, stat.st_size)
    return snapshot


def fichiers_modifies(
    dossier: Path | None, avant: dict[str, tuple[int, int]]
) -> list[str]:
    apres = snapshot_fichiers(dossier)
    return sorted(chemin for chemin, etat in apres.items() if avant.get(chemin) != etat)


def formater_footer(
    reponse: Any,
    sortie_dir: Path | None = None,
    *,
    fichiers: list[str] | None = None,
) -> str:
    sources: list[str] = []
    for citation in getattr(reponse, "citations", None) or []:
        identifiant = getattr(citation, "passage_id", "") or ""
        extrait = str(getattr(citation, "extrait", "") or "").strip()
        if extrait:
            sources.append(f"[{identifiant}] {extrait[:160]}")
        else:
            sources.append(f"[{identifiant}]")
    if not sources:
        sources = [f"[{p}]" for p in (getattr(reponse, "passages", None) or [])]
    sources_texte = " ; ".join(sources) if sources else "aucune"

    outils = [str(o) for o in (getattr(reponse, "outils_appeles", None) or [])]
    outils_texte = ", ".join(outils) if outils else "aucun"

    artefacts = [str(a) for a in (getattr(reponse, "artefacts", None) or [])]
    if fichiers is None:
        fichiers = sorted(snapshot_fichiers(sortie_dir))
    else:
        fichiers = sorted(str(f) for f in fichiers)
    if artefacts:
        artefacts_texte = ", ".join(artefacts)
        if fichiers:
            artefacts_texte += " — fichiers : " + ", ".join(f"`{f}`" for f in fichiers)
    elif fichiers:
        artefacts_texte = "fichiers : " + ", ".join(f"`{f}`" for f in fichiers)
    else:
        artefacts_texte = "aucun"

    tokens_in = getattr(reponse, "tokens_in", 0) or 0
    tokens_out = getattr(reponse, "tokens_out", 0) or 0
    cout = getattr(reponse, "cout_usd", 0.0) or 0.0
    latence = getattr(reponse, "latence_s", 0.0) or 0.0
    modele = getattr(reponse, "modele", "") or "—"
    niveau = getattr(reponse, "niveau", "")
    return "\n\n".join(
        [
            "---",
            f"**Sources** : {sources_texte}",
            f"**Outils** : {outils_texte}",
            f"**Artefacts** : {artefacts_texte}",
            (
                f"**Coût** : {tokens_in} tokens in / {tokens_out} tokens out · "
                f"{cout:.4f} USD · {latence:.2f} s · modèle {modele} · niveau N{niveau}"
            ),
        ]
    )


def _message_erreur(exc: BaseException) -> str:
    texte = str(exc).replace("\n", " ").strip()
    return f"{type(exc).__name__} : {texte[:500]}" if texte else type(exc).__name__


def executer_tour(
    *,
    etat: dict[str, Any],
    question: str,
    niveau: int,
    autoriser_excel: bool,
    ressources: Any = None,
    erreur_chargement: str = "",
    racine_sortie: Path | None = None,
) -> Iterator[dict[str, Any]]:
    """Orchestre un tour de chat et produit les mises à jour pour l'UI."""
    etat = etat_mod.normaliser_etat(etat)
    question = str(question or "").strip()
    if not question:
        conv = etat_mod.conversation_active(etat)
        yield {
            "etat": etat,
            "conv_id": conv["id"],
            "messages": _copie_messages(conv),
            "activite": formater_activite([]),
            "termine": True,
        }
        return

    etat = etat_mod.ajouter_message(etat, "user", question)
    conv = etat_mod.conversation_active(etat)
    conv_id = conv["id"]
    memoire_avant = list(conv["memoire"])
    resume_avant = conv["resume"]
    cv = conv.get("cv")

    etat = etat_mod.ajouter_message(etat, "assistant", "")
    index_assistant = len(etat_mod.conversation_active(etat)["messages"]) - 1
    lignes_activite: list[str] = []

    def _rendu(termine: bool) -> dict[str, Any]:
        courante = etat_mod.conversation_active(etat)
        return {
            "etat": etat,
            "conv_id": conv_id,
            "messages": _copie_messages(courante),
            "activite": formater_activite(lignes_activite),
            "termine": termine,
        }

    if erreur_chargement or ressources is None:
        message = f"⚠️ Erreur : {erreur_chargement or 'ressources indisponibles'}"
        etat = etat_mod.maj_message(etat, index_assistant, message)
        memoire = [
            *memoire_avant,
            {"role": "user", "content": question},
            {"role": "assistant", "content": message},
        ]
        etat = etat_mod.maj_memoire(etat, memoire, resume_avant)
        yield _rendu(True)
        return

    yield _rendu(False)

    client = ressources.client
    base = Path(racine_sortie) if racine_sortie is not None else ROOT / "out" / "ui"
    suivi_path = base / "suivi.xlsx"
    sortie_dir = base / "conversations" / conv_id

    avant_fichiers = snapshot_fichiers(sortie_dir)
    texte_reponse = ""
    reponse_finale: Any = None
    erreur: Exception | None = None
    nouveau_resume = resume_avant
    recent: list[dict[str, str]] | None = None

    try:
        historique, nouveau_resume = etat_mod.preparer_tour(
            client, memoire_avant, resume_avant, question
        )
        recent = [*historique, {"role": "user", "content": question}]

        from src.agent.tools import ContexteAgent
        from src.levels.streaming import repondre_en_flux

        cv_markdown = cv.get("markdown") if cv else None
        if cv_markdown:
            retriever = ressources.retriever_pour_cv(cv_markdown)
        else:
            retriever = ressources.retriever_base
        ctx = ContexteAgent(
            offres=ressources.offres,
            passages=ressources.passages,
            profil=ressources.profil,
            client=client,
            retriever=retriever,
            suivi_path=suivi_path,
            sortie_dir=sortie_dir,
            date_reference=None,
            confirmer=lambda description: bool(autoriser_excel),
            cv_markdown=cv_markdown,
            cv_source=f"CV importé : {cv['nom']}" if cv else "",
        )

        for evenement in repondre_en_flux(
            int(niveau),
            client,
            question,
            ctx=ctx,
            retriever=retriever,
            historique=historique,
            resume=nouveau_resume,
        ):
            type_ev = evenement.get("type")
            if type_ev == "token":
                texte_reponse += str(evenement.get("texte", ""))
                etat = etat_mod.maj_message(etat, index_assistant, texte_reponse)
                yield _rendu(False)
            elif type_ev in ("statut", "outil"):
                lignes_activite = appliquer_evenement(lignes_activite, evenement)
                yield _rendu(False)
            elif type_ev == "fin":
                reponse_finale = evenement.get("reponse")
                break
    except Exception as exc:  # noqa: BLE001 - l'UI doit rester debout
        erreur = exc

    if reponse_finale is not None:
        final = str(getattr(reponse_finale, "reponse", "") or "").strip() or texte_reponse.strip()
        footer = formater_footer(
            reponse_finale,
            sortie_dir,
            fichiers=fichiers_modifies(sortie_dir, avant_fichiers),
        )
        affiche = f"{final}\n\n{footer}" if final else footer
        etat = etat_mod.maj_message(etat, index_assistant, affiche)
        base_memoire = (
            recent
            if recent is not None
            else [*memoire_avant, {"role": "user", "content": question}]
        )
        etat = etat_mod.maj_memoire(
            etat,
            [*base_memoire, {"role": "assistant", "content": final or "(pas de réponse)"}],
            nouveau_resume,
        )
    else:
        if erreur is None:
            erreur = RuntimeError("flux terminé sans réponse finale")
        contenu_partiel = texte_reponse.strip()
        ligne_erreur = f"⚠️ Erreur : {_message_erreur(erreur)}"
        affiche = f"{contenu_partiel}\n\n{ligne_erreur}" if contenu_partiel else ligne_erreur
        etat = etat_mod.maj_message(etat, index_assistant, affiche)
        base_memoire = (
            recent
            if recent is not None
            else [*memoire_avant, {"role": "user", "content": question}]
        )
        etat = etat_mod.maj_memoire(
            etat,
            [*base_memoire, {"role": "assistant", "content": affiche}],
            nouveau_resume,
        )

    yield _rendu(True)
