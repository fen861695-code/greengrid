# Changelog

All notable changes follow Keep a Changelog. Versioning follows Semantic Versioning.

## [Unreleased]

### Added

- **Batch-2 item 2 (data-grounded day-ahead forecasting)**: `forecasting.py` with 6 explainable baselines auto-selected by walk-forward backtest on the real series (no ML dependencies), empirical P10/P90 residual bands, public-cluster IT-load forecast, Ulanqab renewable-share forecast (statistical backtest for history, NWP physical conversion for next 14 days, no fabricated accuracy), joint 24h forecast, 4 API endpoints, forecast-to-optimizer loop, and a coordination-tab forecast panel showing backtest metrics vs realized values. EDA scripts under analysis/. Tests: 435 passed, 82.94% coverage.

- **Batch-2 item 1 (domestic tariff + public-data ingestion)**: Inner-Mongolia western grid TOU tariff rule engine (`domestic_tariff.py`, 7 voltage levels, windy/calm seasons, jianfeng/shengu, 24/96-point curves, April official table cross-check) and a local public-data loader (`public_data.py`: Ulanqab weather-to-renewable curve, Alibaba/Google cluster workload replay, German day-ahead price for algorithm validation only). Registry records now carry provenance (enterprise/public) surfaced as three-state badges (simulated/public/enterprise); day-ahead scheduler accepts an external green-curve override; 8 new API endpoints and a one-click public-data card on the coordination tab. Tests: 421 passed, 82.55% coverage.

- **Batch-1 compute-power coordination landing upgrade**: live/simulated data-source registry with global status badge, zero-dependency CSV importer (Chinese/English headers) for load/price/workload domains, standard CSV data templates for enterprise handover, workload flexibility classification (rigid / short-deferrable / long-continuous / long-interruptible), explainable day-ahead greedy scheduler (green-aware, no-new-peak guarantee, energy conservation), and a "协同优化" tab with before/after comparison chart.
- Architecture, security, provenance, and rollback baseline.
- Responsive user workspace, preview comparison, batch upload, orders, GreenBill, and Token Passport.
- Ollama HTTP adapter, fixed-query NVIDIA telemetry capture, compressed artifacts, and persistent leased worker.
- Deterministic simulated pricing, flexible scheduling, actual Token settlement, retries, and partial success.
- Backend, frontend, security, dependency, and desktop/mobile Playwright quality gates.

### Security

- Explicit local-only host, CORS, trusted host, CSP, request-size, and rate-limit controls.
- Content-free Passport and runtime content purge with retained audit hashes.
