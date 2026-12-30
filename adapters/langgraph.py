"""LangGraph adapter contract (L2 scaffold)."""
from __future__ import annotations

from typing import Any


class LangGraphRegulatorAdapter:
    def on_node_start(self, node_name: str, state: dict[str, Any]) -> dict[str, Any]:
        return {"node": node_name, "state_digest": str(hash(repr(state))), "budget_action": "continue"}

    def on_node_end(self, node_name: str, state: dict[str, Any]) -> dict[str, Any]:
        return {"node": node_name, "state_digest": str(hash(repr(state))), "checkpoint": True}
