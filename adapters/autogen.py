"""AutoGen adapter contract (L4 scaffold)."""
from __future__ import annotations


class AutoGenRegulatorAdapter:
    def on_message(self, agent: str, message: str) -> dict:
        return {"agent": agent, "message_digest": str(hash(message)), "budget_action": "continue"}
