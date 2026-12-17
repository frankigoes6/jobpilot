from __future__ import annotations

import copy
import hashlib
import json
import shutil
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from src.agent.loop import SYSTEME_AGENT_SANS_SUIVI
from src.agent.tools import OUTILS, ContexteAgent
from src.config import ROOT, settings
from src.levels import streaming
from src.levels.common import SYSTEM_PROMPT, prompt_n1
from src.levels.streaming import repondre_en_flux
from src.llm.client import EvenementFlux, LLMResult
from src.rag.retriever import Resultat
from src.schemas import CVProfil, Offre, PassageDoc

HISTORIQUE: list[dict[str, str]] = [
    {"role": "user", "content": "Je cherche une alternance data."},
    {"role": "assistant", "content": "Sur Paris ou Lyon ?"},
]
RESUME = "Le candidat cherche une alternance data à Paris."


def _resultat(
    texte: str,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
    tokens_in: int = 10,
    tokens_out: int = 5,
    cout_usd: float = 0.001,
    allowance_usd: float = 0.0005,
    latence_s: float = 0.25,
    finish_reason: str | None = None,
) -> LLMResult:
    message: dict[str, Any] = {"role": "assistant", "content": texte}
    if tool_calls:
        message["tool_calls"] = tool_calls
    raison = finish_reason
    if raison is None:
        raison = "tool_calls" if tool_calls else "stop"
    raw = {
        "choices": [{"message": message, "finish_reason": raison}],
        "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
    }
    return LLMResult(
        text=texte.strip(),
        raw=raw,
        model="faux-modele",
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cout_usd,
        allowance_usd=allowance_usd,
        latency_s=latence_s,
        finish_reason=raison,
        tool_calls=tool_calls or [],
    )


class FauxClientFlux:
    def __init__(
        self, reponses: list[dict[str, Any]], *, chat_reponse: str = "Réponse."
    ) -> None:
        self.reponses = list(reponses)
        self.appels: list[dict[str, Any]] = []
        self.chat_appels: list[dict[str, Any]] = []
        self.chat_reponse = chat_reponse

    def chat_stream(self, messages: Any, **kwargs: Any):
        self.appels.append(
            {
                "messages": copy.deepcopy(list(messages)),
                "kwargs": kwargs,
            }
        )
        if len(self.appels) > len(self.reponses):
            raise AssertionError(
                f"chat_stream appelé {len(self.appels)} fois pour "
                f"{len(self.reponses)} réponses scriptées"
            )
        spec = self.reponses[len(self.appels) - 1]
        return self._generer(spec)

    def _generer(self, spec: dict[str, Any]):
        for morceau in spec.get("raisonnement", []):
            yield EvenementFlux(type="raisonnement", texte=morceau)
        texte = spec.get("texte", "")
        morceaux = spec.get("morceaux") or ([texte] if texte else [])
        for morceau in morceaux:
            yield EvenementFlux(type="texte", texte=morceau)
        yield EvenementFlux(
            type="fin",
            resultat=_resultat(
                texte,
                tool_calls=spec.get("tool_calls"),
                finish_reason=spec.get("finish_reason"),
                **spec.get("resultat_kwargs", {}),
            ),
        )

    def chat(self, messages: Any, **kwargs: Any) -> LLMResult:
        self.chat_appels.append(
            {
                "messages": (
                    messages
                    if isinstance(messages, str)
                    else copy.deepcopy(list(messages))
                ),
                "kwargs": kwargs,
            }
        )
        return _resultat(self.chat_reponse)


class FauxRetriever:
    def __init__(self, resultats: list[Resultat] | None = None) -> None:
        self.resultats = resultats or []
        self.appels: list[tuple[str, int]] = []

    def search(self, question: str, k: int = 8) -> list[Resultat]:
        self.appels.append((question, k))
        return self.resultats


def _passages_n1() -> list[Resultat]:
    p1 = PassageDoc(
        id="O101§1",
        doc_id="O101",
        doc_type="offre",
        offre_id="O101",
        section="Description",
        numero=1,
        texte="Alternance data analyst Python SQL.",
    )
    p2 = PassageDoc(
        id="CV§1",
        doc_id="cv",
        doc_type="cv",
        section="Compétences",
        numero=1,
        texte="Python et SQL.",
    )
    return [Resultat(passage=p1, score=0.9), Resultat(passage=p2, score=0.8)]


def _offre(code: str = "O001", titre: str = "Alternance Data Analyst") -> Offre:
    return Offre(
        id=f"jooble:{code}",
        source="jooble",
        source_id=code,
        titre=titre,
        entreprise="TestCorp",
        ville="Paris",
        contrat="Alternance",
        description="Python, SQL, data analyse.",
    )


def _contexte(
    tmp_path: Path,
    *,
    offres: dict[str, Offre] | None = None,
    passages: list[PassageDoc] | None = None,
    confirmer: Any = None,
    client: Any = None,
    suivi_path: Path | None = None,
) -> ContexteAgent:
    return ContexteAgent(
        offres=offres if offres is not None else {},
        passages=passages if passages is not None else [],
        profil=CVProfil(nom="Mathis Bretonne", competences=["python", "sql"]),
        client=client,
        suivi_path=suivi_path or (tmp_path / "suivi.xlsx"),
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
        confirmer=confirmer,
    )


def test_n0_flux_tokens_et_reponse_finale() -> None:
    client = FauxClientFlux(
        [{"texte": "Réponse simple.", "morceaux": ["Réponse ", "simple."]}]
    )
    evenements = list(repondre_en_flux(0, client, "Bonjour"))
    tokens = "".join(e["texte"] for e in evenements if e["type"] == "token")
    assert tokens == "Réponse simple."
    assert [e["type"] for e in evenements].count("fin") == 1
    assert evenements[-1]["type"] == "fin"
    reponse = evenements[-1]["reponse"]
    assert reponse.niveau == 0
    assert reponse.reponse == "Réponse simple."
    assert reponse.passages == []
    assert reponse.citations == []
    assert reponse.abstention is False
    assert reponse.cache_hit is False
    assert reponse.finish_reason == "stop"
    assert reponse.modele == "faux-modele"
    assert reponse.tokens_in == 10
    assert reponse.tokens_out == 5
    assert client.appels[0]["kwargs"]["tags"] == {"niveau": 0, "flux": True}
    assert client.appels[0]["kwargs"]["max_tokens"] == settings.max_tokens_answer
    assert client.appels[0]["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Bonjour"},
    ]


def test_n0_memoire_et_raisonnement_ignore() -> None:
    client = FauxClientFlux(
        [
            {
                "texte": "Visible.",
                "raisonnement": ["réflexion"],
                "morceaux": ["Visible."],
            }
        ]
    )
    evenements = list(
        repondre_en_flux(0, client, "Et à Lyon ?", historique=HISTORIQUE, resume=RESUME)
    )
    tokens = [e["texte"] for e in evenements if e["type"] == "token"]
    assert tokens == ["Visible."]
    messages = client.appels[0]["messages"]
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "system"
    assert RESUME in messages[1]["content"]
    assert messages[2:4] == HISTORIQUE
    assert messages[-1] == {"role": "user", "content": "Et à Lyon ?"}
    assert evenements[-1]["reponse"].abstention is False


def test_n0_abstention_et_max_tokens() -> None:
    client = FauxClientFlux([{"texte": "Je ne sais pas."}])
    evenements = list(repondre_en_flux(0, client, "Inconnu ?", max_tokens=77))
    assert client.appels[0]["kwargs"]["max_tokens"] == 77
    assert evenements[-1]["reponse"].abstention is True


def test_n1_flux_recherche_citations_filtrees_et_fin() -> None:
    resultats = _passages_n1()
    retriever = FauxRetriever(resultats)
    client = FauxClientFlux(
        [
            {
                "texte": "Voir [O101§1] et [O999§1].",
                "morceaux": ["Voir [O101§1]", " et [O999§1]."],
            }
        ]
    )
    evenements = list(
        repondre_en_flux(1, client, "Quelles offres ?", retriever=retriever, k=5)
    )
    statuts = [e["texte"] for e in evenements if e["type"] == "statut"]
    assert statuts[:2] == ["Recherche des passages…", "Rédaction…"]
    assert retriever.appels == [("Quelles offres ?", 5)]
    messages = client.appels[0]["messages"]
    assert messages == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt_n1("Quelles offres ?", resultats)},
    ]
    assert client.appels[0]["kwargs"]["tags"] == {"niveau": 1, "flux": True}
    tokens = "".join(e["texte"] for e in evenements if e["type"] == "token")
    assert tokens == "Voir [O101§1] et [O999§1]."
    reponse = evenements[-1]["reponse"]
    assert reponse.niveau == 1
    assert reponse.passages == ["O101§1", "CV§1"]
    assert [citation.passage_id for citation in reponse.citations] == ["O101§1"]
    assert reponse.abstention is False


def test_n1_abstention() -> None:
    retriever = FauxRetriever(_passages_n1())
    client = FauxClientFlux([{"texte": "Je ne sais pas."}])
    evenements = list(repondre_en_flux(1, client, "Question", retriever=retriever))
    assert evenements[-1]["reponse"].abstention is True


def test_n2_flux_tool_call_et_reponse_finale(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, offres={"O001": _offre()})
    appel_outil = {
        "id": "call_1",
        "type": "function",
        "function": {
            "name": "rechercher_offres",
            "arguments": json.dumps({"requete": "data analyst"}),
        },
    }
    client = FauxClientFlux(
        [
            {"texte": "", "tool_calls": [appel_outil]},
            {"texte": "Voici O001.", "morceaux": ["Voici ", "O001."]},
        ]
    )
    evenements = list(
        repondre_en_flux(2, client, "Trouve une offre", ctx=ctx, max_steps=4)
    )
    assert ctx.client is client
    outil = [e for e in evenements if e["type"] == "outil"]
    assert [e["statut"] for e in outil] == ["debut", "ok"]
    assert all(e["nom"] == "rechercher_offres" for e in outil)
    assert outil[0]["arguments"] == {"requete": "data analyst"}
    assert "data analyst" in outil[0]["resume"]
    assert "1 résultat(s)" in outil[1]["resume"]
    assert len(outil[1]["resume"]) <= 300
    tokens = "".join(e["texte"] for e in evenements if e["type"] == "token")
    assert tokens == "Voici O001."
    reponse = evenements[-1]["reponse"]
    assert reponse.niveau == 2
    assert reponse.reponse == "Voici O001."
    assert reponse.outils_appeles == ["rechercher_offres"]
    assert reponse.cache_hit is False
    assert reponse.tokens_in == 20
    assert reponse.tokens_out == 10
    assert reponse.latence_s == pytest.approx(0.5)
    assert reponse.finish_reason == "stop"
    assert len(client.appels) == 2
    assert client.appels[0]["kwargs"]["tags"] == {
        "niveau": 2,
        "etape": 0,
        "flux": True,
    }
    assert client.appels[0]["kwargs"]["max_tokens"] == 1200
    assert client.appels[0]["kwargs"]["tool_choice"] == "auto"
    assert client.appels[0]["kwargs"]["tools"]
    messages_etape2 = client.appels[1]["messages"]
    messages_outil = [m for m in messages_etape2 if m.get("role") == "tool"]
    assert len(messages_outil) == 1
    assert messages_outil[0]["tool_call_id"] == "call_1"
    contenu = json.loads(messages_outil[0]["content"])
    assert contenu["requete"] == "data analyst"
    assert contenu["nombre"] == 1
    assert contenu["offres"][0]["offre_id"] == "O001"
    statuts = [e["texte"] for e in evenements if e["type"] == "statut"]
    assert "Étape 1 : l'assistant réfléchit…" in statuts
    assert "Étape 2 : l'assistant réfléchit…" in statuts


def test_n2_confirmation_refusee_ne_touche_pas_le_suivi(tmp_path: Path) -> None:
    suivi = tmp_path / "suivi.xlsx"
    shutil.copyfile(ROOT / "data" / "suivi" / "suivi_demo.xlsx", suivi)
    avant = hashlib.sha256(suivi.read_bytes()).hexdigest()
    descriptions: list[str] = []

    def refuser(description: str) -> bool:
        descriptions.append(description)
        return False

    ctx = _contexte(
        tmp_path,
        offres={"O084": _offre("O084")},
        suivi_path=suivi,
        confirmer=refuser,
    )
    appel = {
        "id": "call_maj",
        "type": "function",
        "function": {
            "name": "mettre_a_jour_suivi",
            "arguments": json.dumps({"offre_id": "O084", "statut": "Postulé"}),
        },
    }
    client = FauxClientFlux(
        [{"texte": "", "tool_calls": [appel]}, {"texte": "Action refusée."}]
    )
    evenements = list(
        repondre_en_flux(
            2, client, "Ajoute O084 au suivi", ctx=ctx, max_steps=4
        )
    )
    apres = hashlib.sha256(suivi.read_bytes()).hexdigest()
    assert apres == avant
    outil = [e for e in evenements if e["type"] == "outil"]
    assert [e["statut"] for e in outil] == ["debut", "refus"]
    assert outil[1]["resume"] == "refusé par l'utilisateur"
    assert descriptions == [
        "mettre_a_jour_suivi avec "
        + json.dumps({"offre_id": "O084", "statut": "Postulé"}, ensure_ascii=False)
    ]
    reponse = evenements[-1]["reponse"]
    assert reponse.confirmation_demandee is True
    assert reponse.outils_appeles == []
    assert reponse.reponse == "Action refusée."
    messages_etape2 = client.appels[1]["messages"]
    refus = [m for m in messages_etape2 if m.get("role") == "tool"]
    assert len(refus) == 1
    assert refus[0]["tool_call_id"] == "call_maj"
    assert "refus" in json.loads(refus[0]["content"])


def test_n2_nudge_mise_a_jour_envoye_une_seule_fois(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, offres={"O084": _offre("O084")})
    client = FauxClientFlux(
        [
            {"texte": "Je vais vérifier."},
            {"texte": "Suivi mis à jour."},
        ]
    )
    evenements = list(
        repondre_en_flux(
            2, client, "ajoute O084 au suivi", ctx=ctx, max_steps=4
        )
    )
    assert len(client.appels) == 2
    nudge = [
        m
        for m in client.appels[1]["messages"]
        if m.get("role") == "system"
        and "La demande exige une mise à jour" in m.get("content", "")
    ]
    assert len(nudge) == 1
    assert any(
        m.get("role") == "assistant" and m.get("content") == "Je vais vérifier."
        for m in client.appels[1]["messages"]
    )
    assert evenements[-1]["reponse"].reponse == "Suivi mis à jour."
    assert evenements[-1]["reponse"].outils_appeles == []


def test_n3_flux_verifie_corrige_et_reverifie(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    passages = [
        PassageDoc(
            id="CV§1",
            doc_id="cv",
            doc_type="cv",
            section="Compétences",
            numero=1,
            texte="Python, SQL.",
        ),
        PassageDoc(
            id="O001§1",
            doc_id="O001",
            doc_type="offre",
            offre_id="O001",
            section="Description",
            numero=1,
            texte="Alternance data analyst Python SQL.",
        ),
    ]
    ctx = _contexte(tmp_path, offres={"O001": _offre()}, passages=passages)
    appel = {
        "id": "call_lettre",
        "type": "function",
        "function": {
            "name": "rediger_lettre",
            "arguments": json.dumps({"offre_id": "O001"}),
        },
    }
    client = FauxClientFlux(
        [
            {"texte": "", "tool_calls": [appel]},
            {"texte": "Lettre prête."},
        ],
        chat_reponse="Candidature [CV§1] [O001§1].",
    )
    verifications = iter(
        [
            {"verdict": "corriger", "problemes": ["citation inventée"]},
            {"verdict": "ok", "problemes": []},
        ]
    )
    appels_verif: list[tuple[Any, str]] = []

    def faux_verifier(context: Any, offre: str) -> dict[str, Any]:
        appels_verif.append((context, offre))
        return next(verifications)

    appels_redaction: list[dict[str, Any]] = []

    def faux_rediger(
        context: Any, offre: str, consignes: str = ""
    ) -> dict[str, Any]:
        appels_redaction.append(
            {"ctx": context, "offre": offre, "consignes": consignes}
        )
        return {"offre_id": offre, "artefacts": ["lettre"]}

    monkeypatch.setattr(streaming, "verifier_lettre", faux_verifier)
    monkeypatch.setattr(streaming, "rediger_lettre", faux_rediger)

    evenements = list(
        repondre_en_flux(
            3, client, "Rédige une lettre pour O001.", ctx=ctx, max_steps=4
        )
    )
    assert (ctx.sortie_dir / "lettres" / "O001_lettre.md").exists()
    statuts = [e["texte"] for e in evenements if e["type"] == "statut"]
    assert "Vérification de la lettre O001…" in statuts
    assert "Correction de la lettre O001…" in statuts
    assert "Nouvelle vérification…" in statuts
    assert len(appels_verif) == 2
    assert [offre for _, offre in appels_verif] == ["O001", "O001"]
    assert all(context is ctx for context, _ in appels_verif)
    assert len(appels_redaction) == 1
    assert appels_redaction[0]["offre"] == "O001"
    assert "citation inventée" in appels_redaction[0]["consignes"]
    outil = [e for e in evenements if e["type"] == "outil"]
    assert [e["nom"] for e in outil] == [
        "rediger_lettre",
        "rediger_lettre",
        "verifier_lettre",
        "verifier_lettre",
        "rediger_lettre",
        "rediger_lettre",
        "verifier_lettre",
        "verifier_lettre",
    ]
    assert [e["statut"] for e in outil] == [
        "debut",
        "ok",
        "debut",
        "ok",
        "debut",
        "ok",
        "debut",
        "ok",
    ]
    tokens = [e["texte"] for e in evenements if e["type"] == "token"]
    assert tokens[-1] == "\n\nVérification après correction (O001) : ok."
    assert evenements[-1]["type"] == "fin"
    reponse = evenements[-1]["reponse"]
    assert reponse.niveau == 3
    assert reponse.corrections_appliquees == 1
    assert "rapport_verification" in reponse.artefacts
    assert "lettre" in reponse.artefacts
    assert reponse.reponse == (
        "Lettre prête.\n\nVérification après correction (O001) : ok."
    )
    assert "".join(tokens) == reponse.reponse
    assert reponse.outils_appeles == ["rediger_lettre"]


def test_erreurs_api_propagees() -> None:
    class ClientCasse:
        def chat_stream(self, messages: Any, **kwargs: Any):
            yield EvenementFlux(type="texte", texte="A")
            raise RuntimeError("boom")

    flux = repondre_en_flux(0, ClientCasse(), "Question")
    with pytest.raises(RuntimeError, match="boom"):
        list(flux)


def test_parametres_manquants_levent_value_error() -> None:
    client = FauxClientFlux([])
    with pytest.raises(ValueError):
        repondre_en_flux(1, client, "Q")
    with pytest.raises(ValueError):
        repondre_en_flux(2, client, "Q")
    with pytest.raises(ValueError):
        repondre_en_flux(3, client, "Q")
    with pytest.raises(ValueError):
        repondre_en_flux(4, client, "Q")


def _intercaler(
    generateurs: list[Any],
) -> list[list[dict[str, Any]]]:
    resultats: list[list[dict[str, Any]]] = [[] for _ in generateurs]
    actifs = list(enumerate(generateurs))
    while actifs:
        suivants = []
        for index, generateur in actifs:
            try:
                resultats[index].append(next(generateur))
            except StopIteration:
                continue
            suivants.append((index, generateur))
        actifs = suivants
    return resultats


def test_generateurs_independants_en_parallele(tmp_path: Path) -> None:
    ctx1 = _contexte(tmp_path / "a")
    ctx2 = _contexte(tmp_path / "b")
    client1 = FauxClientFlux([{"texte": "Premier."}])
    client2 = FauxClientFlux([{"texte": "Second."}])
    flux1 = repondre_en_flux(2, client1, "Question 1", ctx=ctx1, max_steps=2)
    flux2 = repondre_en_flux(2, client2, "Question 2", ctx=ctx2, max_steps=2)
    ev1, ev2 = _intercaler([flux1, flux2])
    assert ev1[-1]["reponse"].reponse == "Premier."
    assert ev2[-1]["reponse"].reponse == "Second."
    assert ctx1.client is client1
    assert ctx2.client is client2


def _noms_outils(kwargs: dict[str, Any]) -> list[str]:
    return [outil["function"]["name"] for outil in kwargs.get("tools") or []]


def test_n2_sans_suivi_exclut_outils_et_prompt_et_refuse_appel(tmp_path: Path) -> None:
    suivi = tmp_path / "suivi.xlsx"
    shutil.copyfile(ROOT / "data" / "suivi" / "suivi_demo.xlsx", suivi)
    avant = hashlib.sha256(suivi.read_bytes()).hexdigest()
    ctx = _contexte(
        tmp_path,
        offres={"O084": _offre("O084")},
        suivi_path=suivi,
        confirmer=lambda _: False,
    )
    appels = [
        {
            "id": "call_lire",
            "type": "function",
            "function": {"name": "lire_suivi", "arguments": "{}"},
        },
        {
            "id": "call_maj",
            "type": "function",
            "function": {
                "name": "mettre_a_jour_suivi",
                "arguments": json.dumps({"offre_id": "O084", "statut": "Postulé"}),
            },
        },
    ]
    client = FauxClientFlux(
        [{"texte": "", "tool_calls": appels}, {"texte": "Terminé."}]
    )
    evenements = list(
        repondre_en_flux(
            2,
            client,
            "ajoute O084 au suivi",
            ctx=ctx,
            max_steps=4,
            inclure_suivi=False,
        )
    )

    noms = _noms_outils(client.appels[0]["kwargs"])
    assert len(noms) == 10
    assert "lire_suivi" not in noms
    assert "mettre_a_jour_suivi" not in noms
    assert set(noms) == {
        "rechercher_offres",
        "rechercher_corpus",
        "consulter_offre",
        "scorer_matching",
        "rediger_lettre",
        "verifier_lettre",
        "adapter_cv",
        "lire_lettre",
        "modifier_lettre",
        "modifier_cv",
    }
    systeme = client.appels[0]["messages"][0]["content"]
    assert systeme == SYSTEME_AGENT_SANS_SUIVI
    assert "suivi" not in systeme.lower()
    assert "excel" not in systeme.lower()
    assert "mettre_a_jour_suivi" not in systeme

    # Pas de nudge de mise a jour, et les appels exclus ne sont pas executes.
    assert len(client.appels) == 2
    assert not any(
        m.get("role") == "system" and "mise à jour" in m.get("content", "")
        for m in client.appels[1]["messages"]
    )
    outils = [e for e in evenements if e["type"] == "outil"]
    assert [e["nom"] for e in outils] == ["lire_suivi", "mettre_a_jour_suivi"]
    assert [e["statut"] for e in outils] == ["erreur", "erreur"]
    messages_outil = [
        m for m in client.appels[1]["messages"] if m.get("role") == "tool"
    ]
    assert [m["tool_call_id"] for m in messages_outil] == ["call_lire", "call_maj"]
    for message in messages_outil:
        assert "erreur" in json.loads(message["content"])
    reponse = evenements[-1]["reponse"]
    assert reponse.reponse == "Terminé."
    assert reponse.outils_appeles == []
    assert reponse.artefacts == []
    assert reponse.confirmation_demandee is False
    assert hashlib.sha256(suivi.read_bytes()).hexdigest() == avant


def test_n2_par_defaut_garde_les_neuf_outils(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path, offres={"O084": _offre("O084")})
    client = FauxClientFlux([{"texte": "Bonjour."}])
    evenements = list(repondre_en_flux(2, client, "Bonjour", ctx=ctx))
    noms = _noms_outils(client.appels[0]["kwargs"])
    assert noms == [outil["function"]["name"] for outil in OUTILS]
    assert len(noms) == 12
    assert "lire_suivi" in noms
    assert "mettre_a_jour_suivi" in noms
    assert client.appels[0]["messages"][0]["content"] == streaming.SYSTEME_AGENT
    assert evenements[-1]["reponse"].reponse == "Bonjour."
