# GreenGrid — Green Compute & Electricity Coordination Platform

> **AI inference routing + electricity trading decisions** in one platform.
> Find the optimal balance across **cost, speed, quality, carbon, and electricity price**.
> 35 AI models + 9 electricity trading modules + 7 professional AI agents. Works out of the box — no GPU, no Ollama, no API key required.

[中文](./README.md) | English

---

## Table of Contents

- [What is GreenGrid](#what-is-greengrid)
- [Features](#features)
- [Screenshots](#screenshots)
- [Quick Start](#quick-start)
- [Usage Guide](#usage-guide)
- [Electricity Trading](#electricity-trading)
- [AI Inference Routing](#ai-inference-routing)
- [Feishu AI Agents](#feishu-ai-agents)
- [Cloud API Setup](#cloud-api-setup)
- [Architecture](#architecture)
- [API Reference](#api-reference)
- [Data Sources](#data-sources)
- [Security Audit](#security-audit)
- [Tech Stack](#tech-stack)
- [Development & Testing](#development--testing)
- [FAQ](#faq)
- [License](#license)

---

## What is GreenGrid

GreenGrid merges two systems into a closed loop of **"picking the right model + picking the right time to run it"**:

1. **GreenGrid Inference Router** — recommends the optimal AI model (local/cloud) based on task type, budget, latency, and carbon signals. Supports batch orders, cost comparison, and carbon tracking.
2. **SuanDianTong Electricity Trading** — a spot-market decision system for AI data centers covering market monitoring, price analysis, load scheduling, trading strategy, green power compliance, demand response, and settlement.

**Core value**: Run training when electricity is cheap, curtail flexible load during peaks; check carbon when picking models, check green ratio when buying power. One platform optimizes both **compute cost** and **electricity cost**.

---

## Features

| Module | Capabilities |
|--------|-------------|
| Workspace | Natural-language input, model recommendation, alternative comparison |
| Electricity Trading | 9 sub-modules: trading desk, market overview, price analysis, load scheduling, trading strategy, contracts, green power, demand response, settlement |
| Feishu Agents | 7 real Aily agents via lark-cli group-thread bridge (offline keyword fallback), auto-routing |
| Concierge | LLM function-calling chat for model selection and ordering |
| Model Playground | Single-model preview, compare price/latency/energy/carbon |
| Batch Orders | CSV/JSON batch tasks with auto-routing |
| Carbon Signals | 7 major grid regions carbon intensity, hourly carbon calendar |
| Settings | 6 cloud API key management, admin token |

---

## Screenshots

### Electricity Trading Desk

![Trading Desk](docs/images/01-electricity-workbench.png)

Today's electricity cost (¥800K), monthly optimization gain (¥3.728M), green power ratio (22.5%), demand response revenue (¥620K), plus real-time market status, alerts, and tasks.

### Market Overview

![Market Overview](docs/images/02-market-overview.png)

8-province spot price comparison bar chart and policy updates (Order #42, Document #688, demand response rates).

### Price Analysis

![Price Analysis](docs/images/03-price-analysis.png)

24-hour day-ahead spot price area chart with contract price reference, plus 7-day trend.

### Load Scheduling

![Load Scheduling](docs/images/04-load-scheduling.png)

100MW AI data center load structure (rigid inference 45MW + flexible training 30MW + batch 10MW + cooling 12MW + auxiliary 3MW), 6-period schedule, optimization comparison.

### Trading Strategy

![Trading Strategy](docs/images/05-trading-strategy.png)

Procurement mix pie chart (annual 55% + monthly 20% + spot 15% + green 10%), 96-point bidding curve, revenue estimation.

### Green Power Compliance

![Green Power](docs/images/06-green-power.png)

Compliance tracking (current 22.5%, target 30%), monthly holdings vs target, 4 procurement channels, compliance advice.

### Demand Response

![Demand Response](docs/images/07-demand-response.png)

Biddable capacity 37MW, provincial compensation rates, 5 historical responses totaling ¥620K.

### Settlement

![Settlement](docs/images/08-settlement.png)

Monthly cost breakdown, P&L attribution (net ¥3.728M), daily clearing chart, deviation analysis.

### Feishu AI Agents

![Feishu Agents](docs/images/09-feishu-agents.png)

7 professional agent cards, group message stream, quick questions, auto-routing.

### AI Workspace

![Workspace](docs/images/10-workspace.png)

Natural-language requirement input with automatic model recommendation showing price, latency, energy, and carbon.

### Model Playground

![Model Preview](docs/images/11-model-preview.png)

Enter a prompt, select models, preview outputs and performance metrics side by side.

### Concierge Chat

![Concierge](docs/images/12-concierge-chat.png)

LLM function-calling concierge with direct chat and smart recommendation modes.

### Carbon Signals

![Carbon Signals](docs/images/13-carbon-signal.png)

7 grid regions ranked by carbon intensity with hourly carbon calendar heatmap.

### Batch Orders

![Batch Orders](docs/images/14-batch-order.png)

Upload CSV or paste JSON for batch task submission with auto-routing.

### Settings

![Settings](docs/images/15-settings.png)

6 cloud provider API key management, stored locally with masked display.

---

## Quick Start

### Requirements

- Python 3.13+
- Node.js 20+ (24.18 verified)
- No GPU or Ollama required

### Installation

```bash
# Clone
git clone https://github.com/fen861695-code/greengrid.git
cd greengrid

# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac
pip install -e ".[dev]"
set PYTHONPATH=src              # Windows: $env:PYTHONPATH="src"
uvicorn greenflex.api:app --reload --port 8000

# 2. Frontend (new terminal)
cd apps/web
npm install
npm run dev
```

Open http://127.0.0.1:5173

---

## Usage Guide

### Scenario 1: Pick a model in natural language

On the **Workspace** page, describe your task:

> "Classify these user reviews, about 2000 items, need JSON output"

The system auto-detects task type (classification), complexity (medium), recommended tier (balanced), and suggests models with estimated price, latency, energy, and carbon.

### Scenario 2: Compare models

On the **Model Playground** page, enter a prompt and select multiple models to preview side by side — compare output quality, tokens, latency, price, energy, and carbon.

### Scenario 3: Batch processing

On **Batch Orders**, upload a CSV (one task per row). The system auto-routes each task to the optimal model. Download results CSV and C2PA credentials when done.

### Scenario 4: Electricity trading decisions

1. **Trading Desk** — check today's tasks (day-ahead deadline, green power purchase, DR invitation)
2. **Price Analysis** — view 24h curve, identify peak/valley windows
3. **Load Scheduling** — follow compute-power coordination advice:
   - 10:00-14:00 solar valley (¥0.20-0.31) → run all training
   - 18:00-20:00 peak (¥0.65-0.82) → rigid load only
4. **Trading Strategy** — view 96-point bidding curve (est. ¥1.98M/month savings)
5. **Green Power** — track compliance (22.5% vs 30% target)
6. **Demand Response** — calculate peak-shaving revenue (37MW×2h×¥2.7 ≈ ¥200K/event)
7. **Settlement** — review P&L attribution (¥3.728M net monthly)

### Scenario 5: Ask an AI agent

In **Electricity → Feishu Agents**:
- Click an agent card to ask directly
- Or type freely — questions auto-route to the right expert
- "How to optimize PUE?" → Energy & Cooling Director
- "How to fill the green power gap?" → Compliance & ESG Officer

### Scenario 6: Connect cloud models

Enter API keys on the **Settings** page (stored locally, never uploaded). 6 providers supported.

---

## Electricity Trading

### Data Baseline

- Simulated Guangdong spot market data, August 2026
- 100MW AI data center load model
- Day-ahead avg ¥0.388/kWh, peak ¥0.823 (18:00), valley ¥0.200 (12:00)
- Policy basis: Order #42 (renewable consumption weight), Document #688 (green power direct connection)

### 9 Sub-modules

| Module | API Endpoint | Description |
|--------|-------------|-------------|
| Trading Desk | `/api/v1/electricity/workbench` | Tasks, market status, alerts, daily report |
| Market Overview | `/api/v1/electricity/overview` | 8-province prices, policies |
| Price Analysis | `/api/v1/electricity/price` | 24h curve, 7-day trend, province compare |
| Load Scheduling | `/api/v1/electricity/load` | Load structure, optimization curve, schedule |
| Trading Strategy | `/api/v1/electricity/strategy` | Procurement mix, bidding curve, revenue |
| Contracts | `/api/v1/electricity/contracts` | Contract management, signing progress |
| Green Power | `/api/v1/electricity/green` | Compliance tracking, channels, advice |
| Demand Response | `/api/v1/electricity/demand-response` | Capacity, rates, history |
| Settlement | `/api/v1/electricity/settlement` | Cost breakdown, P&L, deviation |

---

## AI Inference Routing

### Model Catalog

- **15 local models**: Qwen2.5 series (0.5B-72B), DeepSeek-R1, Llama 3.1, etc.
- **20 cloud models**: GPT-4o, Claude 3.5, DeepSeek-V3, Gemini, etc.
- Every model has an `official_data_source` field citing pricing pages, technical reports, and energy benchmark papers.

### Task Classifier

Dedicated Qwen2.5 task classifier (rule-based in MVP):
- 7 task types: classification, extraction, summarization, generation, analysis, code, translation
- 3 complexity levels: simple / medium / complex
- Auto-recommends tier: economy / balanced / quality / enterprise

### Simulated Inference

No GPU or Ollama needed — built-in `SimulatedInferenceProvider`:
- Simulates output, token count, and latency by model tier
- MD5-hash seeding for deterministic output
- ±15% random latency variation

---

## Feishu AI Agents

7 professional agents covering the full data center electricity chain:

| Agent | Role | Expertise |
|-------|------|-----------|
| 📋 Policy Research | Policy Radar | Order #42/#688, pilot applications, subsidies |
| 🌿 Green Power Development | Resource Scout | Direct connection, PPA negotiation, solar |
| ❄️ Energy & Cooling | Technical Director | PUE optimization, liquid cooling, cooling dispatch |
| ⚡ Power Trading | Trading Operator | Spot arbitrage, contracts, demand response |
| 💼 Asset Securitization | Capital Architect | Green bonds, REITs, carbon finance |
| 🧠 Compute Scheduling | Technical Brain | Compute-power coordination, elastic orchestration |
| ✅ Compliance & ESG | Compliance Gatekeeper | Green certificates, carbon accounting, ESG reports |

- Each agent has 3+ data-driven expert replies
- **Two modes**: with backend .env (group chat id + 7 bot open_ids), questions are posted to the real Feishu group via local lark-cli and the Aily agent answer is collected from the message thread (~10-30s); without config or offline, keyword replies are used
- Questions auto-route by keyword matching
- API: `POST /api/v1/electricity/feishu/ask`

---

## Cloud API Setup

6 cloud providers supported. Configure via Settings page or environment variables:

| Provider | Env Variable | Pricing Page |
|----------|-------------|--------------|
| OpenAI | `GREENFLEX_OPENAI_API_KEY` | https://openai.com/api/pricing/ |
| Anthropic | `GREENFLEX_ANTHROPIC_API_KEY` | https://www.anthropic.com/pricing |
| DeepSeek | `GREENFLEX_DEEPSEEK_API_KEY` | https://platform.deepseek.com/pricing |
| Alibaba Bailian | `GREENFLEX_ALIBABA_API_KEY` | https://help.aliyun.com/zh/model-studio/billing-for-model-studio |
| Volcengine Ark | `GREENFLEX_BYTEDANCE_API_KEY` | https://www.volcengine.com/docs/82379/1099320 |
| Google AI | `GREENFLEX_GOOGLE_API_KEY` | https://ai.google.dev/pricing |

You can also use a `.env` file (see `.env.example`).

---

## Architecture

```
GreenGrid/
├── backend/src/greenflex/
│   ├── api.py                  # FastAPI entry (CORS/TrustedHost/security middleware)
│   ├── routes.py               # API routes (AI routing + electricity + Feishu agents)
│   ├── container.py            # DI container
│   ├── models.py               # SQLAlchemy models
│   ├── electricity.py          # Electricity market data & Feishu agents (~700 lines)
│   ├── task_classifier.py      # Qwen2.5 task classifier
│   ├── simulated_provider.py   # Simulated inference provider
│   ├── cloud_provider.py       # 6 cloud API provider skeleton
│   ├── agent_integration.py    # External agent integration
│   ├── runtime_settings.py     # API key runtime store (masked)
│   ├── security.py             # Rate limiting + body size limits
│   ├── concierge/              # Concierge (LLM function-calling)
│   │   ├── agent.py            # Agent core loop
│   │   ├── llm_client.py       # OpenAI-compatible client (lazy key resolution)
│   │   ├── tools.py            # 6 function-calling tools
│   │   ├── memory.py           # Conversation memory
│   │   └── router.py           # /api/v1/concierge/* routes
│   └── services.py             # Core business logic
├── apps/web/src/
│   ├── pages/
│   │   ├── ElectricityPage.tsx # Electricity trading (9 tabs + Feishu agents)
│   │   ├── WorkspacePage.tsx   # AI inference workspace
│   │   ├── ChatPage.tsx        # Concierge chat
│   │   ├── PreviewPage.tsx     # Model playground
│   │   ├── BatchOrderPage.tsx  # Batch orders
│   │   ├── CarbonSignalPage.tsx# Carbon signals
│   │   └── SettingsPage.tsx    # Settings
│   ├── api/
│   │   ├── client.ts           # OpenAPI typed client
│   │   └── electricity.ts      # Electricity API types
│   └── styles.css              # Global styles
└── docs/images/                # Documentation screenshots
```

---

## API Reference

Start the backend and visit http://127.0.0.1:8000/docs for interactive Swagger UI.

### Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/models` | Model catalog (35 models) |
| POST | `/api/v1/recommendations` | Model recommendation |
| POST | `/api/v1/previews` | Model preview |
| POST | `/api/v1/chat` | Direct chat |
| POST | `/api/v1/orders` | Create batch order |
| GET | `/api/v1/orders` | List orders |
| POST | `/api/v1/concierge/chat` | Concierge chat |
| GET | `/api/v1/signals/regions` | Grid carbon signals |
| GET | `/api/v1/electricity/workbench` | Trading desk |
| GET | `/api/v1/electricity/price` | Price data |
| GET | `/api/v1/electricity/load` | Load data |
| GET | `/api/v1/electricity/green` | Green power compliance |
| POST | `/api/v1/electricity/feishu/ask` | Ask Feishu agent |
| PUT | `/api/v1/settings/cloud-api` | Update cloud keys (admin token required) |

---

## Data Sources

### AI Model Data
- **Pricing**: Official pricing pages from each provider
- **Energy**: Watt Counts (arXiv 2607.26571, H100), JouleBench (arXiv 2608.00008)
- **Technical reports**: GPT-4 (arXiv:2303.08774), DeepSeek-V3 (arXiv:2412.19437), Qwen2.5 official
- Every model record includes an `official_data_source` field

### Electricity Market Data
- **Simulated** Guangdong spot market data, August 2026 baseline — not investment advice
- Policy basis: NDRC Order #42, Document #688, Document #34
- Demand response rates: Guangdong 2026 annual trading (peak ¥2.7/kWh, valley ¥0.298/kWh)

---

## Security Audit

**Date**: 2026-08-16
**Scope**: Backend Python, frontend TypeScript/React, configuration, dependencies, API auth, API key handling

**Verdict: Secure for local use.**

### Security Measures

| Category | Measure | Status |
|----------|---------|--------|
| Secret management | No hardcoded keys; .env gitignored | ✅ Pass |
| Key display | API returns masked previews only (sk-\*\*\*abcd) | ✅ Pass |
| Key logging | No keys printed in logs | ✅ Pass |
| Network binding | Backend binds 127.0.0.1 only | ✅ Pass |
| Host validation | TrustedHostMiddleware restricts to localhost | ✅ Pass |
| CORS | Restricted to configured web_origin | ✅ Pass |
| Admin auth | Settings changes require X-Admin-Token (hmac.compare_digest) | ✅ Pass |
| SQL injection | All via SQLAlchemy ORM, no raw SQL concatenation | ✅ Pass |
| XSS | React auto-escaping, no dangerouslySetInnerHTML | ✅ Pass |
| Command injection | subprocess uses create_subprocess_exec (no shell=True) | ✅ Pass |
| Rate limiting | 10-30 req/min on inference/chat/concierge/Feishu endpoints | ✅ Pass |
| Body size limits | 8KB-6MB per endpoint | ✅ Pass |
| Dependencies | FastAPI 0.139 / SQLAlchemy 2.0 / Pydantic 2.13 (latest stable) | ✅ Pass |

### Fixes Applied This Audit
- Added rate limiting (20/min) and body size limit (8KB) to `/api/v1/electricity/feishu/ask`

### Known Limitations (acceptable for local tool)
1. Read endpoints have no auth (electricity data is simulated)
2. Admin token stored in plaintext file (single-machine use)
3. No HTTPS (localhost only)
4. Feishu messages in-memory (reset on restart)
5. For production deployment: add user auth, HTTPS, persistent database, WAF

---

## Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Backend | Python + FastAPI | 3.13 / 0.139 |
| ORM | SQLAlchemy | 2.0 |
| Database | SQLite (dev) | — |
| Frontend | React + TypeScript | 19 / 5.9 |
| Build | Vite | 8 |
| Charts | Recharts | 3.9 |
| Data fetching | TanStack Query + openapi-fetch | 5.10 / 0.15 |
| AI | OpenAI-compatible API (function-calling) | — |
| Quality gates | ruff + mypy(strict) + pytest(coverage>=80%) + tsc + vitest | 384 backend / 10 frontend tests |

---

## Development & Testing

```bash
# Backend tests
cd backend
set PYTHONPATH=src
.venv\Scripts\python.exe -m pytest tests/ -q

# Frontend type check
cd apps/web
npx tsc -b

# Frontend tests (single run)
npx vitest run
```

---

## FAQ

**Q: Can I use it without API keys?**
A: Yes. The built-in simulated provider works without any keys. Configure keys to call real cloud models.

**Q: Do I need Ollama or a GPU?**
A: No. Local models run in simulation mode with placeholder output and simulated latency.

**Q: Is the electricity data real?**
A: It's simulated based on the Guangdong spot market, August 2026 baseline. Policy references and price ranges are realistic, but specific numbers are simulated. Not investment advice.

**Q: Where are API keys stored?**
A: Locally only — server memory and browser sessionStorage. API responses return masked previews.

**Q: Are the Feishu agents real AI?**
A: Two modes: configured (group + bot ids) = real Aily agents answering in Feishu threads via lark-cli; unconfigured/offline = keyword rule replies as fallback for demos.

**Q: How do I deploy to a server?**
A: Backend: `uvicorn greenflex.api:app --host 0.0.0.0`. Frontend: `npm run build` then serve with nginx and reverse-proxy /api. Add HTTPS and authentication for production.

---

## License

MIT License
