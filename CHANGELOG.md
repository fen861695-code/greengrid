# Changelog

All notable changes follow Keep a Changelog. Versioning follows Semantic Versioning.

## [Unreleased]

### 第二批第 10 项：节能审查/碳评自查 + 绿证台账（2026-09-08）
- 新增 `energy_review.py`：按31号令(2025-09-01施行，废止2号令)判定审查层级与同步碳评、GB40879-2021 PUE分级、970号文枢纽绿电80%/上架率60%对照、申报材料清单。
- 新增 `green_cert_ledger.py`：绿证买入/核销守恒、一证一核销、租户申报绿电凭证覆盖率核查（与碳账单市场法抵扣闭环）。
- 新增端点 GET energy-review/policy、POST energy-review/check、POST green-cert/ledger|demo。
- 绿电合规页新增节能审查自查卡、绿证台账卡；新增测试18例，后端579 passed、覆盖率84.82%。

### 第二批第 9 项：多租户碳账单（2026-09-08）
- 新增 `carbon_billing.py`：省级→区域→全国官方因子取值（公告2024年第33号）、位置法/市场法双口径、无凭证绿电不抵扣、逐租户排放与排序、碳价情景。
- 新增端点 GET /electricity/carbon-billing/factors、POST /carbon-billing/build、POST /carbon-billing/demo。
- 绿电合规页新增多租户碳账单卡（省份因子下拉、租户编辑表、双口径分组柱图、排放排名）。
- 新增 tests/test_batch2_carbon.py 12 例；后端 561 passed、覆盖率 84.53%；实测位置法32083t/市场法20707t/绿电减排11376t。

### 第二批第 8 项：真实结算复盘（2026-09-08）
- 新增 `settlement_review.py`：账单逐科目对账（容差分级/净差口径/漏项与待账单识别）、优化兑现率+总电量守恒校验、DR 到账核对；demo 用公开数据演练并标注 simulated_demo。
- 新增端点 GET /electricity/settlement/template、POST /settlement/review、POST /settlement/demo。
- 结算对账页新增"真实结算复盘"卡（模板下载、CSV 粘贴复盘、模拟演练、对账表与兑现率）。
- 新增 docs/数据模板/greengrid_settlement_template.csv 与填表说明第 4 节；新增 tests/test_batch2_settlement.py 15 例；后端 549 passed、覆盖率 84.46%。

### 第二批第 7 项：VPP/需求响应全链工作台（2026-09-08）
- 新增 `dr_workflow.py`：邀约→评估→申报→执行→核证→结算六环状态门闭环；复用 capability_profile 与 safety_boundary；无企业实测曲线停在 awaiting_meter_data 不编金额；执行率门槛结算、偏差仅预警。
- 新增端点 GET /electricity/dr/stages、POST /electricity/dr/run（基线取事件日前 N 日同时段均值，可直传实测）。
- 前端协同优化页新增 DR 全链卡（六环步骤条、评估结论、资源分解、核证结算三线图）。
- 新增 tests/test_batch2_dr.py 13 例；后端 534 passed、覆盖率 84.13%；前端 tsc/vitest(10)/build 全绿；实测 5MW/2h/95%执行→响应9.5MWh、补偿2850元。

### 第二批第 6 项：源网荷储看板（2026-09-08）
- public_data 新增 renewable_day（按日期/园区/年份取绝对风光出力）。
- 新增 `microgrid_balance.py`：绿电→储→网优先级时序平衡，两条能量守恒账逐次校验；build_balance + compare_scenarios（S1全部网购/S2自发自用不反送/S3余电规范上网），含绿电占比、自用率、弃电率、网购碳排。
- 新增端点 POST /electricity/sgls/balance；前端协同优化页新增源网荷储看板卡（KPI、24h能量流图、三方案对比表）。
- 新增 tests/test_batch2_sgls.py 14 例；后端 521 passed、覆盖率 84.20%；前端 tsc/vitest(10)/build 全绿；实测 S2 较 S1 网购电量降 75.7%、守恒残差 0。

### 第二批第 5 项：储能充放策略（2026-09-07）
- 新增 `storage_strategy.py`：峰谷套利 + 需量管理，时序物理仿真，SOC 红线复用 safety_boundary；需量保障优先、充电不抬峰、PCC 防逆流；收益分电量/基本电费两笔，不填需量电价不编钱。
- 新增端点 `GET /electricity/storage/defaults`、`POST /electricity/storage/plan`（支持直接传负荷或公开轨迹回放）。
- 前端协同优化页新增"储能充放策略"卡（参数、6 徽标、双轴负荷/SOC 图、充放柱图、安全自检与溯源）。
- 新增 tests/test_batch2_storage.py 16 例；后端 507 passed、覆盖率 83.99%；前端 tsc/vitest(10)/build 全绿。

### 公开数据集补充（2026-09-07，commit 9279c85）
- 新增国内电力碳因子 40 条（生态环境部/国家统计局 公告2024年第33号：全国3口径+7区域+30省），供第 9 项多租户碳账单。
- 新增乌兰察布 2023/2024、和林格尔 2025 逐时气象（Open-Meteo，零缺失），archive_timeseries 支持 site/year，默认向后兼容；新增 6 例加载器测试。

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
