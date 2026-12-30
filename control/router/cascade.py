from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RoutePlan:
    provider: str
    model: str
    chain: tuple[str, ...]


class CascadeRouter:
    def __init__(self) -> None:
        registry = json.loads(Path("contracts/provider-registry.json").read_text(encoding="utf-8"))
        self.registry = registry["providers"]
        self.cache: dict[str, tuple[float, dict]] = {}

    def route(self, preset: dict) -> RoutePlan:
        chain = tuple(preset["router"]["chain"])
        first_tier = chain[0]
        for provider_name, provider in self.registry.items():
            for model_name, facts in provider["models"].items():
                if facts.get("enabled", True) and facts["tier"] == first_tier:
                    return RoutePlan(provider_name, model_name, chain)
        provider_name = next(iter(self.registry))
        provider = self.registry[provider_name]
        model_name = next(iter(provider["models"]))
        return RoutePlan(provider_name, model_name, chain)

    def next_tier(self, current_model: str, chain: tuple[str, ...]) -> tuple[str, str] | None:
        current_tier = None
        for provider in self.registry.values():
            for model_name, facts in provider["models"].items():
                if model_name == current_model:
                    current_tier = facts["tier"]
        if current_tier not in chain:
            return None
        index = chain.index(current_tier)
        if index + 1 >= len(chain):
            return None
        target_tier = chain[index + 1]
        for provider_name, provider in self.registry.items():
            for model_name, facts in provider["models"].items():
                if facts.get("enabled", True) and facts["tier"] == target_tier:
                    return provider_name, model_name
        return None

    def cached(self, content_hash: str, ttl_s: int) -> dict | None:
        entry = self.cache.get(content_hash)
        if entry is None:
            return None
        expires, value = entry
        if expires < time.time():
            self.cache.pop(content_hash, None)
            return None
        return value

    def put_cache(self, content_hash: str, ttl_s: int, response: dict) -> None:
        self.cache[content_hash] = (time.time() + ttl_s, response)

    @staticmethod
    def content_hash(body: dict) -> str:
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def confidence(self, response: dict) -> str:
        content = str(response.get("choices", [{}])[0].get("message", {}).get("content", ""))
        if len(content) >= 40:
            return "B"
        if content:
            return "C"
        return "D"
