from __future__ import annotations

import json
from collections.abc import Generator, Iterator
from typing import Any

from src.agent.loop import (
    SYSTEME_AGENT,
    SYSTEME_AGENT_SANS_SUIVI,
    Trace,
    _exige_mise_a_jour,
)
from src.agent.tools import (
    OUTILS,
    OUTILS_IRREVERSIBLES,
    executer,
    outils_pour,
    rediger_lettre,
    verifier_lettre,
)

OUTILS_SUIVI = {"lire_suivi", "mettre_a_jour_suivi"}
OUTILS_SANS_SUIVI = [
    outil for outil in OUTILS if outil["function"]["name"] not in OUTILS_SUIVI
]
from src.citations import est_abstention, extraire_citations
from src.config import settings as default_settings
from src.levels.common import SYSTEM_PROMPT, prompt_n1
from src.memoire import construire_messages
from src.offres_meta import collecter_offres
from src.schemas import Citation, ReponseRAG


def _resume_debut(nom: str, arguments: dict[str, Any]) -> str:
    cible = ""
    if nom == "rechercher_offres":
        cible = " ".join(
            str(arguments.get(cle) or "")
            for cle in ("requete", "ville")
            if arguments.get(cle)
        )
    elif nom == "rechercher_corpus":
        cible = str(arguments.get("question") or "")
    elif nom == "scorer_matching":
        ids = arguments.get("offre_ids")
        if isinstance(ids, list) and ids:
            cible = ", ".join(str(identifiant) for identifiant in ids)
    elif "offre_id" in arguments:
        cible = str(arguments.get("offre_id") or "")
        if nom == "mettre_a_jour_suivi" and arguments.get("statut"):
            cible = f"{cible} → {arguments['statut']}"
    if not cible:
        return nom[:300]
    return f"{nom} : {cible}"[:300]


def _resume_fin(nom: str, resultat: dict[str, Any]) -> str:
    if "erreur" in resultat:
        return str(resultat["erreur"])[:300]
    if nom == "rechercher_offres":
        nombre = resultat.get("nombre", 0)
        offres = resultat.get("offres") or []
        if resultat.get("live") or resultat.get("sources"):
            sources = " + ".join(str(s) for s in (resultat.get("sources") or []))
            libelle = "offre live" if nombre == 1 else "offres live"
            resume = f"{nombre} {libelle} ({sources})" if sources else f"{nombre} {libelle}"
        else:
            resume = f"{nombre} résultat(s)"
        if offres:
            ids = ", ".join(str(offre.get("offre_id", "")) for offre in offres[:5])
            resume += f" : {ids}"
        return resume[:300]
    if nom == "rechercher_corpus":
        return f"{len(resultat.get('passages') or [])} passage(s)"[:300]
    if nom == "consulter_offre":
        parties = [str(resultat.get("offre_id", "")), str(resultat.get("titre", ""))]
        return (" : ".join(partie for partie in parties if partie) or "ok")[:300]
    if nom == "scorer_matching":
        return f"{len(resultat.get('classement') or [])} offre(s) classée(s)"[:300]
    if nom == "lire_suivi":
        return f"{resultat.get('nombre', 0)} candidature(s)"[:300]
    if nom == "mettre_a_jour_suivi":
        return (
            f"{resultat.get('action', 'mise à jour')} : "
            f"{resultat.get('offre_id', '')} ({resultat.get('statut', '')})"
        )[:300]
    if nom == "rediger_lettre":
        return f"lettre {resultat.get('offre_id', '')} rédigée"[:300]
    if nom == "verifier_lettre":
        return f"verdict : {resultat.get('verdict', 'indetermine')}"[:300]
    if nom == "adapter_cv":
        return f"CV adapté {resultat.get('offre_id', '')}"[:300]
    return json.dumps(resultat, ensure_ascii=False)[:300]


def _diffuser(
    client: Any, messages: list[dict[str, Any]], **kwargs: Any
) -> Generator[dict[str, Any], None, Any]:
    resultat_llm = None
    for evenement in client.chat_stream(messages, **kwargs):
        if evenement.type == "texte":
            if evenement.texte:
                yield {"type": "token", "texte": evenement.texte}
        elif evenement.type == "fin":
            resultat_llm = evenement.resultat
    if resultat_llm is None:
        raise RuntimeError("Flux LLM terminé sans résultat")
    return resultat_llm


def _n0_en_flux(
    client: Any,
    question: str,
    *,
    historique: list[dict[str, str]] | None,
    resume: str,
    max_tokens: int,
) -> Iterator[dict[str, Any]]:
    messages = construire_messages(SYSTEM_PROMPT, question, historique, resume)
    resultat = yield from _diffuser(
        client,
        messages,
        max_tokens=max_tokens,
        tags={"niveau": 0, "flux": True},
    )
    yield {
        "type": "fin",
        "reponse": ReponseRAG(
            demande=question,
            niveau=0,
            reponse=resultat.text,
            passages=[],
            citations=[],
            abstention=est_abstention(resultat.text),
            modele=resultat.model,
            tokens_in=resultat.tokens_in,
            tokens_out=resultat.tokens_out,
            cout_usd=resultat.cost_usd,
            allowance_usd=resultat.allowance_usd,
            latence_s=resultat.latency_s,
            cache_hit=False,
            finish_reason=resultat.finish_reason or "",
        ),
    }


def _n1_en_flux(
    client: Any,
    question: str,
    *,
    retriever: Any,
    k: int,
    historique: list[dict[str, str]] | None,
    resume: str,
    max_tokens: int,
) -> Iterator[dict[str, Any]]:
    yield {"type": "statut", "texte": "Recherche des passages…"}
    resultats = retriever.search(question, k=k)
    yield {"type": "statut", "texte": "Rédaction…"}
    messages = construire_messages(
        SYSTEM_PROMPT, prompt_n1(question, resultats), historique, resume
    )
    resultat = yield from _diffuser(
        client,
        messages,
        max_tokens=max_tokens,
        tags={"niveau": 1, "flux": True},
    )
    connus = {resultat_p.passage.id for resultat_p in resultats}
    citations = [
        Citation(passage_id=identifiant)
        for identifiant in dict.fromkeys(extraire_citations(resultat.text))
        if identifiant in connus
    ]
    yield {
        "type": "fin",
        "reponse": ReponseRAG(
            demande=question,
            niveau=1,
            reponse=resultat.text,
            passages=[resultat_p.passage.id for resultat_p in resultats],
            citations=citations,
            abstention=est_abstention(resultat.text),
            modele=resultat.model,
            tokens_in=resultat.tokens_in,
            tokens_out=resultat.tokens_out,
            cout_usd=resultat.cost_usd,
            allowance_usd=resultat.allowance_usd,
            latence_s=resultat.latency_s,
            cache_hit=False,
            finish_reason=resultat.finish_reason or "",
        ),
    }


def _n2_en_flux(
    client: Any,
    ctx: Any,
    demande: str,
    *,
    historique: list[dict[str, str]] | None,
    resume: str,
    max_steps: int,
    max_tokens: int,
    inclure_suivi: bool = True,
) -> Generator[dict[str, Any], None, tuple[Trace, ReponseRAG]]:
    if ctx.client is None:
        ctx.client = client
    systeme = SYSTEME_AGENT if inclure_suivi else SYSTEME_AGENT_SANS_SUIVI
    outils = outils_pour(bool(getattr(ctx, "repli_snapshot", True)))
    if not inclure_suivi:
        outils = [
            outil for outil in outils if outil["function"]["name"] not in OUTILS_SUIVI
        ]
    messages: list[dict[str, Any]] = construire_messages(
        systeme, demande, historique, resume
    )
    trace = Trace()
    tokens_in = tokens_out = 0
    cout = allowance = latence = 0.0
    modele = ""
    finish_reason = ""

    final = "Je n'ai pas pu terminer la demande dans la limite d'étapes."
    nudge_envoye = False
    resultats_outils: list[dict[str, Any]] = []
    for etape in range(max_steps):
        yield {
            "type": "statut",
            "texte": f"Étape {etape + 1} : l'assistant réfléchit…",
        }
        resultat = yield from _diffuser(
            client,
            messages,
            tools=outils,
            tool_choice="auto",
            max_tokens=max_tokens,
            tags={"niveau": 2, "etape": etape, "flux": True},
        )
        tokens_in += resultat.tokens_in
        tokens_out += resultat.tokens_out
        cout += resultat.cost_usd
        allowance += resultat.allowance_usd
        latence += resultat.latency_s
        modele = resultat.model
        finish_reason = resultat.finish_reason or finish_reason

        message = (resultat.raw.get("choices") or [{}])[0].get("message") or {}
        messages.append(message)
        trace.etapes.append(
            {
                "etape": etape,
                "outils": [appel["function"]["name"] for appel in resultat.tool_calls],
                "texte": resultat.text[:300],
            }
        )

        if not resultat.tool_calls:
            if (
                inclure_suivi
                and not nudge_envoye
                and not trace.confirmation_demandee
                and "mettre_a_jour_suivi" not in trace.outils
                and _exige_mise_a_jour(demande)
            ):
                nudge_envoye = True
                messages.append(
                    {
                        "role": "system",
                        "content": (
                            "La demande exige une mise à jour du suivi. Appelle "
                            "mettre_a_jour_suivi maintenant, sans redemander : la "
                            "confirmation est gérée par la boucle."
                        ),
                    }
                )
                continue
            final = resultat.text or final
            break

        for appel in resultat.tool_calls:
            nom = appel["function"]["name"]
            try:
                arguments = json.loads(appel["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}

            if not inclure_suivi and nom in OUTILS_SUIVI:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": appel.get("id", ""),
                        "content": json.dumps(
                            {"erreur": f"outil indisponible : {nom}"},
                            ensure_ascii=False,
                        ),
                    }
                )
                yield {
                    "type": "outil",
                    "nom": nom,
                    "arguments": arguments,
                    "statut": "erreur",
                    "resume": "outil désactivé",
                }
                continue

            yield {
                "type": "outil",
                "nom": nom,
                "arguments": arguments,
                "statut": "debut",
                "resume": _resume_debut(nom, arguments),
            }

            if nom in OUTILS_IRREVERSIBLES:
                trace.confirmation_demandee = True
                description = f"{nom} avec {json.dumps(arguments, ensure_ascii=False)}"
                accord = (
                    bool(ctx.confirmer(description))
                    if ctx.confirmer is not None
                    else False
                )
                if not accord:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": appel.get("id", ""),
                            "content": json.dumps(
                                {
                                    "refus": (
                                        "L'utilisateur a refusé l'action. "
                                        "Ne la relance pas et explique-le."
                                    )
                                },
                                ensure_ascii=False,
                            ),
                        }
                    )
                    yield {
                        "type": "outil",
                        "nom": nom,
                        "arguments": arguments,
                        "statut": "refus",
                        "resume": "refusé par l'utilisateur",
                    }
                    continue

            if nom == "rediger_lettre" and arguments.get("offre_id"):
                trace.lettres.append(str(arguments["offre_id"]))
            resultat_outil = executer(ctx, nom, arguments)
            resultats_outils.append(resultat_outil)
            trace.outils.append(nom)
            trace.artefacts.extend(resultat_outil.get("artefacts", []))
            for passage in resultat_outil.get("passages", []):
                identifiant = passage.get("passage_id")
                if identifiant and identifiant not in trace.passages:
                    trace.passages.append(identifiant)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": appel.get("id", ""),
                    "content": json.dumps(resultat_outil, ensure_ascii=False),
                }
            )
            yield {
                "type": "outil",
                "nom": nom,
                "arguments": arguments,
                "statut": "erreur" if "erreur" in resultat_outil else "ok",
                "resume": _resume_fin(nom, resultat_outil),
            }

    connus = {passage.id for passage in ctx.passages}
    citations = [
        Citation(passage_id=identifiant)
        for identifiant in dict.fromkeys(extraire_citations(final))
        if identifiant in connus
    ]
    reponse = ReponseRAG(
        demande=demande,
        niveau=2,
        reponse=final,
        passages=trace.passages,
        citations=citations,
        abstention="je ne sais pas" in final.lower(),
        modele=modele,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cout_usd=cout,
        allowance_usd=allowance,
        latence_s=latence,
        cache_hit=False,
        finish_reason=finish_reason,
        outils_appeles=trace.outils,
        artefacts=sorted(set(trace.artefacts)),
        offres=collecter_offres(getattr(ctx, "offres", {}), resultats_outils, final),
        confirmation_demandee=trace.confirmation_demandee,
    )
    return trace, reponse


def _n2_public(
    client: Any,
    ctx: Any,
    demande: str,
    *,
    historique: list[dict[str, str]] | None,
    resume: str,
    max_steps: int,
    max_tokens: int,
    inclure_suivi: bool = True,
) -> Iterator[dict[str, Any]]:
    _trace, reponse = yield from _n2_en_flux(
        client,
        ctx,
        demande,
        historique=historique,
        resume=resume,
        max_steps=max_steps,
        max_tokens=max_tokens,
        inclure_suivi=inclure_suivi,
    )
    yield {"type": "fin", "reponse": reponse}


def _n3_en_flux(
    client: Any,
    ctx: Any,
    demande: str,
    *,
    historique: list[dict[str, str]] | None,
    resume: str,
    max_steps: int,
    max_tokens: int,
    inclure_suivi: bool = True,
) -> Iterator[dict[str, Any]]:
    trace, base = yield from _n2_en_flux(
        client,
        ctx,
        demande,
        historique=historique,
        resume=resume,
        max_steps=max_steps,
        max_tokens=max_tokens,
        inclure_suivi=inclure_suivi,
    )
    base.niveau = 3
    lettres = list(dict.fromkeys(trace.lettres))
    corrections = 0

    for offre in lettres:
        yield {"type": "statut", "texte": f"Vérification de la lettre {offre}…"}
        arguments = {"offre_id": offre}
        yield {
            "type": "outil",
            "nom": "verifier_lettre",
            "arguments": arguments,
            "statut": "debut",
            "resume": _resume_debut("verifier_lettre", arguments),
        }
        verification = verifier_lettre(ctx, offre)
        if not isinstance(verification, dict):
            verification = {"erreur": "réponse invalide de verifier_lettre"}
        yield {
            "type": "outil",
            "nom": "verifier_lettre",
            "arguments": arguments,
            "statut": "erreur" if "erreur" in verification else "ok",
            "resume": _resume_fin("verifier_lettre", verification),
        }
        if verification.get("verdict") != "corriger":
            continue

        problemes = "; ".join(str(p) for p in verification.get("problemes", []))
        yield {"type": "statut", "texte": f"Correction de la lettre {offre}…"}
        yield {
            "type": "outil",
            "nom": "rediger_lettre",
            "arguments": arguments,
            "statut": "debut",
            "resume": _resume_debut("rediger_lettre", arguments),
        }
        resultat_red = rediger_lettre(
            ctx,
            offre,
            consignes=(
                "Corrige la lettre précédente en supprimant les affirmations "
                f"non sourcées et les citations incorrectes. Problèmes : {problemes}"
            ),
        )
        if not isinstance(resultat_red, dict):
            resultat_red = {}
        yield {
            "type": "outil",
            "nom": "rediger_lettre",
            "arguments": arguments,
            "statut": "erreur" if "erreur" in resultat_red else "ok",
            "resume": _resume_fin("rediger_lettre", resultat_red),
        }

        yield {"type": "statut", "texte": "Nouvelle vérification…"}
        yield {
            "type": "outil",
            "nom": "verifier_lettre",
            "arguments": arguments,
            "statut": "debut",
            "resume": _resume_debut("verifier_lettre", arguments),
        }
        apres = verifier_lettre(ctx, offre)
        if not isinstance(apres, dict):
            apres = {"erreur": "réponse invalide de verifier_lettre"}
        yield {
            "type": "outil",
            "nom": "verifier_lettre",
            "arguments": arguments,
            "statut": "erreur" if "erreur" in apres else "ok",
            "resume": _resume_fin("verifier_lettre", apres),
        }

        corrections += 1
        base.artefacts = sorted(set(base.artefacts + ["rapport_verification"]))
        ajout = (
            f"\n\nVérification après correction ({offre}) : "
            f"{apres.get('verdict', 'indetermine')}."
        )
        base.reponse += ajout
        yield {"type": "token", "texte": ajout}

    base.corrections_appliquees = corrections
    yield {"type": "fin", "reponse": base}


def repondre_en_flux(
    niveau: int,
    client: Any,
    question: str,
    *,
    ctx: Any | None = None,
    retriever: Any | None = None,
    k: int = 8,
    historique: list[dict[str, str]] | None = None,
    resume: str = "",
    max_steps: int = 16,
    max_tokens: int | None = None,
    inclure_suivi: bool = True,
) -> Iterator[dict[str, Any]]:
    if niveau not in (0, 1, 2, 3):
        raise ValueError(f"niveau inconnu : {niveau}")
    if niveau == 1 and retriever is None:
        raise ValueError("retriever requis pour le niveau 1")
    if niveau in (2, 3) and ctx is None:
        raise ValueError(f"ctx requis pour le niveau {niveau}")

    defaut = default_settings.max_tokens_answer if niveau in (0, 1) else 1200
    mt = max_tokens or defaut

    if niveau == 0:
        return _n0_en_flux(
            client, question, historique=historique, resume=resume, max_tokens=mt
        )
    if niveau == 1:
        return _n1_en_flux(
            client,
            question,
            retriever=retriever,
            k=k,
            historique=historique,
            resume=resume,
            max_tokens=mt,
        )
    if niveau == 2:
        return _n2_public(
            client,
            ctx,
            question,
            historique=historique,
            resume=resume,
            max_steps=max_steps,
            max_tokens=mt,
            inclure_suivi=inclure_suivi,
        )
    return _n3_en_flux(
        client,
        ctx,
        question,
        historique=historique,
        resume=resume,
        max_steps=max_steps,
        max_tokens=mt,
        inclure_suivi=inclure_suivi,
    )
