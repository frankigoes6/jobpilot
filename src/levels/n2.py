from __future__ import annotations

from typing import Any

from src.agent.loop import AgentN2
from src.agent.tools import ContexteAgent
from src.schemas import ReponseRAG


class Niveau2:
    """Agent : le LLM choisit ses outils, la boucle est écrite à la main."""

    def __init__(
        self,
        client: Any,
        ctx: ContexteAgent,
        max_steps: int = 16,
        max_tokens: int = 1200,
    ) -> None:
        if ctx.client is None:
            ctx.client = client
        self.agent = AgentN2(client, ctx, max_steps=max_steps, max_tokens=max_tokens)

    def repondre(self, demande: str) -> ReponseRAG:
        return self.agent.repondre(demande)
