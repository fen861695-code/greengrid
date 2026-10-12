# GreenGrid 项目记忆文档

> 新会话/新窗口读取本文档即可快速恢复项目上下文。代码现状一律以 `D:\GreenGrid` 实际文件为准。
> 最后更新：2026-10-12

---

## 零、主地区口径（2026-09-11 起）

- **全项目唯一主地区＝蒙西（内蒙古·乌兰察布/和林格尔）**：电价用 domestic_tariff 官方峰谷引擎（内置 2026-04/2026-07 两期、按月选期），绿电用乌兰察布 Open-Meteo，碳用内蒙古因子 0.6849；权威数字以 `public_data/prices/蒙西权威数据与政策口径基线_2026-09.md` 为准。
- 山东现货/德国价/美国碳/广东等只作"省间/算法验证对照"，与蒙西搭配时必须带跨区告警，不得当蒙西落地结论。
- 蒙西关键值：到户 0.33-0.36 元/度、煤电基准 0.2829、现货上限 1.5、DR 日前 0.10-1.50/紧急最高 3 元、新建 DC PUE≤1.2、和林格尔绿电≥80%、绿证 2026Q1 均价 7.76 元/张。
- 尖峰/深谷只浮动代理购电电量分量、固定分量不浮动（曾修过此处 bug，勿回退）。

> **2026-10-12 最终校准（权威，取代 0911 中间值）**：220kV 大风季（1-5/9-12 月）峰 0.6699/平 0.4511/谷 0.2838、日均 0.4431、峰谷价差 0.3861、价差率 136%；小风季（6-8 月）峰 0.6026、19-21 尖峰 0.6998、13-15 深谷 0.2280。风季选表按 {6,7,8}（勿再用月份≥7）。
> 当日按 dev-practices 整理：清理临时探针/日志/抓取构建残留，analysis 仅留可复现脚本；后端 666 passed/覆盖率 84.42%，前端 tsc/vitest(10)/build 全过；全部提交并推送 origin/main。

## 一、项目基本信息

- **项目名称**：GreenGrid — 绿色算力 × 电力协同平台（AI 推理路由 + 电力交易决策 + 合规凭证）
- **参赛**：2026 AI 先锋未来人才大赛（队名 Fen minutes），40 强项目，飞书方案文档见 git remote/README
- **正式项目根**：`D:\GreenGrid`（唯一工作副本；其余历史副本已归档到各自同盘 `_archive/`）
- **仓库**：https://github.com/fen861695-code/greengrid（前身 suan-diantong / greenflex）
- **形态**：单租户本地 MVP，无登录无支付；后端单端口同时托管 API 与前端构建产物
- **API 默认只监听 127.0.0.1，不得直接暴露公网**
- **Python 包名仍为 `greenflex`**（pyproject name=greengrid）；枚举值 `greenflex.*`、C2PA assertion label、默认 HMAC 占位串等**协议标识刻意保留**，不要改

### 技术栈（实际版本，以 lock 文件为准）

- 后端：Python 3.13（`>=3.13,<3.14`）、FastAPI 0.139、SQLAlchemy 2.0（async）、Pydantic 2.13、SQLite WAL
- 前端：React 19.2、TypeScript 5.9、Vite 8、react-router-dom 7、TanStack Query 5.10、openapi-fetch 0.15、Recharts 3.9（**不是 ECharts**）、lucide-react；包管理 pnpm（npx 也可用）；Node 24（.nvmrc）
- 推理：默认 `SimulatedInferenceProvider`（无需 GPU/Ollama/Key），可选 6 家 OpenAI 兼容云 API
- 类型来源：后端 OpenAPI 导出 → `apps/web/src/api/schema.d.ts`（openapi-typescript 生成，勿手改）

---

## 二、目录与模块地图

### 后端 `backend/src/greenflex/`

| 文件 | 职责 |
|------|------|
| `api.py` | FastAPI 入口：安全中间件、lifespan 建表/seed、单端口 StaticFiles 托管 `apps/web/dist` + SPA catch-all |
| `routes.py` | 全部 HTTP 路由（AI 路由、订单、凭证、电力、飞书联动、concierge、**v2：RL 路由器 / AI Act / C2PA**） |
| `container.py` | 依赖注入容器（含 RLRouter 单例注入） |
| `services.py` | 核心业务编排；queue_depth 为真实队列计数；推荐后写 RL shadow 决策 |
| `domain.py` | 领域枚举/值对象（StrEnum）、推荐策略 |
| `recommendation.py` | 任务分类→复杂度→两阶段规则路由（GreenRouterRuleV1，详见第五节） |
| `task_classifier.py` | 规则/小模型任务分类器 |
| `rl_router.py` | v2 PPO 风格 RL 路由器：disabled/shadow/advisory/autonomous 四模式，shadow 只记录不覆盖 |
| `c2pa.py` | C2PA 兼容 Token Passport（模拟 HMAC-SHA256 签名） |
| `ai_act_compliance.py` | EU AI Act 合规评估（JSON + Markdown 报告） |
| `electricity.py` | 九大电力交易模块数据 + 7 个飞书智能体（静态模拟数据，长数据行，E501 已 per-file ignore） |
| `feishu_live.py` | **真实飞书 Aily 桥接**：lark-cli 群内 @机器人→轮询话题线程取真实回答；跳过 Working/Completed 进度条消息；失败自动回退 electricity 离线话术 |
| `data_sources.py` | **第一批**：三数据域（负荷/电价/任务）live/simulated 状态注册表，进程内单例 registry，导入数据只存内存 |
| `domestic_tariff.py` | **第二批1**：蒙西工商业峰谷电价规则引擎（7电压等级/大小风季/尖峰深谷/24·96点，4月官方表交叉校验） |
| `public_data.py` | **第二批1**：本地公开数据加载器（乌兰察布2023-25/和林格尔2025气象→绿电曲线、阿里/Google轨迹回放、德国电价验证用、国内40条碳因子供第9项），archive_timeseries(site,year)/china_carbon_factors，运行时不联网 |
| `forecasting.py` | **第二批2**：日前24h负荷/绿电预测；6基线walk-forward回测自动选模、P10/P90经验区间、历史日统计回测/未来日NWP物理转换、joint联合预测；准确率必须来自真实回测 |
- `capability_profile.py`（第二批3）：可调能力画像/准入自检（T1-T6、蒙西+GB/T44260门槛、申报建议、SLA护栏），端点 GET capability/access-rules、POST capability/profile
- `safety_boundary.py`（第二批4）：安全边界审查门（18条红线hard/soft、六类审查、pass/warn/block、feishu_alert审批钩子），端点 GET safety/rules、POST safety/review；纯函数只读不写
- `storage_strategy.py`（第二批5）：储能充放策略，峰谷套利+需量管理；时序物理仿真卡 PCS功率/SOC带/防逆流，SOC常量复用 safety_boundary，反向预留电量做到需量优先于套利，收益分电量/基本电费两笔（不填需量电价不编钱）；端点 GET storage/defaults、POST storage/plan
- `microgrid_balance.py`（第二批6）：源网荷储平衡，绿电→储→网优先级时序仿真、两条能量守恒账校验，build_balance/compare_scenarios(S1/S2/S3)，端点 POST sgls/balance；public_data.renewable_day 取绝对风光出力
- `dr_workflow.py`（第二批7）：需求响应六环闭环（evaluate/make_declaration/event_baseline/build_dispatch/verify_and_settle+run_dr_case），复用能力画像与安全门，无实测停 awaiting_meter_data，端点 GET dr/stages、POST dr/run
- `settlement_review.py`（第二批8）：月度账单逐科目对账+优化兑现率+电量守恒+DR到账核对，缺账单 awaiting 不编金额，端点 GET settlement/template、POST settlement/review|demo
- `carbon_billing.py`（第二批9）：多租户碳账单，省→区域→全国官方因子（公告2024年33号），位置法/市场法双口径、凭证绿电才抵扣、租户排放排序+碳价情景，端点 GET carbon-billing/factors、POST carbon-billing/build|demo
- `energy_review.py`（第二批10）：节能审查+碳评自查，31号令审查层级/当量值折标、GB40879 PUE分级、970号文绿电80%，端点 GET energy-review/policy、POST energy-review/check
- `green_cert_ledger.py`（第二批10）：绿证买入-持有-核销台账与凭证覆盖率，1张=1000kWh一证一核销，端点 POST green-cert/ledger|demo
- `rolling_dispatch.py`（第二批11）：触发式日内滚动（hold-on-no-trigger，仅价格≥10%/负荷≥5MW触发），冻结已执行+逐轮安全门+历史回放三方案对比，41天回测证据 BACKTEST_EVIDENCE（analysis/backtest_rolling.py），端点 GET rolling/evidence、POST rolling/replay|demo
| `data_import.py` | **第一批**：零依赖 CSV 导入器，中英文表头别名、坏行跳过、模板常量 TEMPLATES |
| `workload_model.py` | **第一批**：任务四分类（刚性/短时可推迟/长时连续/长时可中断）+ 柔性画像汇总 |
| `scheduler.py` | **第一批**：日前优化 v1，可解释贪心时移（绿电加权打分、不超原峰、柔性电量守恒），导入数据优先否则内置样例 |；**第二批1** run_day_ahead 增 green_override 外部绿电曲线入参
| `catalog.py` | 35 模型目录（15 本地 + 20 云；enabled=10 本地 + 20 云） |
| `energy_estimator.py` | L1-L5 五级能耗估算 |
| `concierge/` | LLM function-calling 智能管家（agent/llm_client/tools/memory/router/schemas） |
| `simulated_provider.py` | 模拟推理（MD5 做确定性种子，非安全用途，带 noqa S324） |
| `cloud_provider.py` / `hybrid_provider.py` / `adapters*.py` | 云 API 与 Provider 适配 |

### 前端 `apps/web/src/`

- `pages/`：Workspace（工作台，index 路由）、Chat、Preview、Electricity（10 标签页，含**协同优化**：数据源状态/CSV上传/柔性画像/日前优化对比）、CarbonSignal、**RLRouter**、**Compliance**、BatchOrder、Orders、OrderDetail、Passport、Settings —— 共 12 个页面、10 个主导航项
- `api/`：openapi-fetch client、类型 `schema.d.ts`（生成物）、electricity 类型
- 端到端生产模拟：`analysis/e2e_production_sim.py`（51 检查点：日前/日内/月底/平台/异常五阶段，结果落 analysis/e2e_result.json）；回归测试 tests/test_e2e_regression.py；scheduler 有绿电消纳硬底线（对调修复，只升不降）；未知负荷源=422；碳因子省名归一化（2026-09-09，597 passed/84.98%）
- 真人使用走查：docs/usage_shots/ 32 张输入/结果截图 + 带图 Word（make_word_report.py 可再生成）；safety 证据串必须中文（禁 dict repr，有回归断言）；页头数据基准三态动态；滚动触发键中文（2026-09-09，597 passed/84.96%）
- 测试：`vitest run`（App.test.tsx 走 MSW 风格 installFetch mock）

---

## 三、门禁与常用命令（Windows PowerShell）

```powershell
# 后端（在 backend/）
.venv\Scripts\python.exe -m ruff check .            # lint（已全绿）
.venv\Scripts\python.exe -m ruff format --check .   # 格式（已全绿）
.venv\Scripts\python.exe -m mypy src                # strict（已全绿，46 文件）
.venv\Scripts\python.exe -m pytest --cov=greenflex -q  # 402 passed, coverage 82.25% (gate 80)
.venv\Scripts\python.exe -m uvicorn greenflex.api:app --port 8000

# 前端（在 apps/web/）
npx tsc -b                    # 类型检查，0 错
npx vitest run                # 10 passed
npm run build                 # tsc -b && vite build，产物 dist 由后端托管
```

- 健康检查真实路径：`/health/live`、`/health/ready`（`/healthz` 会被 SPA catch-all 兜底成 HTML）
- ruff 配置在 `backend/pyproject.toml`：ignore RUF002/RUF003（中文标点误报）；tests/scripts 有 per-file-ignores；electricity.py 忽略 E501（静态长数据行）
- coverage 门禁已绿（81.82% ≥ fail_under=80，2026-09-05）：外部适配层 carbon_providers/carbon_intensity_service/cloud_provider/seed 从**离线门禁分母 omit**（需真实网络/云 Key，属真实环境集成测试），并为 task_classifier/simulated_provider/runtime_settings/gpu_calibrator/energy_estimator/concierge memory/hybrid 补 100 个单元测试；v2 模块覆盖率 ai_act 99%、rl_router 94%、c2pa 91%
- **第一批算电协同改造完成（2026-09-06）**：新增 data_sources/data_import/workload_model/scheduler 四模块 + tests/test_coordination_unit.py（19 例）；routes 新增 6 个 /electricity 端点（data-sources、reset、template、import、coordination/optimize、coordination/workload）；前端 ElectricityPage 加"协同优化"Tab 与全局真实/模拟徽标；docs/数据模板/ 三份 CSV 模板+填表说明；全过程见 docs/改造记录.md。关键约束：导入只存内存、优化默认不超原峰（peak_headroom=0）、零新依赖（CSV 标准库、贪心不用 scipy）。门禁 402 passed/82.25%。
- **第二批第1项完成（2026-09-07）**：domestic_tariff/public_data 两新模块 + data_sources 增 source 三态来源（enterprise/public）+ scheduler 增 green_override + routes 增 8 端点；前端协同优化页增'一键载入公开数据'卡（蒙西电价/乌兰察布绿电/集群负荷回放），徽标三态化（○模拟/◐公开/●企业）；tests/test_batch2_open_data.py 18 例（注意旧 test_public_data.py 是 Ember/GPU 数据集测试 57 例，勿覆盖）；全量 421 passed、82.55%；浏览器实测公开电价+负荷日省 31,934 元(7.32%)、叠加绿电曲线消纳 42.92%→45.65%；public_data/ 21 文件约6MB；第二批剩余 2-12 项见 docs/改造记录.md
- **第二批第2项完成（2026-09-07）**：forecasting.py（6基线回测自动选模+经验区间+NWP）+4端点+前端预测卡（回测指标/真实值对照/送入优化器闭环）；EDA 脚本 analysis/eda_forecast*.py 留档；实测 Google 负荷 nMAE9.6%、绿电统计 MAE0.267、NWP 不编造准确率；435 passed/82.94%。数据纪律：页面每个准确率带评估点数，预测值标注非实测。
- **真实飞书桥接已接通（2026-09-05）**：backend/.env 配 FEISHU_CHAT_ID + 7 个 FEISHU_AGENT_OPENIDS（群「ai数据中心团队」，.env 不入库）；开关 GREENFLEX_FEISHU_LIVE_ENABLED；新增 GET /electricity/feishu/status；ask 响应带 source=live/simulated、latency_ms；实测能效/绿电/政策三个智能体真实应答 15-26s；注意 Aily 线程里先有 Working/Completed 进度消息要跳过；thread_id 在首条回复出现后才挂到根消息上，故发现线程与取回复合并为一个轮询循环

---

## 四、v2 模块契约（2026-09-05 接通）

base 前缀 `/api/v1`：

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/rl/status` | 模式/会话状态/候选数（30） |
| GET | `/rl/decisions?limit=` | shadow 决策记录 |
| POST | `/rl/mode?mode=` | 切模式；非法值 400；autonomous 需 session_state=DEPLOYED 否则 400 |
| POST | `/rl/train` | PPO 更新；轨迹不足返回 insufficient_data（阈值 min_trajectories_per_update=10） |
| GET | `/compliance/ai-act` | JSON 合规报告 |
| GET | `/compliance/ai-act/markdown` | `text/markdown`，附件名 greengrid-ai-act.md |
| GET | `/passports/{id}/c2pa` | 拍平 manifest：claim_generator/format/title/manifest_id/assertions/signature(string)/signature_valid；未知 id 404 |

**现状说明**：默认 shadow 模式只记录影子决策、不覆盖规则推荐结果；advisory/autonomous 的"RL 选择真正改写推荐"尚未做深度闭环（autonomous 有状态门控），决赛演示走 shadow 即可。

---

## 五、推荐系统（仍然有效，保留自旧版记忆）

流水线：**TaskClassifier → ComplexityEstimator → GreenRouterRuleV1 两阶段选择**

- Phase 1 硬约束 6 条：上下文长度、截止时间、预算、质量底线、code×economy 门控、经济模式门控
- Phase 2 加权（分越低越好）：质量风险 35 / 价格 20 / 能耗 15 / 碳排 10 / 延迟 10 / 等待 5 / 可再生 -5；候选集内归一化；能耗碳排乘不确定性惩罚
- 模式：SMART（默认）/ECONOMY/QUALITY/MANUAL；高风险低置信度强制回退 quality 档
- 能耗分级：L1 本地实测 / L2 精确基准匹配 / L3 跨 GPU 归一化 / L4 解析模型 / L5 FLOPS 估算；无数据惩罚
- 离线评估：`backend/scripts/evaluate_recommendation.py`（85 用例，`--strict` 可作门禁）、`verify_recommendation.py`
- 手工/活服务器脚本统一在 `backend/scripts/manual/`（test_100.py、e2e_verify.py，不进单测）

### 数据真实边界（三层，对外口径必须一致）

- **measured**：本地模拟推理输出、token、延迟（演示环境下为仿真）；真实 NVML 能耗需接本地模型
- **estimated**：实测能耗 + PUE 假设推导
- **simulated**：电价、碳强度、绿电比例、服务价格、云侧数字 —— 全部模拟，不构成投资建议

---

## 六、2026-09-05 决赛前修复总览（本轮）

1. **v2 三模块接通**：rl_router/c2pa/ai_act 从"写了没接线"到 routes 注册、container 注入、services 写 shadow 决策；新增 30 个测试（7 API + 23 单元）
2. **前端**：schema.d.ts 按 41 个现行路径重生；tsc 51→0；RL 路由器/合规报告两页挂路由与导航；可见文案 GreenFlex→GreenGrid；修正 2 个 HEAD 就失败的陈旧测试
3. **后端门禁**：ruff 390→0（含 format）、mypy strict 45 历史 +16 新增共 61→0、pytest 384 全过、coverage 81.99% 过线
4. **真实隐患修复**：queue_depth 真实计数、model_cache 路径改 `./runtime/models`、routes 缺失的 RLRouter 类型导入、electricity 非安全用途 md5→sha256
5. **改名边界**：用户可见文案/OpenAPI title/claim_generator 改 GreenGrid；包名、类名 GreenFlexComplianceInfo、枚举值、assertion label 保留
6. 端到端冒烟：/health、全部 v2 端点、非法模式 400、未知 passport 404、SPA 两页均实测通过

---

## 七、仍待办 / 已知限制

1. coverage 门禁已过线（81.82%）；外部适配层（联网碳数据/云 API/进程入口）已从离线门禁 omit，若要进一步提升可给 routes/services/concierge agent 补 API 级测试
2. RL advisory/autonomous 真正覆盖推荐结果的闭环未做（当前 shadow）
3. 前端 bundle 单包 857KB（gzip 250KB），可做路由级 code-split（仅 vite 构建警告）
4. 置信度未校准、中文 token 估算偏低等旧产品待办仍成立（见 git 历史中的旧版记忆）
5. 在线飞书方案文档的对齐改动需用户本人确认后再动（外部高可见）

---

## 八、环境与踩坑备忘

- Windows + PowerShell；写文件统一 UTF-8、LF（Python 脚本写盘用 `newline=""`）
- 控制台直接打印中文常显乱码，是控制台编码假象，文件本身正常；读中文文件用 Read 工具
- PowerShell 内联 `python -c` 写多行/三引号易被转义打坏，补丁逻辑写成 .py 文件执行
- 停后台服务按端口找进程：`Get-NetTCPConnection -LocalPort 8000 | % OwningProcess | % { Stop-Process -Id $_ -Force }`（`$PID` 是 PowerShell 保留变量，别用）
- 不要用 TaskStop 停 uvicorn（曾挂起）；避免 `git stash -u`（工作区改动多），取基线用 `git worktree add`
- 2026-09-09 前端双主题改版：styles.css 双令牌系统（:root 浅色 + [data-theme=dark]），AppLayout 主题开关（localStorage 键 greengrid-theme），main.tsx 防闪烁；补齐 RL/合规/C2PA 历史缺失样式；截图 docs/usage_shots/33-50。


## 2026-09-10 前端 V2：科技指挥舱两级导航 + 全局飞书协同坞
- AppLayout 重写为 .gg-shell（74px 一级深色图标轨 + 244px 二级分组面板 + 内容）；一级 5 模块，电力二级四组 10 项，URL /electricity?tab=<key> 与内部 Tab 双向联动；桌面隐藏 .el-tabs，≤1024px 抽屉+恢复 Tab。NavLink active 必须用函数式 className（同 pathname 会全亮）。
- 新增 api/feishu.ts、components/FeishuDock.tsx（全局挂载）；后端新增 POST electricity/feishu/push 与 /feishu/action（kind: group/approval/task/doc/base，非法 422），FeishuLiveBridge.push_text/push_card；测试 tests/test_feishu_actions.py（autouse 打桩防真发群，测试机 .env 是真实群配置！）。
- 门禁：后端 608 passed/85.05%，前端 10 测试、tsc/build 绿；截图 docs/v2_shots_01~08。styles.css 末尾「V2 科技指挥舱框架」段，.gg-*/.fd-* 类。
- 待增量：飞书审批实例/任务/云文档/多维表/日历的真实 OpenAPI 创建（当前只推交互卡片到群）。

## 2026-09-10 V2.3 飞书能力深化（真实创建，不再只是卡片）
- 桥接 FeishuLiveBridge 新方法：_raw_api/create_task/create_markdown_doc/ensure_ledger/add_ledger_record/create_calendar_event/list_chat_messages；台账状态文件 backend/data/feishu_live_state.json（已 gitignore，含真实 bitable token 绝不入库）。
- 关键 API 事实：建多维表=POST /open-apis/bitable/v1/apps（不是 drive create_file），返回 data.app.{app_token,default_table_id,url}；建表 POST .../apps/{app}/tables；插记录 POST .../tables/{tbl}/records。日历=GET /calendar/v4/calendars/primary（data.calendar_id 扁平或 data.calendars[] 都要兼容），POST .../calendars/{id}/events，**timestamp 是秒级字符串**。任务=POST /task/v2/tasks（due.timestamp 毫秒字符串）。云文档=lark-cli `markdown +create --name x.md --content @file`。
- 新端点（前缀 /api/v1/electricity）：POST feishu/create-task|create-doc|ledger|calendar-event|relay|morning-brief，GET feishu/group-messages；feishu/action 的 task/doc/base 会先真建再推卡，返回 created。
- relay：默认链=_route_question 命中者+compliance 去重、最多 3；morning-brief 取 electricity.MARKET_OVERVIEW/WORKBENCH_TASKS/data_sources.registry.snapshot()。
- 测试：tests/test_feishu_expand.py（14 例，autouse _FakeBridge 必须覆盖 routes 调到的全部 bridge 方法，新增方法时两处 FakeBridge 都要补）。基线 622 passed/84.93%。
- 前端：ElectricityPage 的 FeishuOpsBar（协同中心 2x2）、FeishuDock 第二排 chip；feishu.ts 七方法。
- 铁律重申：改后端必须重启 uvicorn；含中文文件只用 Python io.open(utf-8) 改；.tsx/.ts 用 LF、.py/.css/.md 用 CRLF。

## 2026-09-10 V2.4 autopilot 自动驾驶闭环
- 新模块 backend/src/greenflex/autopilot.py（零依赖，statistics）：run_autopilot/evaluate_rules/list_runs/get_run/run_to_markdown/POLICY_BASIS/DEFAULT_RULE_PARAMS。
- 编排现有模块：registry.snapshot、forecasting.joint_day_ahead(date,source,pv_mw,wind_mw,cluster_it_mw)（扁平返回键 load_model/load_backtest.nmae_pct/green_mode/green_day_oos_mae）、scheduler.run_day_ahead(green_weight,green_override)（periods 键 price/green_ratio/baseline_flex_mw/optimized_flex_mw/optimized_total_mw）、storage_strategy.build_storage_plan（soc 键是 soc_pct）、safety_boundary.review_plan（检查项结论在 c['level']，汇总 verdict['counts']，grid 块 renewable_mw/load_mw、sla 块 baseline/optimized_flex_mw）。
- 端点 GET autopilot/rules、POST autopilot/run、GET autopilot/runs、POST autopilot/notify；请求模型 _AutoPilotRunRequest/_AutoPilotNotifyRequest 在 routes.py。
- 规则阈值用当天分位数（nearest-rank），DR 取 top-3 高峰小时；动作窗口用 _windows 合并连续小时。
- 前端 ElectricityPage.tsx 新增 AutoPilotTab（TABS 第二位 key=autopilot，icon=Workflow）、METRIC_ZH/ACTION_META_ZH 中文映射；styles.css .ap-*（浅色主题用 var(--text)/var(--muted)，勿再用 #e2e8f0 浅字）。
- 基线：后端 634 passed/85.14%/mypy 65 文件；新增 tests/test_batch2_autopilot.py 12 例。
- 定时自动跑：无需新依赖，用系统计划任务周期 POST autopilot/run（notify=true）即可；K8s 真正执行器在第三批。

## 2026-09-10 V2.5 山东国内现货日前电价
- 文件 public_data/prices/shandong_spot_price_15min.csv（11.3MB，UTF-8-SIG，21列，71520行）；日前价在每小时:00行（01:00~24:00 小时末口径，映射 hh-1），实时价96点/天；单位元/MWh，/1000 得元/kWh。
- public_data.shandong_spot_dates/meta/shandong_dayahead_day(date)；缓存 _SD_CACHE；缺文件抛 PublicDataMissingError，日期不全抛 ValueError。
- 端点 GET public-data/shandong-spot/meta、GET .../shandong-spot?date、POST .../shandong-spot-apply（写 price_curve source=public）。
- 前端 electricityApi.shandongSpotMeta/shandongSpot/applyShandongSpot；PublicDataCard 块「①+」，状态 sdDate 默认 2025-06-21。
- 下载通道：raw.githubusercontent 不可达，用 api.github.com /git/blobs/{sha} base64；源仓库 ronaldowzy/price_forecast。
- 基线：后端 640 passed/85.14%；新测试 tests/test_batch2_shandong_spot.py 6 例。

## 2026-09-10 V2.4.1 自动驾驶默认国内电价
- scheduler.run_day_ahead 增 price_override:list[float]|None、price_source_label:str|None（长度须与周期一致，24/96）。
- autopilot.run_autopilot 增 price_source: 'mengxi'(默认)|'shandong'|'registry'；_resolve_domestic_price(price_source,month)；PRICE_SOURCES 常量；返回顶层 price_source/price_source_zh，优化阶段 detail 写“电价来源：..”（不再塞 metrics）。
- 蒙西：domestic_tariff.MENGXI_2026_04 取 DEFAULT_VOLTAGE_KEY(two_220kv) 的 flat，build_series(flat,month,24)；山东：public_data.shandong_spot_dates()[-1] → shandong_dayahead_day(d)['price_yuan_kwh']。
- 端点 _AutoPilotRunRequest 增 price_source；前端 AutoPilotTab priceSource state + select + .ap-prov 条（is-cn 蓝/is-sim 橙）。
- 数据：public_data/prices/shandong_spot_price_15min.csv（71521行，2024-01-01~2026-01-14，日前+实时，元/MWh）。基线 645 passed/85.17%。

## 2026-09-10 V2.4.2 现货日报自动接入器
- 新模块 `spot_report.py`：收件箱 public_data/prices/spot_inbox，CSV/XLSX（标准库）、GBK、模糊列名、96→24 点聚合（自动判别小时起点/末口径）、元/MWh→元/kWh、省份日期识别；scan_inbox/newest_usable/fetch_report（仅 http(s)+UA，WAF 拦截如实报错）。
- scheduler 修复：只载电价未载负荷时负荷填 0 导致成本为 0 → 缺域用示例整体兜底，来源 live+sample。
- autopilot price_source 增 inbox；routes 增 spot/inbox|fetch|apply 三端点；scripts/spot_autofetch.py 定时 CLI。
- 前端自动驾驶页 SpotInboxCard + 下拉 inbox 选项。测试 test_spot_report.py 11 例；全量 656 passed/84.40%。
- 网络实测：gd.csg.cn 200、pm.gd.csg.cn 412 WAF、impc.cn 000、bjx/in-en 200；官方硬爬不可靠，走收件箱+直链+市场主体账户导出。


---

## V2.4.3 蒙西公开抓取器（2026-09-10）
- 官网 www.imptc.com（impc.cn 已死）；公开网关 /out 免登录无 WAF；接口 getPublicDocument + downLoad。
- 结论：公开区无每日96点曲线（会员系统+人脸识别），mengxi_public.py 只抓公开通知/规则/附件，96点走账号导出。
- 3 端点 channels/search/pull；前端 SpotInboxCard 内嵌蒙西搜索；663 passed/84.39%。

## 2026-09-10 全功能走查快照
- 绿基线：后端 663 passed / 84.39% / mypy 67 文件 / ruff 全绿；前端 tsc 0、vitest 10、build 过。
- 21 屏全部走查正常；最新测试说明书 docs/GreenGrid功能使用测试说明书_2026-09-10.docx（30 图，截图在 docs/tr_0910）。
- 本轮唯一代码改动：index.html 内联 SVG favicon（消除 404）。V2.4.2/V2.4.3 与本次改动均未 commit，等用户指示。
