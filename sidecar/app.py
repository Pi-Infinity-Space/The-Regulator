from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from control.auction.auctioneer import Auctioneer, Bid
from control.events.publisher import EventPublisher
from control.ledger.service import BudgetExhausted, LedgerService
from control.policy.presets import load_presets, resolve
from control.router.cascade import CascadeRouter
from control.supervisor.detectors import Supervisor

app = FastAPI(title="The Regulator", version="0.1.0")
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "REGULATOR_ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:4173,http://localhost:4173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
ledger = LedgerService(os.getenv("DATABASE_URL", "sqlite:///./regulator.db"))
ledger.initialize()
router = CascadeRouter()
publisher = EventPublisher()
auctioneer = Auctioneer(int(os.getenv("REGULATOR_SLOTS", "5")))
presets = load_presets()
hard_cap = Decimal(os.getenv("REGULATOR_CAP_USD", "0.50"))


def require_admin(
    authorization: str = Header(default=""),
) -> None:
    admin_token = os.getenv("REGULATOR_ADMIN_TOKEN", "")
    if admin_token and authorization != f"Bearer {admin_token}":
        raise HTTPException(status_code=401, detail="admin authorization required")


class ModelUpdate(BaseModel):
    enabled: bool
    tier: str | None = None
    input_usd_per_mtok: float | None = Field(default=None, ge=0)
    output_usd_per_mtok: float | None = Field(default=None, ge=0)


class ModelCreate(BaseModel):
    provider: str
    model: str
    base_url: str
    api_key_env: str
    tier: str = "mid"
    input_usd_per_mtok: float = Field(default=1.0, ge=0)
    output_usd_per_mtok: float = Field(default=3.0, ge=0)


@app.get("/health")
async def health() -> dict[str, str]:
    ledger.release_expired()
    return {"status": "ok", "version": "0.1.0"}


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    x_regulator_tenant: str = Header(default="t_default", alias="x-regulator-tenant"),
    x_regulator_preset: str = Header(default=None, alias="x-regulator-preset"),
) -> Response:
    body = await request.json()
    preset_name = x_regulator_preset or os.getenv("REGULATOR_PRESET_DEFAULT", "balanced")
    preset = resolve(preset_name, presets)
    envelope_id = ledger.ensure_envelope(x_regulator_tenant, hard_cap)

    canonical = router.content_hash(body)
    cached = router.cached(canonical, int(preset["router"]["cache_ttl_s"]))
    if cached is not None:
        publisher.publish(
            x_regulator_tenant,
            "decision",
            {"type": "CACHE_HIT", "reason": "identical request", "actor": "router", "preset": preset_name},
            {"spend_usd": 0.0, "latency_ms": 0},
        )
        return Response(content=__import__("json").dumps(cached), media_type="application/json",
                        headers=_headers(envelope_id, "CACHE_HIT", preset_name))

    estimate = Decimal("0.001")
    try:
        reservation_id = ledger.reserve(envelope_id, estimate)
    except (BudgetExhausted, KeyError):
        publisher.publish(
            x_regulator_tenant,
            "decision",
            {"type": "HARD_CAP", "reason": "reservation exceeds envelope", "actor": "ledger"},
            {"spend_usd": 0.0},
        )
        return Response(
            content='{"error":{"message":"budget exhausted","type":"budget_exhausted"}}',
            status_code=402,
            media_type="application/json",
            headers=_headers(envelope_id, "HARD_CAP", preset_name),
        )

    plan = router.route(preset)
    forwarded = dict(body)
    forwarded["model"] = plan.model
    provider = router.registry[plan.provider]
    base_url = os.path.expandvars(provider["base_url"])
    api_key_env = provider["api_key_env"]
    api_key = os.getenv(api_key_env, "")

    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            upstream = await client.post(
                f"{base_url.rstrip('/')}/v1/chat/completions",
                json=forwarded,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
    except httpx.HTTPError as exc:
        ledger.release_expired()
        raise HTTPException(status_code=502, detail=f"provider request failed: {exc}") from exc

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    response_payload: dict[str, Any]
    try:
        response_payload = upstream.json()
    except ValueError:
        response_payload = {"choices": [{"message": {"content": upstream.text}}]}

    usage = response_payload.get("usage", {})
    input_tokens = int(usage.get("prompt_tokens", 0))
    output_tokens = int(usage.get("completion_tokens", 0))
    actual = _estimate_cost(plan.provider, plan.model, input_tokens, output_tokens)
    ledger.debit(reservation_id, actual)
    router.put_cache(canonical, int(preset["router"]["cache_ttl_s"]), response_payload)
    publisher.publish(
        x_regulator_tenant,
        "metering",
        {"type": "ROUTE", "reason": "cheapest capable tier", "actor": "router",
         "provider": plan.provider, "model": plan.model, "preset": preset_name},
        {"spend_usd": float(actual), "latency_ms": elapsed_ms,
         "tokens_in": input_tokens, "tokens_out": output_tokens},
    )

    headers = _headers(envelope_id, f"ROUTE provider={plan.provider} model={plan.model}", preset_name)
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type", "application/json"),
        headers=headers,
    )


def _estimate_cost(provider_name: str, model_name: str, input_tokens: int, output_tokens: int) -> Decimal:
    facts = router.registry[provider_name]["models"].get(model_name)
    if not facts:
        return Decimal("0.001")
    input_cost = Decimal(str(facts["input_usd_per_mtok"])) * Decimal(input_tokens) / Decimal(1000000)
    output_cost = Decimal(str(facts["output_usd_per_mtok"])) * Decimal(output_tokens) / Decimal(1000000)
    return max(input_cost + output_cost, Decimal("0.000001"))


def _headers(envelope_id: str, decision: str, preset: str) -> dict[str, str]:
    snapshot = ledger.snapshot(envelope_id)
    return {
        "X-Regulator-Decision": f"{decision} preset={preset}",
        "X-Regulator-Budget": (
            f"envelope={envelope_id} spent={snapshot['spent']} "
            f"cap={snapshot['cap']} remaining={snapshot['remaining']}"
        ),
    }


@app.get("/v1/presets")
async def list_presets() -> dict[str, dict]:
    return presets


@app.post("/v1/presets/{preset_name}")
async def select_preset(preset_name: str) -> dict:
    return resolve(preset_name, presets)


@app.get("/v1/models")
async def list_models() -> dict:
    result: dict[str, list[dict]] = {"providers": []}
    providers: list[dict] = []
    for provider_name, provider in router.registry.items():
        for model_name, facts in provider["models"].items():
            providers.append({
                "provider": provider_name,
                "model": model_name,
                "tier": facts["tier"],
                "enabled": facts.get("enabled", True),
                "input_usd_per_mtok": facts["input_usd_per_mtok"],
                "output_usd_per_mtok": facts["output_usd_per_mtok"],
                "base_url": os.path.expandvars(provider["base_url"]),
                "api_key_env": provider["api_key_env"],
                "key_configured": bool(os.getenv(provider["api_key_env"], "")),
            })
    result["providers"] = providers
    return result


@app.post("/v1/models")
async def create_model(model: ModelCreate, _: None = Depends(require_admin)) -> dict:
    provider = router.registry.setdefault(model.provider, {
        "base_url": model.base_url,
        "api_key_env": model.api_key_env,
        "models": {},
    })
    provider["base_url"] = model.base_url
    provider["api_key_env"] = model.api_key_env
    provider["models"][model.model] = {
        "tier": model.tier,
        "enabled": True,
        "input_usd_per_mtok": model.input_usd_per_mtok,
        "output_usd_per_mtok": model.output_usd_per_mtok,
    }
    _save_provider_registry()
    return {"provider": model.provider, "model": model.model, "enabled": True}


@app.patch("/v1/models/{provider}/{model_name}")
async def update_model(
    provider: str,
    model_name: str,
    update: ModelUpdate,
    _: None = Depends(require_admin),
) -> dict:
    if provider not in router.registry or model_name not in router.registry[provider]["models"]:
        raise HTTPException(status_code=404, detail="model not found")
    facts = router.registry[provider]["models"][model_name]
    facts["enabled"] = update.enabled
    if update.tier is not None:
        facts["tier"] = update.tier
    if update.input_usd_per_mtok is not None:
        facts["input_usd_per_mtok"] = update.input_usd_per_mtok
    if update.output_usd_per_mtok is not None:
        facts["output_usd_per_mtok"] = update.output_usd_per_mtok
    _save_provider_registry()
    return {"provider": provider, "model": model_name, **facts}


@app.delete("/v1/models/{provider}/{model_name}")
async def delete_model(
    provider: str,
    model_name: str,
    _: None = Depends(require_admin),
) -> dict:
    if provider not in router.registry or model_name not in router.registry[provider]["models"]:
        raise HTTPException(status_code=404, detail="model not found")
    del router.registry[provider]["models"][model_name]
    if not router.registry[provider]["models"]:
        del router.registry[provider]
    _save_provider_registry()
    return {"provider": provider, "model": model_name, "deleted": True}


def _save_provider_registry() -> None:
    path = Path("contracts/provider-registry.json")
    path.write_text(json.dumps({"providers": router.registry}, indent=2) + "\n", encoding="utf-8")


@app.get("/v1/ledger/{tenant}")
async def ledger_summary(tenant: str) -> dict:
    envelope_id = ledger.ensure_envelope(tenant, hard_cap)
    return {"tenant": tenant, "envelope": envelope_id, **ledger.snapshot(envelope_id)}


@app.get("/v1/events")
async def event_stream(limit: int = 50) -> list[dict]:
    event_file = Path("data/events.jsonl")
    if not event_file.exists():
        return []
    events = [json.loads(line) for line in event_file.read_text(encoding="utf-8").splitlines() if line]
    return list(reversed(events[-limit:]))


@app.get("/v1/battery")
async def battery_results() -> dict:
    result_file = Path("battery/results/battery-v1.json")
    if not result_file.exists():
        return {"verdict": "not-run", "task_count": 0}
    return json.loads(result_file.read_text(encoding="utf-8"))


@app.post("/v1/reconcile")
async def reconcile(provider_invoice_usd: Decimal) -> dict[str, str]:
    drift = ledger.reconcile(provider_invoice_usd)
    return {"drift_usd": f"{drift:.6f}", "status": "ok" if drift == 0 else "drift"}


@app.post("/v1/supervisor/observe")
async def observe(agent_id: str, tool: str = "", args: str = "", state_delta: bool = True) -> dict:
    supervisor = Supervisor(presets["balanced"]["supervisor"])
    finding = supervisor.observe(agent_id, tool, args, state_delta)
    if finding is None:
        return {"finding": None}
    event = publisher.publish(
        "t_default",
        "intervention",
        {"type": finding.intervention.value.upper(), "reason": finding.kind, "actor": "supervisor",
         "evidence": finding.evidence},
        {"latency_ms": 0},
    )
    return {"finding": finding.kind, "intervention": finding.intervention.value, "event": event["id"]}


@app.post("/v1/auction/bids")
async def submit_bid(task_id: str, value: float) -> dict:
    auctioneer.submit(Bid(task_id=task_id, value=value))
    return {"queued": task_id}


@app.post("/v1/auction/clear")
async def clear_auction() -> dict:
    winners = auctioneer.clear()
    return {"winners": [bid.task_id for bid in winners],
            "remaining": [bid.task_id for bid in auctioneer.queue]}


@app.get("/", response_class=HTMLResponse)
async def dashboard() -> str:
    page = Path("dashboard/index.html")
    return page.read_text(encoding="utf-8") if page.exists() else "<h1>The Regulator</h1>"
