from __future__ import annotations

import json
import time
from typing import Any

import httpx
import pytest

from src.config import Settings
from src.llm.client import EvenementFlux, LLMClient


def sse_body(chunks: list[dict[str, Any] | str]) -> bytes:
    lignes: list[str] = []
    for chunk in chunks:
        if isinstance(chunk, str):
            lignes.append(f"data: {chunk}\n\n")
        else:
            lignes.append(f"data: {json.dumps(chunk)}\n\n")
    return "".join(lignes).encode("utf-8")


def sse_response(chunks: list[dict[str, Any] | str]) -> httpx.Response:
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        content=sse_body(chunks),
    )


def make_client(tmp_path: Any, handler: Any) -> LLMClient:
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
    return client


def collect(client: LLMClient, **kwargs: Any) -> list[EvenementFlux]:
    return list(client.chat_stream("bonjour", **kwargs))


def test_stream_texte_usage_et_payload(tmp_path: Any) -> None:
    vus: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        vus.append(json.loads(request.content))
        return sse_response(
            [
                {"choices": [{"delta": {"role": "assistant", "content": "Bon"}}]},
                {"choices": [{"delta": {"content": "jour"}}]},
                {"choices": [{"delta": {}, "finish_reason": "stop"}]},
                {"choices": [], "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
                "[DONE]",
            ]
        )

    client = make_client(tmp_path, handler)
    events = collect(client, tags={"test": "stream"})
    assert [e.texte for e in events if e.type == "texte"] == ["Bon", "jour"]
    assert events[-1].type == "fin"
    resultat = events[-1].resultat
    assert resultat is not None
    assert resultat.text == "Bonjour"
    assert resultat.tokens_in == 10
    assert resultat.tokens_out == 5
    assert resultat.cost_usd > 0
    assert resultat.cached is False
    assert resultat.finish_reason == "stop"
    assert resultat.latency_s >= 0
    assert resultat.raw["choices"][0]["message"]["content"] == "Bonjour"
    assert len(vus) == 1
    assert vus[0]["stream"] is True
    assert vus[0]["stream_options"] == {"include_usage": True}

    lignes = (tmp_path / "llm.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 1
    log = json.loads(lignes[0])
    assert log["cache_hit"] is False
    assert log["tokens_in"] == 10
    assert log["tags"] == {"test": "stream"}
    assert list((tmp_path / "cache").rglob("*.json")) == []


def test_stream_tool_call_fragmente(tmp_path: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return sse_response(
            [
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {"name": "chercher", "arguments": ""},
                                    }
                                ]
                            }
                        }
                    ]
                },
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {"index": 0, "function": {"arguments": '{"q":'}}
                                ]
                            }
                        }
                    ]
                },
                {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {"index": 0, "function": {"arguments": ' "paris"}'}}
                                ]
                            }
                        }
                    ]
                },
                {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
                "[DONE]",
            ]
        )

    client = make_client(tmp_path, handler)
    events = collect(client)
    assert events[-1].type == "fin"
    resultat = events[-1].resultat
    assert resultat is not None
    assert resultat.text == ""
    assert resultat.tool_calls == [
        {
            "id": "call_1",
            "type": "function",
            "function": {"name": "chercher", "arguments": '{"q": "paris"}'},
        }
    ]
    assert resultat.raw["choices"][0]["message"]["tool_calls"] == resultat.tool_calls
    assert resultat.finish_reason == "tool_calls"


def test_stream_fallback_non_stream_sur_http_400(tmp_path: Any) -> None:
    appels: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        appels.append(payload)
        if payload.get("stream"):
            return httpx.Response(400, json={"error": {"message": "stream unsupported"}})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "Réponse fallback"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            },
        )

    client = make_client(tmp_path, handler)
    events = collect(client)
    assert [e.type for e in events] == ["texte", "fin"]
    assert events[0].texte == "Réponse fallback"
    resultat = events[-1].resultat
    assert resultat is not None
    assert resultat.text == "Réponse fallback"
    assert resultat.cached is False
    assert len(appels) == 2
    assert appels[0].get("stream") is True
    assert "stream" not in appels[1]


def test_stream_retry_429_puis_succes(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda d: sleeps.append(d))
    appels = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal appels
        appels += 1
        if appels == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow"})
        return sse_response([{"choices": [{"delta": {"content": "ok"}}]}, "[DONE]"])

    client = make_client(tmp_path, handler)
    events = collect(client)
    assert appels == 2
    assert sleeps == [0.0]
    assert events[0].texte == "ok"
    assert events[-1].resultat is not None
    assert events[-1].resultat.text == "ok"


def test_chat_non_stream_inchange(tmp_path: Any) -> None:
    vus: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        vus.append(payload)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "Salut"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2},
            },
        )

    client = make_client(tmp_path, handler)
    resultat = client.chat("bonjour")
    assert resultat.text == "Salut"
    assert resultat.tokens_in == 7
    assert resultat.tokens_out == 2
    assert resultat.cached is False
    assert len(vus) == 1
    assert "stream" not in vus[0]
    assert "stream_options" not in vus[0]


def test_reasoning_ne_pollue_pas_le_texte(tmp_path: Any) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return sse_response(
            [
                {"choices": [{"delta": {"reasoning_content": "réflexion"}}]},
                {"choices": [{"delta": {"reasoning": "suite"}}]},
                {"choices": [{"delta": {"content": "Visible"}}]},
                "[DONE]",
            ]
        )

    client = make_client(tmp_path, handler)
    events = collect(client)
    texte = "".join(e.texte for e in events if e.type == "texte")
    assert texte == "Visible"
    resultat = events[-1].resultat
    assert resultat is not None
    assert resultat.text == "Visible"
    assert "réflexion" not in resultat.text
    raisonnements = "".join(e.texte for e in events if e.type == "raisonnement")
    assert raisonnements == "réflexionsuite"


class _FluxCasse(httpx.SyncByteStream):
    def __iter__(self) -> Any:
        yield b'data: {"choices":[{"delta":{"content":"A"}}]}\n\n'
        raise httpx.ReadError("coupure")


def test_erreur_apres_tokens_remonte_sans_fallback(tmp_path: Any) -> None:
    appels = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal appels
        appels += 1
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, stream=_FluxCasse()
        )

    client = make_client(tmp_path, handler)
    flux = client.chat_stream("bonjour")
    premier = next(flux)
    assert premier.type == "texte" and premier.texte == "A"
    with pytest.raises(RuntimeError, match="interrompu"):
        next(flux)
    assert appels == 1
