# Changelog

All notable changes follow Keep a Changelog. Versioning follows Semantic Versioning.

## [Unreleased]

### Added
- **Batch-2 item 4 (safety-boundary gate)**: `safety_boundary.py` reviews any coordination/storage/DR plan against 18 citable red lines before execution — cooling envelope (GB 50174 / ASHRAE A1, drift duration, set-point step, anti-condensation), storage SOC hard/economic bands + PCS rating + anti-backfeed (DB65/T 4686), green-direct no-backfeed and 60% self-consumption (NDRC 650), capacity/security-load ceiling, task SLA conservation & deadlines, GB/T 44260 DR deviation/duration; returns pass/warn/block plus a structured Feishu approval hook (urgent approval vs notify). 2 endpoints, a coordination-tab safety card with dangerous/safe presets and the full rule book, 31 new backend tests.
- **Batch-2 item 3 (adjustable-capability profile / DR-VPP access self-check)**: `capability_profile.py` builds a data-center adjustable-resource profile grounded in T/CES load census guide, GB/T 44260-2024 and the Mengxi demand-response rule (compute time-shift measured from the real task portfolio, cooling/storage as explicit assumptions, UPS excluded as safety floor), T1-T6 response classes, Mengxi/national access-threshold checklist with cited document numbers, day-ahead bid suggestion with the real D-1 invitation timeline and baseline verification method, SLA safeguards; 2 API endpoints and a coordination-tab profile card; 19 new backend tests.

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
