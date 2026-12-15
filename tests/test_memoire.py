from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from src.memoire import (
    FENETRE_MESSAGES,
    PROMPT_RESUME_SYSTEME,
    construire_messages,
    fusionner_resume,
    preparer_conversation,
)


class FauxClient:
    def __init__(self, reponse: str = "Résumé mis à jour.", erreur: Exception | None = None) -> None:
        self.appels: list[dict[str, Any]] = []
        self.reponse = reponse
        self.erreur = erreur

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> SimpleNamespace:
        self.appels.append({"messages": messages, "kwargs": kwargs})
        if self.erreur is not None:
            raise self.erreur
        return SimpleNamespace(text=self.reponse)


def historique(n: int) -> list[dict[str, str]]:
    return [
        {"role": "user" if i % 2 == 0 else "assistant", "content": f"message {i}"}
        for i in range(n)
    ]


def test_construire_messages_sans_historique_ni_resume() -> None:
    assert construire_messages("sys", "q") == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "q"},
    ]


def test_construire_messages_avec_historique_et_resume() -> None:
    hist = historique(14)
    hist.insert(3, {"role": "tool", "content": "ignoré"})
    hist.insert(4, {"role": "user", "content": 42})  # type: ignore[dict-item]
    hist.insert(5, {"role": "assistant", "content": ""})
    resultat = construire_messages("sys", "question finale", hist, "ancien résumé")

    assert resultat[0] == {"role": "system", "content": "sys"}
    assert resultat[1]["role"] == "system"
    assert "ancien résumé" in resultat[1]["content"]
    assert resultat[2:-1] == historique(14)[-FENETRE_MESSAGES:]
    assert len(resultat) == 2 + FENETRE_MESSAGES + 1
    assert resultat[-1] == {"role": "user", "content": "question finale"}
    contenus = [m["content"] for m in resultat]
    assert "message 0" not in contenus
    assert "message 3" not in contenus
    assert "ignoré" not in contenus
    assert all(m["role"] in ("system", "user", "assistant") for m in resultat)


def test_preparer_conversation_sous_la_fenetre_sans_appel() -> None:
    client = FauxClient()
    messages = historique(FENETRE_MESSAGES)
    sortie_messages, sortie_resume = preparer_conversation(client, messages, "ancien")
    assert client.appels == []
    assert sortie_messages == messages
    assert sortie_resume == "ancien"


def test_preparer_conversation_au_dela_de_la_fenetre() -> None:
    client = FauxClient("nouveau résumé")
    messages = historique(12)
    sortie_messages, sortie_resume = preparer_conversation(client, messages, "ancien résumé")

    assert len(client.appels) == 1
    appel = client.appels[0]
    assert appel["kwargs"]["max_tokens"] == 400
    assert appel["kwargs"]["tags"]["memoire"] is True
    assert appel["messages"][0]["role"] == "system"
    prompt = "\n".join(m["content"] for m in appel["messages"])
    assert "ancien résumé" in prompt
    assert "message 0" in prompt
    assert "message 1" in prompt
    assert "message 2" not in prompt
    assert "message 11" not in prompt

    assert sortie_messages == messages[-FENETRE_MESSAGES:]
    assert sortie_resume == "nouveau résumé"


def test_preparer_conversation_erreur_api_conserve_tout() -> None:
    client = FauxClient(erreur=RuntimeError("boom"))
    messages = historique(12)
    sortie_messages, sortie_resume = preparer_conversation(client, messages, "ancien résumé")
    assert sortie_messages == messages
    assert sortie_resume == "ancien résumé"


def test_preparer_conversation_reponse_vide_conserve_tout() -> None:
    client = FauxClient("   ")
    messages = historique(12)
    sortie_messages, sortie_resume = preparer_conversation(client, messages, "ancien résumé")
    assert sortie_messages == messages
    assert sortie_resume == "ancien résumé"


def test_preparer_conversation_client_none() -> None:
    messages = historique(12)
    sortie_messages, sortie_resume = preparer_conversation(None, messages, "ancien résumé")
    assert sortie_messages == messages
    assert sortie_resume == "ancien résumé"


def test_fusionner_resume_prompt_francais_et_resume_vide() -> None:
    assert "résumé" in PROMPT_RESUME_SYSTEME.lower()
    assert "français" in PROMPT_RESUME_SYSTEME.lower()
    client = FauxClient("r")
    resultat = fusionner_resume(client, "", historique(2))
    assert resultat == "r"
    prompt = "\n".join(m["content"] for m in client.appels[0]["messages"])
    assert "Résumé précédent" in prompt
    assert "Nouveaux messages" in prompt


def test_fusionner_resume_plafonne_les_messages() -> None:
    client = FauxClient("ok")
    message_long = {"role": "user", "content": "x" * 5000}
    fusionner_resume(client, "ancien", [message_long])
    prompt = client.appels[0]["messages"][1]["content"]
    assert "x" * 2001 not in prompt
    assert "x" * 2000 in prompt


def test_fusionner_resume_ignore_les_elements_non_dict() -> None:
    client = FauxClient("ok")
    resultat = fusionner_resume(
        client, "", [{"role": "user", "content": "x"}, "pas un dict"]  # type: ignore[list-item]
    )
    assert resultat == "ok"
    assert len(client.appels) == 1
    prompt = client.appels[0]["messages"][1]["content"]
    assert "user : x" in prompt


def test_fusionner_resume_ne_leve_jamais() -> None:
    class ClientCasse:
        def chat(self, messages: Any, **kwargs: Any) -> Any:
            raise ValueError("panne")

    assert fusionner_resume(ClientCasse(), "ancien", historique(2)) is None
