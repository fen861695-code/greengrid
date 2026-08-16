# GreenGrid — Green Compute & Electricity Coordination Platform

> **AI inference routing + electricity trading decisions** in one platform.
> Find the optimal balance across **cost, speed, quality, carbon, and electricity price**.
> 35 AI models (15 local + 20 cloud) + 8 electricity trading modules. Works out of the box — no GPU, no Ollama, no API key required.

[中文](./README.md) | English

---

## What is GreenGrid

GreenGrid merges two systems:

1. **GreenFlex Inference Router** — recommends the optimal AI model (local/cloud) based on task type, budget, latency, and carbon signals. Supports batch orders, cost comparison, and carbon tracking.
2. **SuanDianTong Electricity Trading** — a spot-market decision system for AI data centers covering market monitoring, price analysis, load scheduling, trading strategy, green power compliance, demand response, and settlement.

The closed loop: **run training when electricity is cheap, curtail flexible load during peaks; check carbon when picking models, check green ratio when buying power.**

## Features

### AI Inference Routing
- Concierge chat (natural language → model recommendation)
- Model playground (single-model preview, compare price/latency/energy/carbon)
- Batch orders (CSV/JSON, auto-routing)
- 35-model catalog with official data source citations
- 6 cloud API providers (OpenAI/Anthropic/DeepSeek/Alibaba/ByteDance/Google)
- C2PA content credentials + provenance

### Electricity Trading
- **Trading Desk** — tasks, real-time market status, alerts, deviation monitoring, daily reports
- **Market Overview** — 8-province spot price comparison, policy updates
- **Price Analysis** — 24h curves, peak/valley spread, 7-day trends
- **Load Scheduling** — 100MW model (rigid/flexible), compute-power coordination
- **Trading Strategy** — procurement mix, 96-point bidding curves, arbitrage revenue
- **Green Power Compliance** — 30% renewable target tracking, certificate procurement
- **Demand Response** — peak-shaving revenue calculator, provincial compensation rates
- **Settlement** — cost breakdown, daily clearing, P&L attribution, deviation analysis

### Carbon Signals
- 7 major grid regions carbon intensity
- Hourly carbon calendar heatmap (24h × 31d)

## Quick Start

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e ".[dev]"
set PYTHONPATH=src            # Windows: $env:PYTHONPATH="src"
uvicorn greenflex.api:app --reload --port 8000

# Frontend (new terminal)
cd apps/web
npm install
npm run dev
```

Open http://127.0.0.1:5173

## Tech Stack

| Layer | Tech |
|-------|------|
| Backend | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| Frontend | React 19, TypeScript, Vite, Recharts, TanStack Query |
| AI | OpenAI-compatible API (DeepSeek first), function-calling |
| Tests | pytest (238+ cases), vitest |

## Data Sources

- **Model pricing**: official pricing pages (OpenAI, Anthropic, DeepSeek, Alibaba Bailian, Volcengine, Google AI)
- **Energy**: Watt Counts (arXiv 2607.26571), JouleBench (arXiv 2608.00008)
- **Electricity**: simulated Guangdong spot market data, August 2026 baseline
- **Policy**: China NDRC Order #42 (renewable consumption weight), Document #688 (green power direct connection)

## Security

- API keys stored locally only (browser sessionStorage + server memory)
- Backend binds to 127.0.0.1 by default
- .env is gitignored
- Concierge endpoint: 20 req/min rate limit, 32KB body limit

## License

MIT
