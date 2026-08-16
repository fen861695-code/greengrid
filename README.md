# GreenGrid 绿色算力电力协同平台

> **AI 推理路由 + 电力交易决策** 一体化平台。帮你在 **成本、速度、质量、碳排放、电价** 之间找到最优解。
> 内置 35 个 AI 模型（15 本地 + 20 云端）+ 8 大电力交易模块，开箱即用，无需 GPU、无需安装 Ollama、无需 API Key。

[English](./README.en.md) | 中文

---

## 这是什么

GreenGrid 融合了两个系统：

1. **GreenFlex 绿色推理路由** — 根据任务类型、预算、延迟和碳信号，自动推荐最优 AI 模型（本地/云端），支持批量下单、成本对比、碳排追踪。
2. **电算通电力交易** — 面向 AI 数据中心的电力现货市场决策系统，覆盖行情监控、电价分析、负荷调度、交易策略、绿电合规、需求响应、结算对账全流程。

两者结合形成闭环：**电价低时多跑训练任务，电价高时压减弹性负荷；选模型时看碳排，用电时看绿电比例。**

## 核心功能

### AI 推理路由
- 智能管家对话（自然语言描述需求，自动推荐模型）
- 模型试跑（单模型预览，对比价格/延迟/能耗/碳排）
- 批量下单（CSV/JSON 批量任务，自动路由最优模型）
- 35 个模型目录（15 本地开源 + 20 云端，含官方数据来源标注）
- 6 家云 API 预留接口（OpenAI/Anthropic/DeepSeek/阿里/字节/Google）
- 内容凭证（C2PA）+ 数据溯源

### 电力交易决策
- **交易工作台** — 待办任务、实时市场状态、告警、偏差监控、交易日报
- **市场总览** — 八省现货价格对比、新能源占比、政策动态（42号令/688号文）
- **电价分析** — 24小时日前/实时曲线、峰谷价差、7天走势、多省对比
- **负荷与算力调度** — 100MW 数据中心负荷模型、刚性/弹性构成、算电协同优化曲线
- **交易策略** — 购电结构、96点申报曲线、峰谷套利收益测算
- **中长期签约** — 合同管理、签约进度、策略建议
- **绿电合规** — 消纳权重追踪（30%目标）、绿电/绿证采购渠道、合规建议
- **需求响应** — 削峰/填谷收益测算、各省市补偿标准、历史响应记录
- **结算对账** — 电费构成、日清分、盈亏归因、偏差分析

### 绿色信号
- 全国七大电网碳强度实时监控
- 分时碳信号日历（24小时×31天热力图）
- 区域间碳排差异对比

## 快速开始

### 环境要求
- Python 3.11+
- Node.js 18+

### 启动后端

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac
pip install -e ".[dev]"
$env:PYTHONPATH="src"  # Windows
# export PYTHONPATH=src  # Linux/Mac
uvicorn greenflex.api:app --reload --port 8000
```

### 启动前端

```bash
cd apps/web
npm install
npm run dev
```

打开 http://127.0.0.1:5173

### 一键启动（Windows）

```bat
cd backend && start uvicorn greenflex.api:app --reload --port 8000
cd apps\web && start npm run dev
```

## 使用教程

### 场景一：自然语言选模型

在「智能管家」页面输入：
> "帮我把这批用户评论分类，大概2000条，要求返回JSON"

系统自动识别任务类型（分类）、复杂度（medium）、推荐档位（balanced），并给出模型推荐、预估价格和能耗。

### 场景二：模型对比试跑

在「模型试跑」页面输入一段 prompt，选择多个模型同时预览，对比：
- 输出质量与 token 数
- 延迟（ms）
- 价格（元/千 token）
- 能耗（J/千 token）
- 碳排（g CO₂/千 token）

### 场景三：批量处理

在「批量下单」页面上传 CSV（每行一个任务），系统自动按任务类型路由到最优模型，完成后可下载结果 CSV 和内容凭证。

### 场景四：电力交易决策

在「电力交易」页面：
1. **工作台**查看今日待办（日前申报截止、绿电补购、需求响应邀约）
2. **电价分析**查看 24 小时价格曲线，识别峰谷时段
3. **负荷调度**查看算电协同优化建议（光伏低谷满负荷训练、尖峰压减至刚性）
4. **交易策略**查看 96 点申报曲线和收益测算（月省约 198 万元）
5. **绿电合规**追踪消纳进度（当前 22.5%，目标 30%）
6. **需求响应**测算削峰收益（37MW×2h×2.7元≈20万元/次）
7. **结算对账**查看盈亏归因（月净收益 372.8 万元）

### 场景五：云 API 接入

在「设置」页面输入你的 API Key（存储在本地，不上传），即可调用真实云端模型。支持 6 家服务商。

## 架构设计

```
GreenGrid/
├── backend/src/greenflex/
│   ├── api.py                 # FastAPI 入口
│   ├── routes.py              # API 路由（含电力交易 /electricity/*）
│   ├── container.py           # 依赖注入容器
│   ├── models.py              # 数据库模型
│   ├── electricity.py         # 电力市场数据（电价/负荷/绿电/需求响应/结算）
│   ├── task_classifier.py     # Qwen2.5 任务分类器
│   ├── simulated_provider.py  # 模拟推理 Provider
│   ├── cloud_provider.py      # 云 API Provider 骨架
│   ├── agent_integration.py   # 外部 Agent 接入
│   ├── concierge/             # 智能管家（LLM function-calling）
│   └── services.py            # 核心业务逻辑
└── apps/web/src/
    ├── pages/
    │   ├── ElectricityPage.tsx  # 电力交易（8 个标签页）
    │   ├── ChatPage.tsx         # 智能管家对话
    │   ├── PreviewPage.tsx      # 模型试跑
    │   ├── BatchOrderPage.tsx   # 批量下单
    │   ├── CarbonSignalPage.tsx # 碳信号
    │   └── ...
    └── api/
        ├── client.ts            # OpenAPI 类型安全客户端
        └── electricity.ts       # 电力交易 API 类型
```

## 数据来源与可信度

### AI 模型数据
- **价格**：各厂商官方定价页面（OpenAI/Anthropic/DeepSeek/阿里云百炼/火山引擎/Google AI）
- **能耗**：Watt Counts (arXiv 2607.26571, H100)、JouleBench (arXiv 2608.00008)
- **技术报告**：GPT-4 (arXiv:2303.08774)、DeepSeek-V3 (arXiv:2412.19437)、Qwen2.5 官方报告
- 每个模型记录均标注 `official_data_source` 字段

### 电力市场数据
- 基于 2026 年 8 月广东电力现货市场模拟数据
- 政策依据：42 号令（可再生能源消纳权重）、688 号文（绿电直连）、34 号文
- 需求响应补偿标准：广东 2026 年度交易公告（削峰 2.7 元/kWh、填谷 0.298 元/kWh）
- 负荷模型：100MW AI 数据中心（刚性 45MW + 弹性 30MW + 批处理 10MW + 制冷 12MW + 辅助 3MW）

> 注意：电力数据为仿真模拟，不构成投资建议。

## 安全说明

- API Key 仅存储在本地浏览器 sessionStorage 和服务端内存中，不上传任何第三方
- 后端默认绑定 127.0.0.1，不对外暴露
- .env 文件已 gitignore，不会提交到仓库
- 智能管家接口有 20 次/分钟限流和 32KB 请求体限制
- 日志不打印 API Key

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| 前端 | React 19, TypeScript, Vite, Recharts, TanStack Query |
| AI | OpenAI 兼容 API（DeepSeek 优先），function-calling |
| 图表 | Recharts（前端）|
| 测试 | pytest（后端 238+ 用例），vitest（前端）|

## 开发与测试

```bash
# 后端测试
cd backend
$env:PYTHONPATH="src"
.venv\Scripts\python.exe -m pytest tests/ -q

# 前端测试
cd apps/web
npx tsc --noEmit
npm run test
```

## 许可证

MIT License
