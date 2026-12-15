from __future__ import annotations

import json
import random
import time
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Self

import httpx

from src.config import ROOT, Settings
from src.config import settings as default_settings
from src.llm.cache import DiskCache

# Prix liste DeepSeek V4.1 Flash 1017 (USD / million de tokens).
PRIX = {"input": 0.15, "output": 0.60, "cache_read": 0.003}


def _facteur_heure(moment: datetime) -> float:
    """Majoration ×2 en semaine, 01:00-04:00 et 06:00-10:00 UTC."""
    if moment.weekday() < 5 and (1 <= moment.hour < 4 or 6 <= moment.hour < 10):
        return 2.0
    return 1.0


@dataclass
class LLMResult:
    text: str
    raw: dict[str, Any]
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_reasoning: int = 0
    cost_usd: float = 0.0          # coût au prix liste
    facture_usd: float = 0.0       # réellement facturé (0 sous Go)
    allowance_usd: float = 0.0     # part de l'allowance Go consommée
    cached: bool = False
    latency_s: float = 0.0
    finish_reason: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def message(self) -> dict[str, Any]:
        return self.raw.get("choices", [{}])[0].get("message", {})

    @property
    def usage(self) -> dict[str, Any]:
        return self.raw.get("usage", {}) or {}


@dataclass
class EvenementFlux:
    type: Literal["texte", "raisonnement", "fin"]
    texte: str = ""
    resultat: LLMResult | None = None


class _FluxInutilisable(Exception):
    """Le serveur n'a pas renvoyé de flux SSE exploitable : repli non-stream."""


class LLMClient:
    """Adaptateur unique vers OpenCode Go (API OpenAI-compatible).

    - en-têtes conformes à la doc Go (`x-opencode-session`, User-Agent dédié) ;
    - cache disque à température 0 ;
    - journal JSONL de chaque appel (tokens, coût, allowance, latence) ;
    - retries avec backoff sur 429/5xx/transport.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        session_id: str | None = None,
        cache_dir: Path | None = None,
        log_path: Path | None = None,
        enable_cache: bool = True,
        timeout_s: float = 180.0,
    ) -> None:
        self.s = settings or default_settings
        if not self.s.opencode_api_key:
            raise RuntimeError(
                "OPENCODE_API_KEY absente. Renseigne .env (voir .env.example) "
                "ou lance scripts/setup_env.py."
            )

        self.session_id = session_id or f"ses_{uuid.uuid4().hex[:24]}"
        self.run_id = (
            f"run_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_"
            f"{uuid.uuid4().hex[:6]}"
        )
        self.enable_cache = enable_cache
        self.cache = DiskCache(cache_dir or ROOT / "cache" / "llm")
        self.embed_cache = DiskCache(cache_dir or ROOT / "cache" / "embeddings")
        self.log_path = Path(log_path or ROOT / "logs" / "llm_calls.jsonl")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

        self._client = httpx.Client(
            base_url=self.s.opencode_base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=20.0),
            headers={
                "Authorization": f"Bearer {self.s.opencode_api_key}",
                "Content-Type": "application/json",
                "User-Agent": "jobpilot/0.1 (projet academique)",
                "x-opencode-session": self.session_id,
            },
        )

    # ------------------------------------------------------------------ chat
    def chat(
        self,
        messages: str | Sequence[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int = 600,
        response_format: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        reasoning_effort: str | None = None,
        use_cache: bool | None = None,
        tags: dict[str, Any] | None = None,
    ) -> LLMResult:
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]

        model = model or self.s.opencode_model
        temperature = self.s.llm_temperature if temperature is None else temperature
        use_cache = self.enable_cache if use_cache is None else use_cache
        effort = (
            self.s.opencode_reasoning_effort if reasoning_effort is None else reasoning_effort
        )

        payload: dict[str, Any] = {
            "model": model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if effort:
            payload["reasoning_effort"] = effort
        if response_format is not None:
            payload["response_format"] = response_format
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"

        cache_key = DiskCache.make_key(payload)
        if use_cache and temperature == 0:
            hit = self.cache.get(cache_key)
            if hit is not None:
                result = self._result_from_raw(hit, model, cached=True, latency=0.0)
                self._log(result, cache_key, tags, cache_hit=True)
                return result

        started = time.perf_counter()
        raw = self._post("/chat/completions", payload)
        latency = time.perf_counter() - started

        result = self._result_from_raw(raw, model, cached=False, latency=latency)
        if use_cache and temperature == 0:
            self.cache.set(cache_key, raw)
        self._log(result, cache_key, tags, cache_hit=False)
        return result

    def chat_stream(
        self,
        messages: str | Sequence[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int = 600,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        reasoning_effort: str | None = None,
        tags: dict[str, Any] | None = None,
    ) -> Iterator[EvenementFlux]:
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]

        model = model or self.s.opencode_model
        temperature = self.s.llm_temperature if temperature is None else temperature
        effort = (
            self.s.opencode_reasoning_effort if reasoning_effort is None else reasoning_effort
        )

        payload: dict[str, Any] = {
            "model": model,
            "messages": list(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if effort:
            payload["reasoning_effort"] = effort
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"

        cache_key = DiskCache.make_key(payload)
        emitted = False
        for attempt in range(4):
            started = time.perf_counter()
            try:
                for event in self._iter_sse(payload, model, cache_key, tags, started):
                    emitted = True
                    yield event
                return
            except _FluxInutilisable:
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if emitted:
                    raise RuntimeError(
                        f"Flux SSE interrompu après émission de tokens : {exc}"
                    ) from exc
                retry_after = None
                if isinstance(exc, httpx.HTTPStatusError):
                    retry_after = exc.response.headers.get("retry-after")
                    if exc.response.status_code not in (429, 500, 502, 503, 504):
                        break
                if attempt == 3:
                    break
                delay = float(retry_after) if retry_after else (2**attempt) + random.random()
                time.sleep(min(delay, 20.0))

        result = self.chat(
            messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            tool_choice=tool_choice,
            reasoning_effort=effort,
            use_cache=False,
            tags=tags,
        )
        if result.text:
            yield EvenementFlux(type="texte", texte=result.text)
        yield EvenementFlux(type="fin", resultat=result)

    def _iter_sse(
        self,
        payload: dict[str, Any],
        model: str,
        cache_key: str,
        tags: dict[str, Any] | None,
        started: float,
    ) -> Iterator[EvenementFlux]:
        text_parts: list[str] = []
        tool_calls: dict[int, dict[str, Any]] = {}
        usage: dict[str, Any] = {}
        finish_reason: str | None = None
        lignes_data = 0
        emis = False
        with self._client.stream("POST", "/chat/completions", json=payload) as response:
            if response.status_code >= 400:
                response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if not data:
                    continue
                if data == "[DONE]":
                    break
                lignes_data += 1
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError as exc:
                    if not emis:
                        raise _FluxInutilisable(f"chunk SSE invalide : {data[:80]}") from exc
                    continue
                if not isinstance(chunk, dict):
                    continue
                if chunk.get("error"):
                    if emis:
                        raise RuntimeError(f"Erreur du flux SSE : {chunk['error']}")
                    raise _FluxInutilisable(f"Erreur du flux SSE : {chunk['error']}")
                if chunk.get("usage"):
                    usage = chunk["usage"]
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                choice = choices[0] or {}
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
                delta = choice.get("delta") or {}
                content = delta.get("content")
                if isinstance(content, list):
                    content = "".join(
                        part.get("text", "") for part in content if isinstance(part, dict)
                    )
                if content:
                    emis = True
                    text_parts.append(content)
                    yield EvenementFlux(type="texte", texte=content)
                for cle in ("reasoning_content", "reasoning"):
                    raisonnement = delta.get(cle)
                    if isinstance(raisonnement, str) and raisonnement:
                        emis = True
                        yield EvenementFlux(type="raisonnement", texte=raisonnement)
                for tc in delta.get("tool_calls") or []:
                    if not isinstance(tc, dict):
                        continue
                    emis = True
                    index = int(tc.get("index") or 0)
                    entry = tool_calls.setdefault(
                        index,
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    if tc.get("type"):
                        entry["type"] = tc["type"]
                    if tc.get("id"):
                        entry["id"] += tc["id"]
                    function = tc.get("function") or {}
                    if function.get("name"):
                        entry["function"]["name"] += function["name"]
                    if function.get("arguments"):
                        entry["function"]["arguments"] += function["arguments"]
        if lignes_data == 0:
            raise _FluxInutilisable("Aucun événement SSE reçu")

        appels = [tool_calls[i] for i in sorted(tool_calls)]
        message: dict[str, Any] = {"role": "assistant", "content": "".join(text_parts)}
        if appels:
            message["tool_calls"] = appels
        raw = {
            "choices": [{"message": message, "finish_reason": finish_reason}],
            "usage": usage,
        }
        result = self._result_from_raw(
            raw, model, cached=False, latency=time.perf_counter() - started
        )
        self._log(result, cache_key, tags, cache_hit=False)
        yield EvenementFlux(type="fin", resultat=result)

    def _result_from_raw(
        self, raw: dict[str, Any], model: str, *, cached: bool, latency: float
    ) -> LLMResult:
        choice = (raw.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        if isinstance(content, list):  # réponses multimodales éventuelles
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )

        usage = raw.get("usage") or {}
        tokens_in = int(usage.get("prompt_tokens") or 0)
        tokens_out = int(usage.get("completion_tokens") or 0)
        details = usage.get("completion_tokens_details") or {}
        tokens_reasoning = int(details.get("reasoning_tokens") or 0)
        cache_read = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        opencode = usage.get("opencode") or {}

        cout_liste = opencode.get("list_cost")
        if cout_liste is None:
            facteur = _facteur_heure(datetime.now(UTC))
            cout_liste = facteur * (
                tokens_in * PRIX["input"]
                + tokens_out * PRIX["output"]
                + cache_read * PRIX["cache_read"]
            ) / 1_000_000

        return LLMResult(
            text=content.strip(),
            raw=raw,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            tokens_reasoning=tokens_reasoning,
            cost_usd=float(cout_liste or 0.0),
            facture_usd=float(usage.get("cost") or 0.0),
            allowance_usd=float(opencode.get("allowance") or 0.0),
            cached=cached,
            latency_s=latency,
            finish_reason=choice.get("finish_reason"),
            tool_calls=message.get("tool_calls") or [],
        )

    # ------------------------------------------------------------ embeddings
    def embed(self, texts: Sequence[str], *, model: str | None = None) -> list[list[float]]:
        model = model or self.s.opencode_embed_model
        vectors: list[list[float]] = []
        a_embedder: list[str] = []
        positions: list[int] = []

        for text in texts:
            key = DiskCache.make_key({"model": model, "text": text})
            hit = self.embed_cache.get(key)
            if hit is not None and hit.get("embedding"):
                vectors.append(hit["embedding"])
            else:
                vectors.append([])
                a_embedder.append(text)
                positions.append(len(vectors) - 1)

        for start in range(0, len(a_embedder), 64):
            batch = a_embedder[start : start + 64]
            raw = self._post("/embeddings", {"model": model, "input": batch})
            usage = raw.get("usage") or {}
            opencode = usage.get("opencode") or {}
            self._append_log(
                {
                    "ts": datetime.now(UTC).isoformat(timespec="seconds"),
                    "run_id": self.run_id,
                    "session_id": self.session_id,
                    "model": model,
                    "type": "embedding",
                    "n_texts": len(batch),
                    "tokens_in": int(usage.get("prompt_tokens") or 0),
                    "tokens_out": 0,
                    "cost_usd": float(opencode.get("list_cost") or usage.get("cost") or 0.0),
                    "allowance_usd": float(opencode.get("allowance") or 0.0),
                    "cache_hit": False,
                }
            )
            data = raw.get("data") or []
            indexes = [int(item.get("index", i)) for i, item in enumerate(data)]
            if (
                len(set(indexes)) != len(data)
                or any(index < 0 or index >= len(batch) for index in indexes)
            ):
                indexes = list(range(len(data)))

            for position_dans_lot, item in enumerate(data):
                index = indexes[position_dans_lot]
                vector = item.get("embedding") or []
                if not vector:
                    raise RuntimeError(
                        f"Embedding vide pour le texte {batch[index]!r:.80}"
                    )
                text = batch[index]
                key = DiskCache.make_key({"model": model, "text": text})
                self.embed_cache.set(key, {"embedding": vector})
                vectors[positions[start + index]] = vector

        if len(vectors) != len(texts) or any(not vector for vector in vectors):
            manquants = sum(1 for vector in vectors if not vector)
            raise RuntimeError(f"{manquants} embedding(s) manquant(s) sur {len(texts)}")
        return vectors

    # ------------------------------------------------------------------ http
    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                response = self._client.post(path, json=payload)
                if response.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(
                        f"HTTP {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.json()
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt == 3:
                    break
                retry_after = None
                if isinstance(exc, httpx.HTTPStatusError):
                    retry_after = exc.response.headers.get("retry-after")
                    if exc.response.status_code not in (429, 500, 502, 503, 504):
                        break
                delay = float(retry_after) if retry_after else (2**attempt) + random.random()
                time.sleep(min(delay, 20.0))
        raise RuntimeError(f"Appel OpenCode Go échoué : {last_error}") from last_error

    def usage(self) -> dict[str, Any]:
        response = self._client.get(self.s.opencode_usage_url)
        response.raise_for_status()
        return response.json()

    # ------------------------------------------------------------------- log
    def _log(
        self,
        result: LLMResult,
        cache_key: str,
        tags: dict[str, Any] | None,
        *,
        cache_hit: bool,
    ) -> None:
        record = {
            "ts": datetime.now(UTC).isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "session_id": self.session_id,
            "model": result.model,
            "type": "chat",
            "cache_key": cache_key,
            "cache_hit": cache_hit,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
            "tokens_reasoning": result.tokens_reasoning,
            "cost_usd": result.cost_usd,
            "facture_usd": result.facture_usd,
            "allowance_usd": result.allowance_usd,
            "latence_s": round(result.latency_s, 3),
            "finish_reason": result.finish_reason,
        }
        if tags:
            record["tags"] = tags
        self._append_log(record)

    def _append_log(self, record: dict[str, Any]) -> None:
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
