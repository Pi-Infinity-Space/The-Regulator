# The Regulator

> **A framework-agnostic control plane that sits between you and your agent stack, and delivers equal-or-better task quality while consuming as few resources as possible.**

Agent frameworks are excellent at *executing* — LangGraph, AutoGen, CrewAI, and bespoke stacks all get work done. None of them is accountable for what the work *costs*. The Regulator is the deciding layer wrapped around any of them: it meters every call, ledger every dollar, routes cheap-first, watches for runaways, and allocates scarce capacity by computed value — so quality stays at baseline while spend, compute, latency, and human firefighting drop.

**Status: runnable local build.** The repository now ships a Python sidecar, ledger, cascade registry, presets, supervisor detectors, auctioneer, dashboard, Battery harness, adapter contracts, deployment templates, and gate evidence. Provider savings and external compliance targets remain design claims until measured or certified.

## Quickstart

```bash
uv python install 3.12
uv venv --python 3.12 .venv312
uv pip install --python .venv312/Scripts/python.exe -r requirements-dev.txt
.venv312/Scripts/python.exe -m uvicorn sidecar.app:app --reload --port 8000
```

Open `http://localhost:8000/`, then proxy an OpenAI-compatible call:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "x-regulator-tenant: demo" \
  -H "x-regulator-preset: frugal" \
  -d '{"model":"gpt-4o-mini","messages":[{"role":"user","content":"Hello"}]}'
```

Set `PROVIDER_OPENAI_API_KEY` or `PROVIDER_ANTHROPIC_API_KEY` for real provider traffic. Docker Compose is prepared under `deploy/compose.yaml`; Docker is not required for local Python execution.

## GitHub Pages admin console

The static control console is in `docs/` and is deployed automatically by `.github/workflows/pages.yml`.

In repository Settings → Pages, set **Source** to **GitHub Actions**. After deployment, open the Pages URL and choose **Connect backend**.

- Enter the public HTTPS URL of the running Regulator API.
- Enter `REGULATOR_ADMIN_TOKEN` only if the backend is configured with admin authentication.
- GitHub Pages can show live model state and add, remove, enable, disable, and price models.
- Provider API keys are server-side environment variables. The browser receives only key configuration status, never secret values.

Configure CORS on the backend:

```bash
REGULATOR_ALLOWED_ORIGINS=https://<github-user>.github.io
REGULATOR_ADMIN_TOKEN=<long-random-token>
```

## The Invariant

Every capability must demonstrably reduce at least one of the four resources at equal-or-better task quality — or must directly enable measuring and governing those resources. If it does not, it does not ship.

## Four resources, four mechanisms

The Regulator governs four resources:

| Resource | Meaning |
|---|---|
| **API spend** | Dollars and tokens spent at model/tool providers |
| **Compute** | CPU/GPU-seconds consumed by local models and heavy tools |
| **Latency** | Wall-clock time per task, p50/p95 |
| **Human attention** | Human interventions, monitoring and triage per task |

It governs them with four mechanisms:

| Mechanism | What it does |
|---|---|
| **Budget ledger** | Double-entry accounting for spend: envelopes with reserve → debit → release, token-bucket rate limits, soft alerts and hard caps |
| **Cascade router** | Try the cheapest capable model first; escalate up a chain only on low confidence (the FrugalGPT strategy) |
| **Supervisor** | Watch live agent behavior for loops, stalls, and burn anomalies; intervene on a ladder: alert → pause → merge → restart → early-stop → kill |
| **Auction** | When concurrency slots are scarce, allocate them by sealed-bid auction — bids computed by the system's own value function, not by user money, so deep pockets cannot buy priority |

A **slider** with three presets — **Frugal / Balanced / Quality-first** — selects the operating point on the cost–quality frontier. Presets are versioned JSON, retunable without a redeploy. "Equal-or-better quality" is always measured against a *named baseline* — the same task run unregulated — never against an intuition.

## Architecture at a glance

```text
  your agent stack (data plane)         The Regulator (control plane)
  LangGraph · AutoGen · CrewAI · bespoke
         │
         │  override base_url —— the whole integration
         ▼
  ┌─────────────┐   X-Regulator-* headers    ┌──────────────────────────┐
  │   sidecar   │◄──────────────────────────►│  ledger · router ·       │
  │   proxy     │   regulator.event/v1        │  supervisor · auctioneer │
  └──────┬──────┘                            │  policy · API/dashboard  │
         │                                   └───────────┬──────────────┘
         ▼                                               │
  model/tool providers                 PostgreSQL · Redis · NATS · OTel
```

Integration is layered, not religious: the **sidecar proxy** (OpenAI-compatible HTTP) governs *every* stack from day one — the integration story is "change your `base_url`." Deep **in-framework adapters** add graph-aware control later: LangGraph at Level 2, AutoGen at Level 4. Both sit on the same five contracts (ledger, event envelope, proxy, detection, preset schema), so a pilot can start on the proxy and graduate to an adapter without re-integrating.

**Stack:** Python 3.12 · FastAPI · gRPC · PostgreSQL 16 (append-only ledger) · Redis · NATS JetStream · OpenTelemetry · React/Next.js dashboard. Hosting climbs a deliberate ladder — Compose → PaaS → Kubernetes — because ops spend is one of the four resources this product exists to conserve.

## Roadmap

Five levels, each ending in a tagged release, a demonstration, and a written gate review. Levels are gates, not calendar phases: time-box by shedding scope, never by weakening a gate.

| Level | Theme | Release |
|---|---|---|
| **L0 — Walking Skeleton** | One proxied call metered, ledgered, capped, reconciled to the cent | v0.0.x |
| **L1 — MVP: All Four Mechanisms** | Ledger + cascade + supervisor + auction, slider, dashboard; the Battery shows the Pareto thesis | v0.1.0 |
| **L2 — Hardened Pilot** | Multi-tenant, explainable, full intervention ladder, LangGraph adapter, 3–5 pilots with verified savings | v0.5.0 |
| **L3 — Compliance & Multi-Region Prep** | SOC 2 readiness, pen test, second region, failover drills with zero ledger drift | v0.9.0 |
| **L4 — General Availability** | Kubernetes, SLOs, billing, AutoGen adapter, launch | v1.0.0 |

32 ideal solo-engineer weeks total (≈ 12–16 realistic calendar months); a 2–3 person team split along L1's workstreams ≈ 5–6 months. The levels do not change either way.

## How the build proves it is still The Regulator

Every level ends with three instruments, all committed to the repository as evidence:

1. **The Battery** — a versioned benchmark suite run in two modes, *baseline* (Regulator bypassed) vs *regulated* (through the Regulator at each preset). A level passes only on a Pareto delta: no resource worse than baseline, at least one strictly better, quality within a stated tolerance.
2. **The Demo Script** — one ~5-minute scripted demonstration whose every step is the idea made visible; a caveat spoken over a step counts as a defect.
3. **The Gate Review** — a fixed question set answered in writing, always including the two standing questions: *which resources did this level reduce, and what did I build that serves none of them?* — and *if I stopped building right now, would what exists already save somebody real money?*

The Regulator also dogfoods itself: from L0 onward, all benchmark and development traffic runs through its own sidecar, and the Battery's spend is ledgered. A tool that cannot regulate its own construction cannot be trusted to regulate someone else's.

## Repository layout (planned)

```text
regulator/
├── sidecar/          # data-plane proxy (FastAPI): metering, enforcement, OpenAI-compatible
├── control/          # ledger · router · supervisor · auction · policy · events · api
├── adapters/         # deep adapters (LangGraph at L2, AutoGen at L4)
├── dashboard/        # React/Next.js operator UI
├── battery/          # benchmark suite: tasks, seeded faults, harness, committed results
├── contracts/        # the five contracts: SQL migrations, JSON schemas
├── deploy/           # compose / PaaS / helm
└── docs/             # adr/ (decision records) · gates/ (L0–L4 gate reviews)
```

## Documentation

| Document | Answers |
|---|---|
| [The Regulator — Build Blueprint](./The_Regulator_Build_Blueprint.md) | *How do I build it, alone, in what order — and how do I know at every step I'm still building The Regulator?* Levels, tasks with estimates, contracts, hosting ladder, runbooks, runnable L0/L1 scaffold |
| *Agent Resource Regulator — Architecture Document* ([docx](./Agent_Resource_Regulator_Architecture.docx) · [pdf](./Agent_Resource_Regulator_Architecture.pdf)) | *What is The Regulator and why will it work?* The four mechanisms in full depth |

Three documents, one system: the architecture document holds the *what and why*; the blueprint holds the *when and how*; the repository holds the *evidence*. When two disagree, the evidence outranks the plan, and the plan outranks the intent.

## License

MIT. The working product name remains "The Regulator".
