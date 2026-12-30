from __future__ import annotations

import json
import time
import uuid
from pathlib import Path


class EventPublisher:
    def __init__(self) -> None:
        self.file = Path("data/events.jsonl")
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def publish(self, tenant: str, kind: str, decision: dict, measure: dict) -> dict:
        event = {
            "spec": "regulator.event/v1",
            "id": f"evt_{uuid.uuid4().hex}",
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "tenant": tenant,
            "kind": kind,
            "decision": decision,
            "measure": measure,
        }
        with self.file.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event) + "\n")
        return event
