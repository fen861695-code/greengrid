# GreenGrid 绿色算力电力协同平台

> **AI 推理路由 + 电力交易决策** 一体化平台。
> 在 **成本、速度、质量、碳排放、电价** 之间找到最优解。
> 内置 35 个 AI 模型 + 9 大电力交易模块 + 7 个专业智能体，开箱即用，无需 GPU、无需安装 Ollama、无需 API Key。

[English](./README.en.md) | 中文

---

## 目录

- [这是什么](#这是什么)
- [功能总览](#功能总览)
- [界面预览](#界面预览)
- [快速开始](#快速开始)
- [使用教程](#使用教程)
- [电力交易模块](#电力交易模块)
- [AI 推理路由模块](#ai-推理路由模块)
- [飞书智能体](#飞书智能体)
- [云 API 接入](#云-api-接入)
- [架构设计](#架构设计)
- [API 文档](#api-文档)
- [数据来源](#数据来源)
- [安全审查报告](#安全审查报告)
- [技术栈](#技术栈)
- [开发与测试](#开发与测试)
- [常见问题](#常见问题)
- [许可证](#许可证)

---

## 这是什么

GreenGrid 融合了两个系统，形成 **"选模型 + 选用电时段"** 的闭环：

1. **GreenGrid 绿色推理路由** — 根据任务类型、预算、延迟和碳信号，自动推荐最优 AI 模型，支持批量下单、成本对比、碳排追踪。
2. **电算通电力交易** — 面向 AI 数据中心的电力现货市场决策系统，覆盖行情监控、电价分析、负荷调度、交易策略、绿电合规、需求响应、结算对账。

**核心价值**：电价低时多跑训练任务，电价高时压减弹性负荷；选模型时看碳排，用电时看绿电比例。一个平台同时优化 **算力成本** 和 **电力成本**。

---

## 功能总览

| 模块 | 功能 |
|------|------|
| 工作台 | 自然语言需求输入、模型推荐、备选方案对比 |
| 电力交易 | 9 个子模块：交易工作台、市场总览、电价分析、负荷调度、交易策略、中长期签约、绿电合规、需求响应、结算对账 |
| 飞书联动 | 7 大专业智能体协同问答、群消息流、自动路由 |
| 智能管家 | LLM function-calling 对话，自然语言完成模型选择和下单 |
| 模型试跑 | 单模型预览，对比价格/延迟/能耗/碳排 |
| 批量下单 | CSV/JSON 批量任务，自动路由最优模型 |
| 碳信号 | 全国七大电网碳强度监控、分时碳日历热力图 |
| 设置 | 6 家云 API Key 管理、管理员令牌 |
| RL 路由器 | 四模式（shadow/advisory/autonomous）影子决策、训练轨迹、策略状态 |
| 合规报告 | EU AI Act 条款级合规评估（JSON/Markdown）+ C2PA 内容凭证 |

---

## 界面预览

### 电力交易工作台

![电力交易工作台](docs/images/01-electricity-workbench.png)

交易工作台展示今日电费（¥80.0万）、本月优化收益（¥372.8万）、绿电消纳比重（22.5%）、需求响应月收益（¥62.0万），以及实时市场状态、告警待办和今日任务。

### 市场总览

![市场总览](docs/images/02-market-overview.png)

八省现货市场电价对比柱状图，政策动态（42号令、688号文、需求响应补偿标准）。

### 电价分析

![电价分析](docs/images/03-price-analysis.png)

24 小时日前现货价格面积图（含月度合约参考线），近 7 天电价走势三线图。

### 负荷与算力调度

![负荷调度](docs/images/04-load-scheduling.png)

100MW AI 数据中心负荷结构饼图（刚性推理 45MW + 弹性训练 30MW + 批处理 10MW + 制冷 12MW + 辅助 3MW），6 时段调度建议，算电协同优化前后对比。

### 交易策略

![交易策略](docs/images/05-trading-strategy.png)

购电结构饼图（年度长协 55% + 月度竞价 20% + 现货 15% + 绿电 10%），96 点申报堆叠柱状图，收益测算。

### 绿电合规

![绿电合规](docs/images/06-green-power.png)

消纳进度追踪（当前 22.5%，目标 30%），月度持仓 vs 目标柱状图，4 种采购渠道对比，合规建议。

### 需求响应

![需求响应](docs/images/07-demand-response.png)

可申报容量 37MW，各省市补偿标准对比表，历史响应记录（5 次，累计收益 ¥62.0万）。

### 结算对账

![结算对账](docs/images/08-settlement.png)

月度电费构成饼图，盈亏归因（净收益 ¥372.8万），日清分柱状图与现货均价折线，偏差分析。

### 飞书联动

![飞书联动](docs/images/09-feishu-agents.png)

7 大专业智能体卡片，群消息流，快捷提问，自动路由到对应专家。

### AI 推理工作台

![AI工作台](docs/images/10-workspace.png)

自然语言输入需求，自动推荐最优模型，显示价格、延迟、能耗、碳排对比。

### 模型试跑

![模型试跑](docs/images/11-model-preview.png)

输入 prompt，选择模型，一键预览输出结果和性能指标。

### 智能管家对话

![智能管家](docs/images/12-concierge-chat.png)

LLM function-calling 智能管家，支持直接对话和智能推荐双模式。

### 碳信号监控

![碳信号](docs/images/13-carbon-signal.png)

全国七大电网碳强度排名，分时碳日历热力图。

### 批量下单

![批量下单](docs/images/14-batch-order.png)

上传 CSV 或粘贴 JSON，批量提交任务，自动路由。

### 设置

![设置](docs/images/15-settings.png)

6 家云服务商 API Key 管理，本地存储，脱敏显示。

---

## 快速开始

### 环境要求

- Python 3.13+
- Node.js 20+（开发机实测 24.18）
- 无需 GPU、无需 Ollama

### 安装与启动

```bash
# 克隆仓库
git clone https://github.com/fen861695-code/greengrid.git
cd greengrid

# 1. 启动后端
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac
pip install -e ".[dev]"
set PYTHONPATH=src              # Windows: $env:PYTHONPATH="src"
uvicorn greenflex.api:app --reload --port 8000

# 2. 启动前端（新终端）
cd apps/web
npm install
npm run dev
```

打开浏览器访问 http://127.0.0.1:5173

### Windows 一键启动

```bat
cd backend
start uvicorn greenflex.api:app --reload --port 8000
cd ..\apps\web
start npm run dev
```

---

## 使用教程

### 场景一：自然语言选模型

在「工作台」页面用自然语言描述需求：

> "帮我把这批用户评论分类，大概2000条，要求返回JSON"

系统自动识别：
- 任务类型：分类
- 复杂度：medium（2000 条）
- 推荐档位：balanced
- 推荐模型：Qwen2.5-7B 或 DeepSeek-V3
- 预估价格、延迟、能耗、碳排

### 场景二：模型对比试跑

在「模型试跑」页面输入 prompt，选择多个模型同时预览，横向对比输出质量、token 数、延迟、价格、能耗、碳排。

### 场景三：批量处理

在「批量下单」页面上传 CSV（每行一个任务），系统自动按任务类型路由到最优模型。完成后可下载结果 CSV 和内容凭证（C2PA）。

### 场景四：电力交易决策

1. **工作台**查看今日待办（日前申报截止、绿电补购、需求响应邀约）
2. **电价分析**查看 24 小时价格曲线，识别峰谷时段
3. **负荷调度**查看算电协同建议：
   - 10:00-14:00 光伏低谷（0.20-0.31 元）→ 全部训练满负荷
   - 18:00-20:00 尖峰（0.65-0.82 元）→ 仅保留刚性负荷
4. **交易策略**查看 96 点申报曲线和收益测算（月省约 ¥198 万）
5. **绿电合规**追踪消纳进度（当前 22.5%，目标 30%）
6. **需求响应**测算削峰收益（37MW×2h×2.7 元≈¥20 万/次）
7. **结算对账**查看盈亏归因（月净收益 ¥372.8 万）

### 场景五：飞书智能体问答

在「电力交易 → 飞书联动」页面：
- 点击智能体卡片直接提问
- 或在输入框自由提问，系统自动路由到对应专家
- 例如问"PUE 怎么优化"→ 自动路由到能效与液冷技术主管
- 例如问"绿电缺口怎么补"→ 自动路由到合规与ESG认证专员

### 场景六：接入云端模型

在「设置」页面输入 API Key（存储在本地，不上传），即可调用真实云端模型。支持 6 家服务商。

---

## 电力交易模块

### 数据基准

- 基于 2026 年 8 月广东电力现货市场模拟数据
- 100MW AI 数据中心负荷模型
- 日前均价 0.388 元/kWh，峰 0.823 元（18:00），谷 0.200 元（12:00）
- 政策依据：42 号令（可再生能源消纳权重）、688 号文（绿电直连）

### 9 个子模块

| 子模块 | API 端点 | 说明 |
|--------|----------|------|
| 交易工作台 | `/api/v1/electricity/workbench` | 待办、市场状态、告警、日报 |
| 市场总览 | `/api/v1/electricity/overview` | 八省电价、政策动态 |
| 电价分析 | `/api/v1/electricity/price` | 24h 曲线、7天走势、多省对比 |
| 负荷调度 | `/api/v1/electricity/load` | 负荷结构、优化曲线、调度建议 |
| 交易策略 | `/api/v1/electricity/strategy` | 购电结构、申报曲线、收益测算 |
| 中长期签约 | `/api/v1/electricity/contracts` | 合同管理、签约进度 |
| 绿电合规 | `/api/v1/electricity/green` | 消纳追踪、采购渠道、合规建议 |
| 需求响应 | `/api/v1/electricity/demand-response` | 容量、补偿标准、历史记录 |
| 结算对账 | `/api/v1/electricity/settlement` | 电费构成、盈亏归因、偏差分析 |

---

## AI 推理路由模块

### 模型目录

- **15 个本地模型**：Qwen2.5 系列（0.5B-72B）、DeepSeek-R1、Llama 3.1 等
- **20 个云端模型**：GPT-4o、Claude 3.5、DeepSeek-V3、Gemini 等
- 每个模型标注官方数据来源（定价页、技术报告、能耗基准论文）

### 任务分类器

Qwen2.5 小模型专用任务分类器（MVP 阶段用规则匹配）：
- 7 种任务类型：分类、抽取、摘要、生成、分析、代码、翻译
- 3 级复杂度：simple / medium / complex
- 自动推荐模型档位：economy / balanced / quality / enterprise

### 模拟推理

无需 GPU 和 Ollama，内置 `SimulatedInferenceProvider`：
- 根据模型档位模拟输出、token 数、延迟
- 用 prompt 的 MD5 哈希做种子，同输入同输出
- 延迟含 ±15% 随机波动

---

## 飞书智能体

7 个专业智能体覆盖数据中心电力全链路：

| 智能体 | 角色 | 专业领域 |
|--------|------|----------|
| 📋 政策研究与试点申报专员 | 政策雷达 | 42号令/688号文、试点申报、补贴 |
| 🌿 绿电资源开发经理 | 资源找矿人 | 绿电直连、PPA谈判、分布式光伏 |
| ❄️ 能效与液冷技术主管 | 技术总工 | PUE优化、液冷选型、制冷调度 |
| ⚡ 电力市场交易专员 | 交易操盘手 | 现货套利、中长期、需求响应 |
| 💼 资产证券化与融资经理 | 资本架构师 | 绿色债券、REITs、碳金融 |
| 🧠 算力调度与AI优化工程师 | 技术大脑 | 算电协同、弹性任务编排 |
| ✅ 合规与ESG认证专员 | 合规守门人 | 绿证核销、碳核算、ESG报告 |

- **双模式**：配置 `backend/.env`（群 chat_id + 7 个机器人 open_id）后为真实模式——后端经本机 lark-cli 在飞书群内 @对应 Aily 智能体并轮询话题线程取回真实回答（约 10-30 秒）；未配置或断网时自动回退内置话术的离线演示模式，页面显示当前模式
- 输入问题自动路由到对应专家（关键词匹配），离线模式每个智能体有 3+ 条基于真实数据的专业回复
- API：`POST /api/v1/electricity/feishu/ask`（响应含 `source=live/simulated`）、`GET /api/v1/electricity/feishu/status`

---

## 云 API 接入

支持 6 家云服务商，在「设置」页面配置：

| 服务商 | 环境变量 | 官网定价 |
|--------|----------|----------|
| OpenAI | `GREENFLEX_OPENAI_API_KEY` | https://openai.com/api/pricing/ |
| Anthropic | `GREENFLEX_ANTHROPIC_API_KEY` | https://www.anthropic.com/pricing |
| DeepSeek | `GREENFLEX_DEEPSEEK_API_KEY` | https://platform.deepseek.com/pricing |
| 阿里云百炼 | `GREENFLEX_ALIBABA_API_KEY` | https://help.aliyun.com/zh/model-studio/billing-for-model-studio |
| 火山引擎方舟 | `GREENFLEX_BYTEDANCE_API_KEY` | https://www.volcengine.com/docs/82379/1099320 |
| Google AI | `GREENFLEX_GOOGLE_API_KEY` | https://ai.google.dev/pricing |

也可通过 `.env` 文件配置（参考 `.env.example`）。

---

## 架构设计

```
GreenGrid/
├── backend/src/greenflex/
│   ├── api.py                  # FastAPI 入口（CORS/TrustedHost/安全中间件）
│   ├── routes.py               # API 路由（AI路由 + 电力交易 + 飞书智能体）
│   ├── container.py            # 依赖注入容器
│   ├── models.py               # SQLAlchemy 数据库模型
│   ├── electricity.py          # 电力市场数据与飞书智能体（~700行）
│   ├── task_classifier.py      # Qwen2.5 任务分类器
│   ├── simulated_provider.py   # 模拟推理 Provider
│   ├── cloud_provider.py       # 6家云 API Provider 骨架
│   ├── agent_integration.py    # 外部 Agent 接入
│   ├── runtime_settings.py     # API Key 运行时存储（脱敏）
│   ├── security.py             # 限流 + 请求体大小限制
│   ├── concierge/              # 智能管家（LLM function-calling）
│   │   ├── agent.py            # Agent 核心循环
│   │   ├── llm_client.py       # OpenAI兼容客户端（懒解析Key）
│   │   ├── tools.py            # 6个 function-calling 工具
│   │   ├── memory.py           # 对话记忆
│   │   └── router.py           # /api/v1/concierge/* 路由
│   └── services.py             # 核心业务逻辑
├── apps/web/src/
│   ├── pages/
│   │   ├── ElectricityPage.tsx # 电力交易（9个标签页 + 飞书联动）
│   │   ├── WorkspacePage.tsx   # AI推理工作台
│   │   ├── ChatPage.tsx        # 智能管家对话
│   │   ├── PreviewPage.tsx     # 模型试跑
│   │   ├── BatchOrderPage.tsx  # 批量下单
│   │   ├── CarbonSignalPage.tsx# 碳信号
│   │   ├── RLRouterPage.tsx    # RL 路由器（v2）
│   │   ├── CompliancePage.tsx  # AI Act 合规报告（v2）
│   │   ├── OrdersPage.tsx      # 订单列表
│   │   ├── OrderDetailPage.tsx # 订单详情/凭证
│   │   ├── PassportPage.tsx    # Token Passport
│   │   └── SettingsPage.tsx    # 设置
│   ├── api/
│   │   ├── client.ts           # OpenAPI 类型安全客户端
│   │   └── electricity.ts      # 电力交易 API 类型
│   └── styles.css              # 全局样式
└── docs/images/                # 文档截图
```

---

## API 文档

启动后端后访问 http://127.0.0.1:8000/docs 查看完整的交互式 API 文档（Swagger UI）。

### 主要端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/v1/models` | 模型目录（35个模型） |
| POST | `/api/v1/recommendations` | 模型推荐 |
| POST | `/api/v1/previews` | 模型试跑 |
| POST | `/api/v1/chat` | 直接对话 |
| POST | `/api/v1/orders` | 创建批量订单 |
| GET | `/api/v1/orders` | 订单列表 |
| POST | `/api/v1/concierge/chat` | 智能管家对话 |
| GET | `/api/v1/signals/regions` | 电网碳信号 |
| GET | `/api/v1/electricity/workbench` | 电力交易工作台 |
| GET | `/api/v1/electricity/price` | 电价数据 |
| GET | `/api/v1/electricity/load` | 负荷数据 |
| GET | `/api/v1/electricity/green` | 绿电合规 |
| POST | `/api/v1/electricity/feishu/ask` | 飞书智能体问答 |
| GET | `/api/v1/rl/status` `/rl/decisions`、POST `/rl/mode` `/rl/train` | RL 路由器（v2） |
| GET | `/api/v1/compliance/ai-act`（`/markdown`） | EU AI Act 合规报告（v2） |
| GET | `/api/v1/passports/{id}/c2pa` | 凭证 C2PA manifest（v2） |
| GET | `/health/live` `/health/ready` | 存活/就绪健康检查 |
| PUT | `/api/v1/settings/cloud-api` | 更新云 API Key（需管理员令牌） |

---

## 数据来源

### AI 模型数据
- **价格**：各厂商官方定价页面
- **能耗**：Watt Counts (arXiv 2607.26571, H100)、JouleBench (arXiv 2608.00008)
- **技术报告**：GPT-4 (arXiv:2303.08774)、DeepSeek-V3 (arXiv:2412.19437)、Qwen2.5 官方报告
- 每个模型记录均标注 `official_data_source` 字段

### 电力市场数据
- 基于 2026 年 8 月广东电力现货市场**模拟数据**，不构成投资建议
- 政策依据：42 号令、688 号文、34 号文
- 需求响应补偿：广东 2026 年度交易公告（削峰 2.7 元/kWh、填谷 0.298 元/kWh）

---

## 安全审查报告

### 审查时间
2026-08-16

### 审查范围
- 后端 Python 代码（FastAPI + SQLAlchemy）
- 前端 TypeScript/React 代码
- 配置文件与依赖
- API 端点鉴权与限流
- API Key 存储与传输

### 审查结论：整体安全，适合本地使用

### 已实施的安全措施

| 类别 | 措施 | 状态 |
|------|------|------|
| 密钥管理 | 无硬编码密钥，.env 已 gitignore | ✅ 通过 |
| 密钥展示 | API 只返回脱敏预览（sk-\*\*\*abcd） | ✅ 通过 |
| 密钥日志 | 日志不打印 API Key | ✅ 通过 |
| 网络绑定 | 后端默认绑定 127.0.0.1，不对外暴露 | ✅ 通过 |
| Host 校验 | TrustedHostMiddleware 限制为 localhost | ✅ 通过 |
| CORS | 仅允许配置的 web_origin | ✅ 通过 |
| 管理员鉴权 | 设置修改需 X-Admin-Token（hmac.compare_digest 常量时间比较） | ✅ 通过 |
| SQL 注入 | 全部使用 SQLAlchemy ORM，无原生 SQL 拼接 | ✅ 通过 |
| XSS | React 自动转义，无 dangerouslySetInnerHTML | ✅ 通过 |
| 命令注入 | subprocess 使用 create_subprocess_exec（无 shell=True） | ✅ 通过 |
| 限流 | 推理/对话/管家/飞书等端点 10-30 次/分钟 | ✅ 通过 |
| 请求体限制 | 各端点 8KB-6MB 限制，防大请求攻击 | ✅ 通过 |
| 依赖版本 | FastAPI 0.139 / SQLAlchemy 2.0 / Pydantic 2.13（均为最新稳定版） | ✅ 通过 |

### 本次审查修复

- 为 `/api/v1/electricity/feishu/ask` 添加限流（20次/分钟）和请求体限制（8KB）

### 已知限制（本地工具可接受）

1. **读端点无鉴权**：电力交易数据为模拟数据，GET 端点无需认证
2. **管理员令牌本地存储**：`artifact_dir/admin_token.txt` 明文存储，适合单机使用
3. **无 HTTPS**：绑定 localhost，本地通信不经过网络
4. **飞书消息内存存储**：重启后消息重置（MVP 设计）
5. **生产部署建议**：如需公网部署，需添加用户认证系统、HTTPS、数据库持久化、WAF

---

## 技术栈

| 层 | 技术 | 版本 |
|---|------|------|
| 后端 | Python + FastAPI | 3.13 / 0.139 |
| ORM | SQLAlchemy | 2.0 |
| 数据库 | SQLite（开发，WAL） | — |
| 前端 | React + TypeScript | 19.2 / 5.9 |
| 构建 | Vite | 8 |
| 图表 | Recharts | 3.9 |
| 数据请求 | TanStack Query + openapi-fetch | 5.10 / 0.15 |
| AI | OpenAI 兼容 API（function-calling） | — |
| 质量门禁 | ruff + mypy(strict) + pytest(覆盖率≥80%) + tsc + vitest | 后端 384 用例 / 前端 10 用例 |

---

## 开发与测试

```bash
# 后端测试
cd backend
set PYTHONPATH=src
.venv\Scripts\python.exe -m pytest tests/ -q

# 前端类型检查 + 构建
cd apps/web
npx tsc -b
npm run build

# 前端测试（一次性）
npx vitest run
```

---

## 常见问题

### Q: 不配置 API Key 能用吗？
A: 可以。内置模拟推理 Provider，无需任何 Key 即可体验全部功能。配置 Key 后可调用真实云端模型。

### Q: 需要安装 Ollama 或 GPU 吗？
A: 不需要。本地模型以模拟模式运行，根据模型档位生成占位输出和模拟延迟。

### Q: 电力数据是真实的吗？
A: 数据基于 2026 年 8 月广东电力现货市场**模拟**，政策依据和价格区间参考真实市场，但具体数字为仿真，不构成投资建议。

### Q: API Key 会上传到哪里？
A: 不上传。Key 仅存储在本地服务端内存和浏览器 sessionStorage 中，API 响应只返回脱敏预览。

### Q: 飞书智能体是真的 AI 吗？
A: 两种模式：配置飞书群与 7 个机器人 open_id（backend/.env）后为**真实模式**，问题经 lark-cli 发到飞书群并由 Aily 智能体在线程内真实回答；未配置/断网时回退为关键词规则回复的离线演示模式，保证答辩现场不依赖网络。

### Q: 如何部署到服务器？
A: 后端用 `uvicorn greenflex.api:app --host 0.0.0.0`，前端 `npm run build` 后用 nginx 托管静态文件并反代 /api。生产环境务必添加 HTTPS 和认证。

---

## 许可证

MIT License
