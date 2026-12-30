from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    name: str
    monthly_usd: int
    included_managed_usd: int


PLANS = {
    "pilot": Plan("pilot", 149, 500),
    "growth": Plan("growth", 499, 2500),
    "enterprise": Plan("enterprise", 0, 10000),
}


def usage_export(tenant: str, spend_usd: float) -> dict:
    return {"tenant": tenant, "metered_spend_usd": round(spend_usd, 6),
            "billing_status": "unbilled"}
