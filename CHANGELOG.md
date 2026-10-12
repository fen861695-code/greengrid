# Changelog

All notable changes follow Keep a Changelog. Versioning follows Semantic Versioning.

## [Unreleased]

### 蒙西口径最终校准 + AutoPilot 全闭环 + dev-practices 整理（2026-10-12）

- 修复风季选表错配：蒙西两期电价表原按“月份≥7”切换，官方实际按风季对应（小风季为 6-8 月），曾导致 6 月错用大风季表、9 月（大风季）错用小风季表；改为按风季选表（6/7/8 月取小风季 7 月期、其余取大风季 4 月期），并补覆盖 4/6/7/8/9/12 月的回归测试。
- 修复看板峰/谷/均价写死旧值与引擎曲线漂移：市场总览、电价分析、负荷时段建议、飞书专家话术统一由官方引擎曲线现算。最终 220kV 大风季峰 0.6699/平 0.4511/谷 0.2838、日均 0.4431、峰谷价差 0.3861、价差率 136%；小风季（6-8 月）峰 0.6026、19-21 尖峰 0.6998、13-15 深谷 0.2280。
- 新增 AutoPilot 自动驾驶全闭环（数据盘点→联合预测→日前优化→储能充放→安全校核→执行指令→飞书推送，可查历史运行）、日内滚动调度、现货日报收件箱解析（96→24 点、GBK、元/MWh↔元/kWh）、蒙西官网公开件抓取器；飞书联动深化（多智能体会商/日历/群消息/快捷 Dock）；新增端到端生产模拟与回归测试。
- 工程整理（dev-practices）：清理临时探针、日志与抓取的构建残留，analysis 仅保留可复现的证据/报告脚本；后端 666 测试通过、覆盖率 84.42%，前端 tsc/vitest(10)/生产 build 通过；.env、backend/data 不入库。
- 新增《GreenGrid功能使用测试说明书_2026-09-11.docx》（28 页、29 张输入/输出截图）与 docs/tr_0911 截图目录。


### 计算审计 + 地区口径统一收敛蒙西（2026-09-11）

- 修复真实计算 bug：蒙西尖峰/深谷旧公式对整个峰谷价乘 1.2/0.8，改为只浮动"代理购电电量分量"（固定分量不浮动），与 2026-07 官方表逐分对齐；新增 2026-07 电价表并按月自动选期。
- 全项目默认地区由广东改为蒙西：市场总览 24 点电价改由官方峰谷引擎现算（220kV 大风季最终值：峰 0.6699/平 0.4511/谷 0.2838、日均 0.4431、价差率 136%），DR 改蒙西细则（日前 0.10-1.50、紧急最高 3 元/kWh），PUE 准入口径改 ≤1.2，飞书话术同步。
- 同区锁死：选外省电价/导入外省日报返回跨区"仅算法验证"告警；外省统一降为省间对照。权威口径落档 public_data/prices/蒙西权威数据与政策口径基线_2026-09.md。
- 后端 666 测试通过，前端 tsc/vitest(10)/build 通过；Playwright 实测截图 docs/region_shots/。



### 全功能真人走查 + 功能使用测试说明书 V2.0（2026-09-10）
- 按企业真实岗位工作流逐屏走查 5 大模块、21 个屏幕、101 个后端路由；核心选型/试跑/协同优化/自动驾驶/绿电合规/结算/AI法案合规链路真实跑通。
- 接口级冒烟：45 个无参 GET 全部 200，5 个缺参 GET 正确返回 422，0 个 500；后端 663 测试通过（覆盖率 84.39%），前端 vitest 10 通过、tsc/build 通过。
- 真实公开数据回放：山东现货日前 2025-06-21 电价 + 阿里集群轨迹负荷 + 乌兰察布绿电，协同优化 252,695→189,947 元、日省 62,748 元（24.83%）、绿电消纳 42.92%→45.23%。
- 修复系统设置页 /favicon.ico 404：index.html 补内联 SVG 标签图标。
- 新增《GreenGrid功能使用测试说明书_2026-09-10.docx》（约 33 页、30 张输入/输出截图）与 docs/tr_0910 截图目录。


### V2.4.2 国内现货日报自动接入器（2026-09-10）
- 新增现货日报收件箱解析器（CSV/XLSX、GBK、96→24 点聚合、元/MWh↔元/kWh、省份日期自动识别）与 3 个 API；自动驾驶电价来源新增“收件箱最新一份”。
- 修复只载电价未载负荷时优化成本被填 0 的缺陷（缺域用示例整体兜底，标记 live+sample）。
- 新增 scripts/spot_autofetch.py 定时拉取脚本；前端新增收件箱卡片。后端 656 测试通过。

### 前端整体改版：双主题设计系统 + 补齐历史未样式化页面（2026-09-09）
- 新增双主题设计令牌系统（styles.css 首个 :root 浅色方案 A「清爽专业浅色 SaaS」+ [data-theme=dark] 深色「数据驾驶舱」），统一三套历史命名空间（--ink/--text/el-* 等），侧栏底部加主题切换开关（AppLayout，localStorage 持久化，main.tsx 渲染前恢复防闪烁）。
- 全局硬编码颜色令牌化：styles.css 结构性浅色与语义色全部走变量；ElectricityPage/CompliancePage/WorkspacePage/RecommendationCard/CarbonCalendarHeatmap 内联中性色令牌化（图表彩色保留）。
- 顺手补齐历史上从未写过 CSS 的页面：RL 路由器（.rl-* 全套卡片/模式选择/进度条）、合规报告（.compliance-* 评分环/统计/平台信息栅格）、C2PA 内容凭证（.c2pa-*）、ghost 按钮、spinner 等。
- 修复深色下问题：管家页主区写死浅底、电力页小输入框深底浅字反色、渐变标题深底发暗、白色半透明工具条/输入区。
- 验证：tsc 0 错、vitest 10/10、build 通过（CSS 89.54kB）；10 个页面浅色+深色逐页截图（docs/usage_shots/33-50），三套风格对比见 docs/前端改版方案对比.html。业务逻辑、接口、数据零改动。


### 真实人员使用走查 + 4 处体验修复（2026-09-09）
- 以 4 类岗位（交易/能效经理、值班调度、合规专员、管理员）逐页真实操作，32 个输入/结果页全部截图，产出带图详解 Word：`docs/GreenGrid真实使用测试报告_2026-09-09.docx`（原图 docs/usage_shots/，生成脚本 analysis/make_word_report.py）。
- 修复①：安全审查证据列泄漏 Python 字典 repr（[{'period':0,...}]），safety_boundary.py 三处证据全部改中文人话并加回归断言。
- 修复②：电力交易页头"数据基准"写死广东模拟，载入公开数据后自相矛盾；改为随数据源三态动态显示。
- 修复③：日内滚动时间轴英文触发键 price:/load: 中文化（电价偏高/负荷偏离）。
- 修复④：数据源说明双重括号改中点分隔。后端 597 passed/84.96%，前端 tsc/vitest(10)/build 通过。

### 全功能生产模拟测试 + 3 项修复（2026-09-09）
- 新增端到端生产模拟脚本 `analysis/e2e_production_sim.py`：按"D-1 日前→D 日日内→月底结算→平台底座→异常边界"真实岗位时序打全部接口，51 个检查点全过，结果落 `analysis/e2e_result.json`。
- 修复①（较重要）：日前优化在电价与绿电反相关时会让绿电消纳反降；`scheduler.py` 增加"绿电消纳硬底线"对调修复，保证挂绿电曲线后消纳只升不降、峰值不突破、总电量守恒。
- 修复②：未知负荷轨迹来源由 404 统一为 422 参数错误（ValueError，报错附合法取值）。
- 修复③：多租户碳账单省份名归一化，"广东省/广东 "等输入可匹配官方短名"广东"，未知省份仍 422 不静默降级。
- 新增回归测试 `tests/test_e2e_regression.py` 3 例，同步 2 处旧契约；后端 597 passed、覆盖率 84.98%；前端 tsc/vitest(10)/build 全绿；浏览器 19 页面/Tab 走查通过。完整报告见 `docs/全功能测试报告_2026-09-09.md`。

### 第二批第 11 项：日内滚动优化（触发式）（2026-09-08）
- 新增 `rolling_dispatch.py`：hold-on-no-trigger 策略，仅价格/负荷超阈触发，冻结已执行、逐轮过安全门，历史轨迹回放三套方案对比；41天真实回测证明盲目定时重排0胜率（analysis/backtest_rolling.py 可复现）。
- 新增端点 GET electricity/rolling/evidence、POST rolling/replay、POST rolling/demo。
- 协同优化页新增日内滚动卡（触发时间线+三方案对比图）；新增测试15例，后端594 passed、覆盖率84.98%。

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


## Unreleased — 2026-09-10 — Frontend V2 cockpit shell + global Feishu dock
- Two-level tech navigation: dark icon rail (5 modules) + grouped sub menu; electricity sub-items sync with internal tabs via `?tab=`; horizontal tab bar hidden on desktop, restored as drawer under 1024px.
- Global floating FeishuDock on every page: push text and five interactive action cards (group/approval/task/doc/base) plus the 7-expert chat stream; honest live/simulated status.
- Backend: POST /api/v1/electricity/feishu/push and /feishu/action; FeishuLiveBridge.push_text/push_card; 11 new tests (608 passed, 85.05% coverage).
- Light/dark themes retained; navigation frame keeps a dark command-deck look in both themes.

## [未发布] 2026-09-10
- 新增：算电协同指挥舱总览页（/），KPI/待办/飞书动态/快捷入口全部走真实接口
- 调整：原任务输入 hero 迁至 /recommend「智能选型报价」；新增全局面包屑顶条与飞书在线状态
- 调整：电力协同页标题/描述随 10 个 Tab 切换
- 验证：飞书真实问答、文本推送、交互卡片三链路 live 全通；5 类卡片离线报文校验通过

## [未发布] 2026-09-10（V2.3 飞书能力深化）
- 新增：飞书任务/云文档/多维表台账/日历日程**真实创建**（旧版仅推卡片），创建后回带飞书链接
- 新增：多智能体会商（最多 3 位专家依次真实应答、汇总商会卡片推群）
- 新增：经营晨报一键生成并推群（行情/待办/数据接入状态全部取真实接口）
- 新增：回拉真实飞书群消息到系统；电力页「飞书联动」Tab 升级为飞书协同中心
- 新增：全局飞书坞快捷入口（晨报/会商/建任务）与创建回执
- 验证：后端 622 测试通过、覆盖率 84.93%；七项能力均在真实飞书租户实测通过
- 边界：真实审批实例需管理员预定义审批流，暂保持卡片；定时晨报/群事件自动回复为后续增量

## [未发布] 2026-09-10（V2.4 算电协同自动驾驶）
- 新增：autopilot 自动驾驶闭环，一键跑完数据盘点→联合预测→日前优化→储能→安全校验→自动指令→飞书推送
- 新增：规则引擎 5 类自动动作（算力追绿电/算随电动/谷充峰放/需求响应待命/安全兜底），数量与时间窗全部由真实 24h 曲线现算，每条标注政策/论文依据
- 新增：电力协同「自动驾驶」Tab（KPI、阶段流水线、24h 调度曲线、指令卡、依据卡）
- 新增：4 个 autopilot 端点；报告可一键推真实飞书群（已实测）
- 依据：2026 四部门 AI 与能源双向赋能行动方案、53 号文、AI+能源实施意见、广东算随电动、和林格尔实践、Google VCC
- 验证：后端 634 测试通过、覆盖率 85.14%；前端 tsc/10 测试/构建全绿

## [未发布] 2026-09-10（V2.5 国内现货日前电价）
- 新增：山东电力现货真实日前出清曲线（2024-01~2026-01，736 个完整日，15分钟级原始，日前逐小时），入库 public_data/prices
- 新增：shandong_dayahead_day 加载器与 meta/preview/apply 三个端点，元/MWh 自动换算元/kWh
- 新增：公开数据卡「山东现货日前电价（国内真实现货·推荐）」，一键载入优化器，徽标◐公开
- 调整：德国日前电价降级为极端场景对照，国内日前优化默认走山东真实曲线；蒙西分时表保留
- 验证：后端 640 测试通过、覆盖率 85.14%；前端 tsc/10 测试/构建全绿；浏览器贯通实测

## [未发布] 2026-09-10（V2.4.1 日前电价默认国内）
- 变更：自动驾驶日前电价默认从内置模拟切换为国内蒙西官方峰谷分时电价（内发改价费字〔2023〕1630号），可选山东现货日前真实出清价（2024-01~2026-01，71521行）或沿用已载入数据
- 新增：run_day_ahead 支持显式电价注入；autopilot/run 增加 price_source；前端电价来源下拉与来源标识条
- 验证：后端 645 测试通过、覆盖率 85.17%；前端类型/单测/构建全绿


## [Unreleased] V2.4.3 - 2026-09-10
### 新增
- 蒙西（内蒙古电力交易中心 www.imptc.com）公开披露抓取器：免登录搜索公开文档、一键抓取附件，表格自动进现货收件箱。
- 端点 electricity/mengxi/channels|search|pull；前端自动驾驶页“蒙西官网公开披露”区块。
### 说明
- 实测确认蒙西每日96点出清曲线在会员系统（人脸识别登录），公开区仅有通知/规则/汇总，96点走账号导出通道。
- 后端测试增至 663 例，覆盖率 84.39%。
