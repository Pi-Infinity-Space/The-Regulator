from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum


class Intervention(str, Enum):
    ALERT = "alert"
    PAUSE = "pause"
    MERGE = "merge"
    RESTART = "restart"
    EARLY_STOP = "early_stop"
    KILL = "kill"


@dataclass(frozen=True)
class Finding:
    kind: str
    intervention: Intervention
    evidence: str


class Supervisor:
    def __init__(self, thresholds: dict) -> None:
        self.thresholds = thresholds
        self.seen: dict[str, list[str]] = {}

    def observe(self, agent_id: str, tool: str, args: str, state_delta: bool) -> Finding | None:
        signature = hashlib.sha256(f"{tool}:{args}".encode()).hexdigest()[:12]
        history = self.seen.setdefault(agent_id, [])
        history.append(signature)
        if history.count(signature) >= int(self.thresholds["loop_n"]):
            return Finding("loop", Intervention.PAUSE, f"tool+args repeated x{self.thresholds['loop_n']}")
        if not state_delta:
            return Finding("stall", Intervention.ALERT, "no state delta observed")
        return None

    def burn(self, burn_rate_usd_h: float, budget_usd_h: float) -> Finding | None:
        limit = float(self.thresholds["burn_k"]) * budget_usd_h
        if burn_rate_usd_h > limit:
            return Finding("burn", Intervention.ALERT, f"burn rate {burn_rate_usd_h:.6f} exceeds {limit:.6f}")
        return None
