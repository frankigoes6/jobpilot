from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from src.agent.tools import ContexteAgent, rediger_lettre, verifier_lettre
from src.api import server
from src.config import Settings
from src.levels import streaming
from src.levels.streaming import repondre_en_flux
from src.llm.client import (
    EFFORTS_RAISONNEMENT,
    EvenementFlux,
    LLMClient,
    LLMResult,
    normaliser_effort_raisonnement,
)
from src.rag.retriever import Resultat
from src.schemas import Citation, CVProfil, Offre, PassageDoc, ReponseRAG
from src.ui import etat as E
from src.ui.chat import executer_tour


def test_normaliser_effort_raisonnement() -> None:
    assert EFFORTS_RAISONNEMENT == ("low", "medium", "high")
    assert normaliser_effort_raisonnement("low") == "low"
    assert normaliser_effort_raisonnement("medium") == "medium"
    assert normaliser_effort_raisonnement("high") == "high"
    assert normaliser_effort_raisonnement("  HIGH ") == "high"
    assert normaliser_effort_raisonnement("Medium") == "medium"
    for invalide in (None, "", "  ", "max", 3, 1.5, ["high"], {"x": 1}):
        assert normaliser_effort_raisonnement(invalide) == "low"


def _resultat(
    texte: str,
    *,
    tool_calls: list[dict[str, Any]] | None = None,
) -> LLMResult:
    raison = "tool_calls" if tool_calls else "stop"
    message: dict[str, Any] = {"role": "assistant", "content": texte}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return LLMResult(
        text=texte.strip(),
        raw={
            "choices": [{"message": message, "finish_reason": raison}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        },
        model="faux-modele",
        tokens_in=10,
        tokens_out=5,
        cost_usd=0.001,
        allowance_usd=0.0005,
        latency_s=0.25,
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
        self.appels.append({"messages": copy.deepcopy(list(messages)), "kwargs": kwargs})
        spec = self.reponses[len(self.appels) - 1]
        for morceau in spec.get("raisonnement", []):
            yield EvenementFlux(type="raisonnement", texte=morceau)
        texte = spec.get("texte", "")
        for morceau in spec.get("morceaux") or ([texte] if texte else []):
            yield EvenementFlux(type="texte", texte=morceau)
        yield EvenementFlux(
            type="fin",
            resultat=_resultat(texte, tool_calls=spec.get("tool_calls")),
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
    def search(self, question: str, k: int = 8) -> list[Resultat]:
        p1 = PassageDoc(
            id="O101§1",
            doc_id="O101",
            doc_type="offre",
            offre_id="O101",
            section="Description",
            numero=1,
            texte="Alternance data analyst Python SQL.",
        )
        return [Resultat(passage=p1, score=0.9)]


def _offre() -> Offre:
    return Offre(
        id="jooble:O001",
        source="jooble",
        source_id="O001",
        titre="Alternance Data Analyst",
        entreprise="TestCorp",
        ville="Paris",
        contrat="Alternance",
        description="Python, SQL, data analyse.",
    )


def _contexte(tmp_path: Path, *, client: Any = None) -> ContexteAgent:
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
    return ContexteAgent(
        offres={"O001": _offre()},
        passages=passages,
        profil=CVProfil(nom="Mathis Bretonne", competences=["python", "sql"]),
        client=client,
        suivi_path=tmp_path / "suivi.xlsx",
        sortie_dir=tmp_path / "out",
        date_reference=date(2026, 12, 3),
    )


def test_flux_n0_n1_recoivent_effort_et_defaut_low() -> None:
    client_high = FauxClientFlux([{"texte": "Réponse."}])
    list(repondre_en_flux(0, client_high, "Bonjour", reasoning_effort="high"))
    assert client_high.appels[0]["kwargs"]["reasoning_effort"] == "high"

    client_defaut = FauxClientFlux([{"texte": "Réponse."}])
    list(repondre_en_flux(0, client_defaut, "Bonjour"))
    assert client_defaut.appels[0]["kwargs"]["reasoning_effort"] == "low"

    client_n1 = FauxClientFlux([{"texte": "Voir [O101§1]."}])
    list(
        repondre_en_flux(
            1,
            client_n1,
            "Question",
            retriever=FauxRetriever(),
            reasoning_effort="  HIGH ",
        )
    )
    assert client_n1.appels[0]["kwargs"]["reasoning_effort"] == "high"

    client_n1_defaut = FauxClientFlux([{"texte": "Voir [O101§1]."}])
    list(repondre_en_flux(1, client_n1_defaut, "Question", retriever=FauxRetriever()))
    assert client_n1_defaut.appels[0]["kwargs"]["reasoning_effort"] == "low"


def test_flux_n2_effort_propage_et_ctx_affecte(tmp_path: Path) -> None:
    ctx = _contexte(tmp_path)
    client = FauxClientFlux(
        [
            {"texte": "", "tool_calls": []},
            {"texte": "Fini."},
        ]
    )
    list(
        repondre_en_flux(
            2,
            client,
            "Bonjour",
            ctx=ctx,
            max_steps=2,
            reasoning_effort="medium",
        )
    )
    assert ctx.reasoning_effort == "medium"
    assert all(a["kwargs"]["reasoning_effort"] == "medium" for a in client.appels)

    ctx_defaut = _contexte(tmp_path / "defaut")
    client_defaut = FauxClientFlux([{"texte": "Fini."}])
    list(repondre_en_flux(2, client_defaut, "Bonjour", ctx=ctx_defaut, max_steps=2))
    assert ctx_defaut.reasoning_effort == "low"
    assert client_defaut.appels[0]["kwargs"]["reasoning_effort"] == "low"


def test_flux_n3_effort_propage_a_la_correction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _contexte(tmp_path)
    appel = {
        "id": "call_lettre",
        "type": "function",
        "function": {
            "name": "rediger_lettre",
            "arguments": json.dumps({"offre_id": "O001"}),
        },
    }
    client = FauxClientFlux([{"texte": "", "tool_calls": [appel]}, {"texte": "Lettre prête."}])
    vus: list[str] = []

    def faux_rediger(context: Any, offre: str, consignes: str = "") -> dict[str, Any]:
        vus.append(context.reasoning_effort)
        return {"offre_id": offre, "artefacts": ["lettre"]}

    def faux_verifier(context: Any, offre: str) -> dict[str, Any]:
        vus.append(context.reasoning_effort)
        return {"verdict": "ok", "problemes": []}

    monkeypatch.setattr(streaming, "verifier_lettre", faux_verifier)
    monkeypatch.setattr(streaming, "rediger_lettre", faux_rediger)

    list(
        repondre_en_flux(
            3, client, "Rédige une lettre", ctx=ctx, max_steps=2, reasoning_effort="high"
        )
    )
    assert vus and set(vus) == {"high"}
    assert all(a["kwargs"]["reasoning_effort"] == "high" for a in client.appels)


def test_outils_lettres_utilisent_effort_du_contexte(tmp_path: Path) -> None:
    client = FauxClientFlux(
        [],
        chat_reponse='{"verdict": "ok", "problemes": []}',
    )
    ctx = _contexte(tmp_path, client=client)
    assert ctx.reasoning_effort == "low"
    rediger_lettre(ctx, "O001")
    assert client.chat_appels[-1]["kwargs"]["reasoning_effort"] == "low"
    verifier_lettre(ctx, "O001")
    assert client.chat_appels[-1]["kwargs"]["reasoning_effort"] == "low"

    ctx_high = _contexte(tmp_path / "high", client=client)
    ctx_high.reasoning_effort = "high"
    rediger_lettre(ctx_high, "O001")
    assert client.chat_appels[-1]["kwargs"]["reasoning_effort"] == "high"
    verifier_lettre(ctx_high, "O001")
    assert client.chat_appels[-1]["kwargs"]["reasoning_effort"] == "high"

    ctx_invalide = ContexteAgent(
        offres={},
        passages=[],
        profil=CVProfil(nom="Test"),
        reasoning_effort="invalide",
    )
    assert ctx_invalide.reasoning_effort == "low"


def test_client_llm_payload_reasoning_effort(tmp_path: Path) -> None:
    vus: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vus.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            },
        )

    settings = Settings(_env_file=None, opencode_api_key="test")
    client = LLMClient(
        settings=settings,
        enable_cache=False,
        cache_dir=tmp_path / "cache",
        log_path=tmp_path / "llm.jsonl",
    )
    client._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://mock.test/v1",
        headers={"Authorization": "Bearer test"},
    )
    client.chat("bonjour")
    client.chat("bonjour", reasoning_effort="high")
    client.chat("bonjour", reasoning_effort="medium")
    assert [p["reasoning_effort"] for p in vus] == ["low", "high", "medium"]


class _FakeRessources:
    def __init__(self) -> None:
        self.client = object()
        self.passages: list[Any] = []
        self.profil = CVProfil(nom="Test")
        self.retriever_base = object()

    def retriever_pour_cv(self, markdown: str) -> Any:
        return object()


def test_api_chat_transmet_reasoning_effort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "RACINE_SORTIE", tmp_path)
    monkeypatch.setattr(server, "charger_ressources", lambda: _FakeRessources())
    vus: list[Any] = []

    def faux_executer_tour(**kwargs: Any):
        vus.append(kwargs.get("reasoning_effort"))
        yield {
            "termine": True,
            "etat": E.normaliser_etat(None),
            "footer": "",
            "erreur": "",
            "reponse_finale": None,
            "fichiers_modifies": [],
            "message_final": "ok",
        }

    monkeypatch.setattr(server, "executer_tour", faux_executer_tour)
    client = TestClient(server.create_app())
    for body, attendu in (
        ({"question": "q", "niveau": 2, "reasoning_effort": "high"}, "high"),
        ({"question": "q", "niveau": 2, "reasoning_effort": "medium"}, "medium"),
        ({"question": "q", "niveau": 2}, "low"),
        ({"question": "q", "niveau": 2, "reasoning_effort": "max"}, "low"),
        ({"question": "q", "niveau": 2, "reasoning_effort": 42}, "low"),
    ):
        reponse = client.post("/api/chat", json=body)
        assert reponse.status_code == 200
        assert reponse.headers["content-type"].startswith("text/event-stream")
        assert "event: fin" in reponse.text
        assert vus[-1] == attendu


def test_executer_tour_transmet_effort_a_ctx_et_flux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vus: dict[str, Any] = {}

    def faux_flux(
        niveau: int,
        client: Any,
        question: str,
        *,
        ctx: Any = None,
        retriever: Any = None,
        historique: Any = None,
        resume: str = "",
        **kwargs: Any,
    ):
        vus["effort_flux"] = kwargs.get("reasoning_effort")
        vus["effort_ctx"] = ctx.reasoning_effort
        yield {
            "type": "fin",
            "reponse": ReponseRAG(
                demande=question,
                niveau=2,
                reponse="Bonjour",
                passages=[],
                citations=[Citation(passage_id="O001§1")],
                modele="modele-test",
            ),
        }

    monkeypatch.setattr(streaming, "repondre_en_flux", faux_flux)
    for effort_arg, attendu in (
        ("high", "high"),
        ("medium", "medium"),
        (None, "low"),
    ):
        kwargs: dict[str, Any] = {}
        if effort_arg is not None:
            kwargs["reasoning_effort"] = effort_arg
        mises = list(
            executer_tour(
                etat=E.normaliser_etat(None),
                question="Question",
                niveau=2,
                ressources=_FakeRessources(),
                racine_sortie=tmp_path,
                avec_footer=False,
                **kwargs,
            )
        )
        assert mises[-1]["termine"] is True
        assert vus["effort_flux"] == attendu
        assert vus["effort_ctx"] == attendu
