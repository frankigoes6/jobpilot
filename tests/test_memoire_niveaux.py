from __future__ import annotations

import inspect
from types import SimpleNamespace
from typing import Any, ClassVar
from unittest.mock import patch

import pytest

from src.agent.loop import SYSTEME_AGENT, Trace
from src.levels.common import SYSTEM_PROMPT, prompt_n1
from src.levels.n0 import Niveau0
from src.levels.n1 import Niveau1
from src.levels.n2 import Niveau2
from src.levels.n3 import Niveau3
from src.llm.client import LLMResult
from src.schemas import ReponseRAG

HISTORIQUE: list[dict[str, str]] = [
    {"role": "user", "content": "Je cherche une alternance data."},
    {"role": "assistant", "content": "Sur Paris ou Lyon ?"},
]
RESUME = "Le candidat cherche une alternance data à Paris."


class FauxClient:
    """Client minimal qui enregistre les messages reçus et répond sans outil."""

    def __init__(self, texte: str = "Réponse factice.") -> None:
        self.appels: list[dict[str, Any]] = []
        self.texte = texte

    def chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> LLMResult:
        self.appels.append({"messages": [dict(m) for m in messages], "kwargs": kwargs})
        return LLMResult(
            text=self.texte,
            raw={"choices": [{"message": {"role": "assistant", "content": self.texte}}]},
            model="fake",
        )


class FauxRetriever:
    def __init__(self) -> None:
        self.appels: list[tuple[str, int]] = []

    def search(self, question: str, k: int = 8) -> list[Any]:
        self.appels.append((question, k))
        return []


def contexte_factice() -> SimpleNamespace:
    return SimpleNamespace(
        client=None,
        passages=[],
        confirmer=lambda _description: True,
        _cache_outils={},
    )


def test_niveau0_injecte_historique_et_resume() -> None:
    client = FauxClient()
    reponse = Niveau0(client, max_tokens=100).repondre(
        "Et à Lyon ?", historique=HISTORIQUE, resume=RESUME
    )

    messages = client.appels[0]["messages"]
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "system"
    assert RESUME in messages[1]["content"]
    assert messages[2:4] == HISTORIQUE
    assert messages[-1] == {"role": "user", "content": "Et à Lyon ?"}
    assert reponse.demande == "Et à Lyon ?"
    assert reponse.niveau == 0


def test_niveau0_sans_memoire_garde_deux_messages() -> None:
    client = FauxClient()
    Niveau0(client, max_tokens=100).repondre("Question")
    assert client.appels[0]["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Question"},
    ]


def test_niveau1_injecte_memoire_et_cherche_sur_question_seule() -> None:
    client = FauxClient()
    retriever = FauxRetriever()
    reponse = Niveau1(client, retriever, k=5, max_tokens=100).repondre(
        "Et à Lyon ?", historique=HISTORIQUE, resume=RESUME
    )

    assert retriever.appels == [("Et à Lyon ?", 5)]
    messages = client.appels[0]["messages"]
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "system"
    assert RESUME in messages[1]["content"]
    assert messages[2:4] == HISTORIQUE
    assert messages[-1]["role"] == "user"
    assert messages[-1]["content"] == prompt_n1("Et à Lyon ?", [])
    assert reponse.niveau == 1


def test_niveau1_sans_memoire_garde_deux_messages() -> None:
    client = FauxClient()
    retriever = FauxRetriever()
    Niveau1(client, retriever, k=5, max_tokens=100).repondre("Question")

    assert client.appels[0]["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt_n1("Question", [])},
    ]


def test_niveau2_injecte_memoire_dans_les_messages_initiaux() -> None:
    client = FauxClient("Réponse directe.")
    niveau = Niveau2(client, contexte_factice(), max_steps=2, max_tokens=100)
    reponse = niveau.repondre("Et à Lyon ?", historique=HISTORIQUE, resume=RESUME)

    messages = client.appels[0]["messages"]
    assert messages[0] == {"role": "system", "content": SYSTEME_AGENT}
    assert messages[1]["role"] == "system"
    assert RESUME in messages[1]["content"]
    assert messages[2:4] == HISTORIQUE
    assert messages[4] == {"role": "user", "content": "Et à Lyon ?"}
    assert reponse.niveau == 2
    assert reponse.reponse == "Réponse directe."


def test_niveau2_sans_memoire_garde_les_messages_initiaux() -> None:
    client = FauxClient("Réponse directe.")
    niveau = Niveau2(client, contexte_factice(), max_steps=2, max_tokens=100)
    niveau.repondre("Et à Lyon ?")

    assert client.appels[0]["messages"] == [
        {"role": "system", "content": SYSTEME_AGENT},
        {"role": "user", "content": "Et à Lyon ?"},
    ]


class Niveau2Espion:
    instances: ClassVar[list[Niveau2Espion]] = []

    def __init__(self, client: Any, ctx: Any) -> None:
        self.agent = SimpleNamespace(last_trace=Trace())
        self.appels: list[dict[str, Any]] = []
        Niveau2Espion.instances.append(self)

    def repondre(
        self,
        demande: str,
        *,
        historique: list[dict[str, str]] | None = None,
        resume: str = "",
    ) -> ReponseRAG:
        self.appels.append(
            {"demande": demande, "historique": historique, "resume": resume}
        )
        return ReponseRAG(demande=demande, niveau=2, reponse="Réponse.", artefacts=[])


def test_niveau3_transmet_la_memoire_au_niveau2() -> None:
    Niveau2Espion.instances.clear()
    with patch("src.levels.n3.Niveau2", Niveau2Espion):
        reponse = Niveau3(object(), object()).repondre(
            "Et à Lyon ?", historique=HISTORIQUE, resume=RESUME
        )

    assert Niveau2Espion.instances[0].appels == [
        {"demande": "Et à Lyon ?", "historique": HISTORIQUE, "resume": RESUME}
    ]
    assert reponse.niveau == 3


@pytest.mark.parametrize("classe", [Niveau0, Niveau1, Niveau2, Niveau3])
def test_signature_repondre_accepte_memoire_en_mot_cle(classe: type) -> None:
    params = inspect.signature(classe.repondre).parameters
    assert params["historique"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["historique"].default is None
    assert params["resume"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["resume"].default == ""
