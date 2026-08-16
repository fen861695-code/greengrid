from __future__ import annotations

import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast

from pydantic import BaseModel
from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from greenflex.container import ServiceContainer
from greenflex import electricity
from greenflex.db import get_session
from greenflex.domain import DomainError, ModelTier
from greenflex.models import PassportRecord
from greenflex.runtime_settings import validate_api_key
from greenflex.schemas import (
    CarbonCalendarDay,
    CarbonCalendarHour,
    CarbonCalendarResponse,
    ChatRequest,
    ChatResponse,
    CloudApiProviderStatus,
    CloudApiSettingsResponse,
    CloudApiSettingsUpdate,
    CreateOrderRequest,
    GridRegionInfo,
    GridRegionResponse,
    ModelCatalogItem,
    OrderView,
    PassportView,
    PreviewRequest,
    PreviewResponse,
    QuoteRequest,
    QuoteResponse,
    RecommendationRequest,
    RecommendationResponse,
)
from greenflex.services import (
    cancel_order,
    chat,
    create_order,
    create_quotes,
    create_recommendation,
    get_order,
    get_passport,
    list_models,
    list_orders,
    order_view,
    parse_batch_upload,
    preview,
    purge_order_content,
    results_csv,
)
from greenflex.signals import GRID_REGIONS, SyntheticEnergySignalProvider

router = APIRouter(prefix="/api/v1")
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_container(request: Request) -> ServiceContainer:
    return cast(ServiceContainer, request.app.state.container)


ContainerDep = Annotated[ServiceContainer, Depends(get_container)]


def verify_admin_token(
    container: ContainerDep,
    x_admin_token: Annotated[str | None, Header(alias="X-Admin-Token")] = None,
) -> None:
    """Verify the admin token for settings write operations."""
    expected = container.admin_token
    if not expected:
        return  # No token configured (should not happen in normal operation)
    if not x_admin_token or not hmac.compare_digest(x_admin_token, expected):
        raise DomainError("admin_token_required", "需要管理员令牌才能修改设置。", 401)


@router.get("/models", response_model=list[ModelCatalogItem])
async def models(session: SessionDep, container: ContainerDep) -> list[ModelCatalogItem]:
    return await list_models(session, container)


@router.get("/signals/calendar", response_model=CarbonCalendarResponse)
async def signals_calendar(
    container: ContainerDep,
    days: Annotated[int, Query(ge=1, le=14)] = 7,
    region: Annotated[str | None, Query()] = None,
) -> CarbonCalendarResponse:
    provider = (
        SyntheticEnergySignalProvider(region=region)
        if region and region in GRID_REGIONS
        else container.signals
    )
    now = datetime.now(UTC).astimezone()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    result_days: list[CarbonCalendarDay] = []
    for day_offset in range(days):
        day_start = today + timedelta(days=day_offset)
        hours: list[CarbonCalendarHour] = []
        for hour in range(24):
            instant = day_start + timedelta(hours=hour)
            signal = provider.signal_at(instant)
            hours.append(
                CarbonCalendarHour(
                    hour=hour,
                    carbon_g_per_kwh=signal.carbon_g_per_kwh,
                    price_micro_rmb_per_kwh=signal.price_micro_rmb_per_kwh,
                    renewable_share_bps=signal.renewable_share_bps,
                )
            )
        result_days.append(CarbonCalendarDay(date=day_start.strftime("%Y-%m-%d"), hours=hours))
    return CarbonCalendarResponse(
        region=provider.region.code,
        signal_version=provider.version,
        days=result_days,
    )


@router.get("/signals/regions", response_model=GridRegionResponse)
async def signals_regions(container: ContainerDep) -> GridRegionResponse:
    return GridRegionResponse(
        current=container.signals.region.code,
        regions=[
            GridRegionInfo(
                code=r.code,
                name_zh=r.name_zh,
                carbon_g_per_kwh=r.carbon_g_per_kwh,
                renewable_share_bps=r.renewable_share_bps,
            )
            for r in SyntheticEnergySignalProvider.available_regions()
        ],
    )


@router.post("/previews", response_model=PreviewResponse)
async def previews(
    payload: PreviewRequest,
    session: SessionDep,
    container: ContainerDep,
) -> PreviewResponse:
    return await preview(session, container, payload)


@router.post("/recommendations", response_model=RecommendationResponse)
async def recommendations(
    payload: RecommendationRequest,
    session: SessionDep,
    container: ContainerDep,
) -> RecommendationResponse:
    return await create_recommendation(session, container, payload)


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(
    payload: ChatRequest,
    session: SessionDep,
    container: ContainerDep,
) -> ChatResponse:
    return await chat(session, container, payload)


@router.get("/settings/cloud-api", response_model=CloudApiSettingsResponse)
async def get_cloud_api_settings(container: ContainerDep) -> CloudApiSettingsResponse:
    store = container.runtime_settings
    if store is None:
        return CloudApiSettingsResponse(providers=[], timeout_seconds=120)
    providers = [CloudApiProviderStatus(**p) for p in store.provider_status()]
    return CloudApiSettingsResponse(
        providers=providers,
        timeout_seconds=store.get_timeout(),
    )


@router.get("/settings/admin-token-status")
async def admin_token_status(
    container: ContainerDep,
    x_admin_token: Annotated[str | None, Header(alias="X-Admin-Token")] = None,
) -> dict[str, bool]:
    """Check whether the provided admin token is valid."""
    expected = container.admin_token
    if not expected:
        return {"valid": True}
    return {"valid": bool(x_admin_token and hmac.compare_digest(x_admin_token, expected))}


@router.put("/settings/cloud-api", response_model=CloudApiSettingsResponse)
async def update_cloud_api_settings(
    payload: CloudApiSettingsUpdate,
    container: ContainerDep,
    _: Annotated[None, Depends(verify_admin_token)],
) -> CloudApiSettingsResponse:
    store = container.runtime_settings
    if store is None:
        return CloudApiSettingsResponse(providers=[], timeout_seconds=120)

    # Validate API key formats before saving
    key_fields = (
        "openai_api_key",
        "anthropic_api_key",
        "deepseek_api_key",
        "alibaba_api_key",
        "bytedance_api_key",
        "google_api_key",
    )
    for field_name in key_fields:
        val = getattr(payload, field_name, None)
        if val and val.strip() and not validate_api_key(val):
            raise DomainError(
                "invalid_api_key",
                f"API Key 格式无效（字段 {field_name}），应为 8-256 位字母、数字、连字符或下划线。",
                422,
            )

    updates: dict[str, str | None] = {}
    for field_name in (
        *key_fields,
        "openai_base_url",
        "anthropic_base_url",
        "deepseek_base_url",
        "alibaba_base_url",
        "bytedance_base_url",
        "google_base_url",
    ):
        val = getattr(payload, field_name, None)
        if val is not None:
            updates[field_name] = val.strip() if isinstance(val, str) else val
    if payload.timeout_seconds is not None:
        updates["cloud_api_timeout_seconds"] = str(payload.timeout_seconds)
    if updates:
        store.update(updates)
    providers = [CloudApiProviderStatus(**p) for p in store.provider_status()]
    return CloudApiSettingsResponse(
        providers=providers,
        timeout_seconds=store.get_timeout(),
    )


@router.post("/quotes", response_model=QuoteResponse)
async def quotes(
    payload: QuoteRequest,
    session: SessionDep,
    container: ContainerDep,
) -> QuoteResponse:
    return QuoteResponse(options=await create_quotes(session, container, payload))


@router.post("/quotes/upload", response_model=QuoteResponse)
async def upload_quote(
    session: SessionDep,
    container: ContainerDep,
    file: Annotated[UploadFile, File()],
    model_id: Annotated[str | None, Form()] = None,
    tier: Annotated[ModelTier | None, Form()] = None,
    deadline: Annotated[datetime | None, Form()] = None,
) -> QuoteResponse:
    content = await file.read(5 * 1024 * 1024 + 1)
    items = parse_batch_upload(file.filename or "upload", content)
    request = QuoteRequest(items=items, model_id=model_id, tier=tier, deadline=deadline)
    return QuoteResponse(options=await create_quotes(session, container, request))


@router.post("/orders", response_model=OrderView)
async def orders_create(payload: CreateOrderRequest, session: SessionDep) -> OrderView:
    return await create_order(session, payload.quote_id)


@router.get("/orders", response_model=list[OrderView])
async def orders_list(session: SessionDep) -> list[OrderView]:
    return await list_orders(session)


@router.get("/orders/{order_id}", response_model=OrderView)
async def orders_get(order_id: str, session: SessionDep) -> OrderView:
    return order_view(await get_order(session, order_id), include_items=True)


@router.post("/orders/{order_id}/cancel", response_model=OrderView)
async def orders_cancel(order_id: str, session: SessionDep) -> OrderView:
    return await cancel_order(session, order_id)


@router.delete("/orders/{order_id}/content", response_model=OrderView)
async def orders_purge(order_id: str, session: SessionDep) -> OrderView:
    return await purge_order_content(session, order_id)


@router.get("/orders/{order_id}/results")
async def orders_results(order_id: str, session: SessionDep) -> Response:
    content = await results_csv(session, order_id)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="greenflex-{order_id}.csv"'},
    )


@router.get("/passports/{passport_id}", response_model=PassportView)
async def passports_get(passport_id: str, session: SessionDep) -> PassportView:
    return await get_passport(session, passport_id)


@router.get("/orders/{order_id}/passport", response_model=PassportView)
async def passport_by_order(order_id: str, session: SessionDep) -> PassportView:
    record = await session.scalar(select(PassportRecord).where(PassportRecord.order_id == order_id))
    if record is None:
        return await get_passport(session, "missing")
    return await get_passport(session, record.id)


# ---------------------------------------------------------------------------
# Electricity market & trading routes (ported from suan-diantong)
# ---------------------------------------------------------------------------

@router.get("/electricity/overview")
async def electricity_overview() -> dict:
    return {
        "overview": electricity.MARKET_OVERVIEW,
        "provinces": electricity.PROVINCES,
        "policies": electricity.POLICIES,
    }


@router.get("/electricity/price")
async def electricity_price() -> dict:
    return {
        "daily": electricity.PRICE_DAILY,
        "weekly": electricity.PRICE_WEEKLY,
        "province_compare": electricity.PRICE_PROVINCE_COMPARE,
        "stats": electricity.PRICE_STATS,
    }


@router.get("/electricity/load")
async def electricity_load() -> dict:
    return {
        "structure": electricity.LOAD_STRUCTURE,
        "curves": electricity.LOAD_CURVES,
        "capacity": electricity.LOAD_CAPACITY,
        "schedule": electricity.LOAD_SCHEDULE,
    }


@router.get("/electricity/strategy")
async def electricity_strategy() -> dict:
    return {
        "mix": electricity.STRATEGY_MIX,
        "bidding": electricity.STRATEGY_BIDDING,
        "revenue": electricity.STRATEGY_REVENUE,
    }


@router.get("/electricity/contracts")
async def electricity_contracts() -> dict:
    return {
        "contracts": electricity.CONTRACTS,
        "progress": electricity.CONTRACT_PROGRESS,
        "trend": electricity.CONTRACT_TREND,
    }


@router.get("/electricity/green")
async def electricity_green() -> dict:
    return {
        "compliance": electricity.GREEN_COMPLIANCE,
        "channels": electricity.GREEN_CHANNELS,
        "holdings": electricity.GREEN_HOLDINGS,
        "advice": electricity.GREEN_ADVICE,
    }


@router.get("/electricity/demand-response")
async def electricity_demand_response() -> dict:
    return {
        "capability": electricity.DR_CAPABILITY,
        "provinces": electricity.DR_PROVINCES,
        "history": electricity.DR_HISTORY,
    }


@router.get("/electricity/settlement")
async def electricity_settlement() -> dict:
    return {
        "summary": electricity.SETTLEMENT_SUMMARY,
        "composition": electricity.SETTLEMENT_COMPOSITION,
        "daily": electricity.SETTLEMENT_DAILY,
        "detail": electricity.SETTLEMENT_DETAIL,
        "deviation": electricity.SETTLEMENT_DEVIATION,
        "pnl": electricity.SETTLEMENT_PNL,
        "net_benefit": electricity.SETTLEMENT_NET_BENEFIT,
    }


@router.get("/electricity/workbench")
async def electricity_workbench() -> dict:
    return {
        "tasks": electricity.WORKBENCH_TASKS,
        "market_status": electricity.WORKBENCH_MARKET_STATUS,
        "alerts": electricity.WORKBENCH_ALERTS,
        "deviation": electricity.WORKBENCH_DEVIATION,
        "summary": electricity.WORKBENCH_SUMMARY,
        "declaration_status": electricity.WORKBENCH_DECLARATION_STATUS,
        "daily_report": electricity.WORKBENCH_DAILY_REPORT,
        "logs": electricity.WORKBENCH_LOGS,
    }


@router.get("/electricity/feishu/agents")
async def feishu_agents() -> dict:
    return {"agents": electricity.FEISHU_AGENTS}


@router.get("/electricity/feishu/messages")
async def feishu_messages() -> dict:
    return {"messages": electricity.feishu_get_messages()}


class _FeishuAskRequest(BaseModel):
    question: str
    agent_key: str | None = None


@router.post("/electricity/feishu/ask")
async def feishu_ask(req: _FeishuAskRequest) -> dict:
    question = req.question.strip()
    if not question:
        return {"reply": "请输入您的问题。", "messages": []}
    # Determine agent: explicit @mention or auto-route by keywords
    agent_key = req.agent_key
    if not agent_key:
        agent_key = _route_question(question)
    agent = next((a for a in electricity.FEISHU_AGENTS if a["key"] == agent_key), electricity.FEISHU_AGENTS[3])
    # Save user message
    electricity.feishu_send_message("我", question, sender_type="user")
    # Generate and save agent reply
    reply = electricity.feishu_agent_reply(agent_key, question)
    electricity.feishu_send_message(agent["name"], reply, sender_type="agent", agent_key=agent_key)
    return {
        "agent": agent,
        "reply": reply,
        "messages": electricity.feishu_get_messages(),
    }


def _route_question(question: str) -> str:
    """Auto-route a question to the right agent based on keyword scoring."""
    routes = [
        ("policy", ["政策", "42号", "688", "补贴", "试点", "法规", "奖励", "红头文件"]),
        ("green", ["绿电", "绿证", "光伏", "ppa", "直连", "新能源", "风电", "分布式", "自发自用", "采购", "补购", "渠道"]),
        ("efficiency", ["pue", "液冷", "制冷", "节能", "能效", "空调", "温度", "高温", "冷板", "浸没", "散热"]),
        ("trading", ["电价", "日前", "现货", "套利", "合约", "峰谷", "价格", "行情", "申报策略", "购电", "长协", "竞价", "96点", "曲线", "比例", "结构"]),
        ("finance", ["融资", "债券", "reits", "贷款", "碳交易", "ccer", "证券", "碳资产", "碳市场"]),
        ("compute", ["负荷", "训练", "调度", "算力", "弹性", "削峰", "需求响应", "ai预测", "集群", "迁移", "压减", "任务编排", "新增", "扩容", "上线"]),
        ("compliance", ["合规", "消纳", "esg", "核销", "碳足迹", "核算", "缺口", "披露"]),
    ]
    q = question.lower()
    scores: dict[str, int] = {}
    for key, keywords in routes:
        score = 0
        for kw in keywords:
            if kw in question or kw in q:
                score += 2 if len(kw) >= 3 else 1
        if score:
            scores[key] = score
    if scores:
        return max(scores, key=scores.get)
    return "trading"
