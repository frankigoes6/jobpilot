#!/usr/bin/env python3
"""Test de connexion à OpenCode Go + lecture des quotas.

Usage :
    uv run python scripts/ping_go.py
    uv run python scripts/ping_go.py --no-cache
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import settings
from src.llm.client import LLMClient


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    print("── Configuration ───────────────────────────────")
    print(f"modèle     : {settings.opencode_model}")
    print(f"embeddings : {settings.opencode_embed_model}")
    print(f"base URL   : {settings.opencode_base_url}")
    print(f"clé        : {'définie' if settings.has_llm else 'MANQUANTE'}")

    if not settings.has_llm:
        print("\n❌ OPENCODE_API_KEY absente : renseigner la clé dans .env")
        return 1

    client = LLMClient(enable_cache=not args.no_cache)
    print(f"session    : {client.session_id}")

    print("\n── Quotas Go ───────────────────────────────────")
    try:
        usage = client.usage()
        for fenetre, valeurs in (usage.get("usage") or {}).items():
            print(
                f"{fenetre:<9} {valeurs.get('percent', '?'):>3}%  "
                f"reset {valeurs.get('resetsAt', '?')}"
            )
    except Exception as exc:  # noqa: BLE001 - quota indisponible n'empêche pas le test
        print(f"⚠️ quotas indisponibles : {exc}")

    print("\n── Appel de test (max 64 tokens) ───────────────")
    try:
        result = client.chat(
            [{"role": "user", "content": "Réponds uniquement par OK."}],
            max_tokens=64,
            tags={"script": "ping_go"},
        )
    except Exception as exc:  # noqa: BLE001 - on veut un message clair, pas une trace
        print(f"❌ échec : {exc}")
        return 1
    finally:
        client.close()

    print(f"réponse    : {result.text!r}")
    print(
        f"tokens     : {result.tokens_in} in / {result.tokens_out} out "
        f"({result.tokens_reasoning} raisonnement)"
    )
    print(f"coût liste : {result.cost_usd:.6f} $")
    print(f"allowance  : {result.allowance_usd:.6f} $")
    print(f"latence    : {result.latency_s:.2f} s")
    print(f"cache      : {result.cached}")
    print("\n✅ journal : logs/llm_calls.jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
