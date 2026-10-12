from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from greenflex import (
    autopilot,
    capability_profile,
    carbon_billing,
    domestic_tariff,
    dr_workflow,
    electricity,
    energy_review,
    forecasting,
    green_cert_ledger,
    mengxi_public,
    microgrid_balance,
    public_data,
    rolling_dispatch,
    safety_boundary,
    settlement_review,
    spot_report,
    storage_strategy,
)
from greenflex.ai_act_compliance import (
    GreenFlexComplianceInfo,
    generate_compliance_report,
)
from greenflex.c2pa import TokenPassportC2PA
from greenflex.config import get_settings
from greenflex.container import ServiceContainer
from greenflex.data_import import TEMPLATES, parse_csv
from greenflex.data_sources import DOMAIN_KEYS, registry
from greenflex.db import get_session
from greenflex.domain import DomainError, ModelTier
from greenflex.feishu_live import FeishuLiveBridge
from greenflex.models import ModelRecord, PassportRecord
from greenflex.rl_router import RLMode, RLRouter
from greenflex.runtime_settings import validate_api_key
from greenflex.scheduler import run_day_ahead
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
from greenflex.workload_model import assess_portfolio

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
async def electricity_overview() -> dict[str, Any]:
    return {
        "overview": electricity.MARKET_OVERVIEW,
        "provinces": electricity.PROVINCES,
        "policies": electricity.POLICIES,
    }


@router.get("/electricity/price")
async def electricity_price() -> dict[str, Any]:
    return {
        "daily": electricity.PRICE_DAILY,
        "weekly": electricity.PRICE_WEEKLY,
        "province_compare": electricity.PRICE_PROVINCE_COMPARE,
        "stats": electricity.PRICE_STATS,
    }


@router.get("/electricity/load")
async def electricity_load() -> dict[str, Any]:
    return {
        "structure": electricity.LOAD_STRUCTURE,
        "curves": electricity.LOAD_CURVES,
        "capacity": electricity.LOAD_CAPACITY,
        "schedule": electricity.LOAD_SCHEDULE,
    }


@router.get("/electricity/strategy")
async def electricity_strategy() -> dict[str, Any]:
    return {
        "mix": electricity.STRATEGY_MIX,
        "bidding": electricity.STRATEGY_BIDDING,
        "revenue": electricity.STRATEGY_REVENUE,
    }


@router.get("/electricity/contracts")
async def electricity_contracts() -> dict[str, Any]:
    return {
        "contracts": electricity.CONTRACTS,
        "progress": electricity.CONTRACT_PROGRESS,
        "trend": electricity.CONTRACT_TREND,
    }


@router.get("/electricity/green")
async def electricity_green() -> dict[str, Any]:
    return {
        "compliance": electricity.GREEN_COMPLIANCE,
        "channels": electricity.GREEN_CHANNELS,
        "holdings": electricity.GREEN_HOLDINGS,
        "advice": electricity.GREEN_ADVICE,
    }


@router.get("/electricity/demand-response")
async def electricity_demand_response() -> dict[str, Any]:
    return {
        "capability": electricity.DR_CAPABILITY,
        "provinces": electricity.DR_PROVINCES,
        "history": electricity.DR_HISTORY,
    }


@router.get("/electricity/settlement")
async def electricity_settlement() -> dict[str, Any]:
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
async def electricity_workbench() -> dict[str, Any]:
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
async def feishu_agents() -> dict[str, Any]:
    return {"agents": electricity.FEISHU_AGENTS}


@router.get("/electricity/feishu/status")
async def feishu_status() -> dict[str, Any]:
    """Report whether the panel is backed by real Aily agents or simulation."""
    return FeishuLiveBridge().status()


@router.get("/electricity/feishu/messages")
async def feishu_messages() -> dict[str, Any]:
    return {"messages": electricity.feishu_get_messages()}


class _FeishuAskRequest(BaseModel):
    question: str
    agent_key: str | None = None


@router.post("/electricity/feishu/ask")
async def feishu_ask(req: _FeishuAskRequest) -> dict[str, Any]:
    question = req.question.strip()
    if not question:
        return {"reply": "请输入您的问题。", "messages": [], "source": "simulated"}
    # Determine agent: explicit @mention or auto-route by keywords
    agent_key = req.agent_key
    if not agent_key:
        agent_key = _route_question(question)
    agent = next(
        (a for a in electricity.FEISHU_AGENTS if a["key"] == agent_key),
        electricity.FEISHU_AGENTS[3],
    )
    # Save user message
    electricity.feishu_send_message("我", question, sender_type="user")
    # Prefer the real Aily agent via the lark-cli group-thread bridge;
    # any failure falls back to offline keyword replies.
    source = "simulated"
    latency_ms: int | None = None
    bridge = FeishuLiveBridge()
    live = await asyncio.to_thread(bridge.ask, agent["key"], agent["name"], question)
    if live is not None:
        reply = live.reply
        source = "live"
        latency_ms = live.latency_ms
    else:
        reply = electricity.feishu_agent_reply(agent_key, question)
    electricity.feishu_send_message(agent["name"], reply, sender_type="agent", agent_key=agent_key)
    return {
        "agent": agent,
        "reply": reply,
        "source": source,
        "latency_ms": latency_ms,
        "messages": electricity.feishu_get_messages(),
    }


# ---- Global Feishu actions: push to group / approval / task / doc / base ---
# Every action renders a structured interactive card into the real Feishu group
# when the live bridge is configured; otherwise it is recorded in the local
# in-memory stream and returned as a simulated receipt (demos never break).

_FEISHU_ACTION_META: dict[str, tuple[str, str, str]] = {
    # kind: (中文动作名, 卡片头颜色, 图标)
    "group": ("群推送", "blue", "[推]"),
    "approval": ("发起审批", "red", "[审]"),
    "task": ("创建飞书任务", "turquoise", "[务]"),
    "doc": ("生成飞书文档", "green", "[档]"),
    "base": ("写入多维表台账", "purple", "[账]"),
}


class _FeishuPushRequest(BaseModel):
    text: str


class _FeishuActionRequest(BaseModel):
    kind: str
    title: str
    summary: str = ""
    fields: list[list[str]] = []
    due_ms: int | None = None
    source_page: str = ""


def _build_action_card(
    kind: str, title: str, summary: str, fields: list[list[str]]
) -> dict[str, Any]:
    """Build a classic-schema Feishu interactive card for a system action."""
    meta = _FEISHU_ACTION_META[kind]
    elements: list[dict[str, Any]] = []
    if summary.strip():
        elements.append(
            {"tag": "div", "text": {"tag": "lark_md", "content": summary.strip()[:1200]}}
        )
    pair_lines = [f"**{str(k)[:40]}**: {str(v)[:120]}" for k, v in fields[:12] if str(k).strip()]
    if pair_lines:
        if elements:
            elements.append({"tag": "hr"})
        elements.append(
            {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(pair_lines)}}
        )
    elements.append({"tag": "hr"})
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    elements.append(
        {
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": f"GreenGrid 算电协同平台 · {meta[0]} · {stamp}",
                }
            ],
        }
    )
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": meta[1],
            "title": {"tag": "plain_text", "content": f"{meta[2]} {title[:60]}"},
        },
        "elements": elements,
    }


@router.post("/electricity/feishu/push")
async def feishu_push(req: _FeishuPushRequest) -> dict[str, Any]:
    """Push a plain-text message to the Feishu group (simulated fallback)."""
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="text 不能为空")
    bridge = FeishuLiveBridge()
    message_id = await asyncio.to_thread(bridge.push_text, text[:2000])
    mode = "live" if message_id else "simulated"
    recorded = electricity.feishu_send_message("GreenGrid", text[:2000], sender_type="system")
    return {
        "delivered": bool(message_id),
        "mode": mode,
        "message_id": message_id,
        "recorded": recorded,
    }


def _fields_to_text(fields: list[list[str]]) -> str:
    return "\n".join(f"- {str(k)[:40]}: {str(v)[:200]}" for k, v in fields if str(k).strip())


@router.post("/electricity/feishu/action")
async def feishu_action(req: _FeishuActionRequest) -> dict[str, Any]:
    """Render a result as a Feishu card AND really create task/doc/ledger when asked.

    - group/approval: interactive card pushed to the group (approval instance
      needs a pre-defined approval code in the admin console, so it stays a card).
    - task/doc/base: a REAL Feishu task / cloud document / bitable row is created,
      then a card with the object link is pushed. Everything degrades to a local
      recorded message when the live bridge is not configured.
    """
    kind = req.kind.strip()
    if kind not in _FEISHU_ACTION_META:
        raise HTTPException(status_code=422, detail=f"不支持的飞书动作类型: {kind}")
    label = _FEISHU_ACTION_META[kind][0]
    title = req.title.strip() or label
    fields = list(req.fields)
    bridge = FeishuLiveBridge()
    created: dict[str, Any] | None = None
    body_text = "\n".join(x for x in [req.summary.strip(), _fields_to_text(fields)] if x)
    if kind == "task":
        created = await asyncio.to_thread(bridge.create_task, title, body_text, req.due_ms)
    elif kind == "doc":
        md = f"# {title}\n\n{req.summary.strip()}\n\n"
        if fields:
            md += "\n".join(f"- **{k}**: {v}" for k, v in fields if str(k).strip())
        created = await asyncio.to_thread(bridge.create_markdown_doc, title, md)
    elif kind == "base":
        created = await asyncio.to_thread(
            bridge.add_ledger_record, label, title, body_text, req.source_page
        )
    if created and created.get("url"):
        fields = [*fields, ["飞书链接", created["url"]]]
    card = _build_action_card(kind, title, req.summary, fields)
    message_id = await asyncio.to_thread(bridge.push_card, card)
    live = bool(message_id or created)
    mode = "live" if live else "simulated"
    flat = f"{label}: {title}"
    if req.summary.strip():
        flat += f"\n{req.summary.strip()[:500]}"
    recorded = electricity.feishu_send_message("GreenGrid", flat, sender_type="system")
    if mode == "live":
        if created:
            note = f"已在飞书真实创建{label}并推送卡片到群"
        else:
            note = "已推送到真实飞书群"
    else:
        note = (
            "当前未接通真实飞书(离线演示), 已记录到本地消息流; 配置 lark-cli 登录态后自动创建/推群"
        )
    return {
        "delivered": live,
        "mode": mode,
        "kind": kind,
        "action_label": label,
        "message_id": message_id,
        "created": created,
        "recorded": recorded,
        "note": note,
    }


class _FeishuTaskRequest(BaseModel):
    title: str
    description: str = ""
    due_ms: int | None = None


class _FeishuDocRequest(BaseModel):
    title: str
    markdown: str = ""


class _FeishuLedgerRequest(BaseModel):
    action: str
    title: str
    summary: str = ""
    source_page: str = ""


class _FeishuEventRequest(BaseModel):
    title: str
    start_ms: int
    end_ms: int | None = None
    description: str = ""


class _FeishuRelayRequest(BaseModel):
    question: str
    agent_keys: list[str] | None = None


@router.post("/electricity/feishu/create-task")
async def feishu_create_task(req: _FeishuTaskRequest) -> dict[str, Any]:
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")
    bridge = FeishuLiveBridge()
    created = await asyncio.to_thread(bridge.create_task, title, req.description, req.due_ms)
    return {"mode": "live" if created else "simulated", "created": created}


@router.post("/electricity/feishu/create-doc")
async def feishu_create_doc(req: _FeishuDocRequest) -> dict[str, Any]:
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")
    md = req.markdown.strip() or f"# {title}\n\n（由 GreenGrid 生成，请补充内容）"
    bridge = FeishuLiveBridge()
    created = await asyncio.to_thread(bridge.create_markdown_doc, title, md)
    return {"mode": "live" if created else "simulated", "created": created}


@router.post("/electricity/feishu/ledger")
async def feishu_ledger(req: _FeishuLedgerRequest) -> dict[str, Any]:
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")
    bridge = FeishuLiveBridge()
    created = await asyncio.to_thread(
        bridge.add_ledger_record,
        req.action.strip() or "协同记录",
        title,
        req.summary,
        req.source_page,
    )
    return {"mode": "live" if created else "simulated", "created": created}


@router.post("/electricity/feishu/calendar-event")
async def feishu_calendar_event(req: _FeishuEventRequest) -> dict[str, Any]:
    title = req.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="title 不能为空")
    if req.start_ms <= 0:
        raise HTTPException(status_code=422, detail="start_ms 非法")
    bridge = FeishuLiveBridge()
    created = await asyncio.to_thread(
        bridge.create_calendar_event,
        title,
        req.start_ms,
        req.end_ms,
        req.description,
    )
    return {"mode": "live" if created else "simulated", "created": created}


@router.get("/electricity/feishu/group-messages")
async def feishu_group_messages(limit: int = 15) -> dict[str, Any]:
    """Pull the latest REAL messages from the configured Feishu group."""
    bridge = FeishuLiveBridge()
    msgs = await asyncio.to_thread(bridge.list_chat_messages, limit)
    return {"mode": "live" if msgs else "simulated", "messages": msgs}


@router.post("/electricity/feishu/relay")
async def feishu_relay(req: _FeishuRelayRequest) -> dict[str, Any]:
    """Multi-agent huddle: ask up to 3 experts in turn and compile one report."""
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="question 不能为空")
    keys = req.agent_keys or []
    valid = {a["key"]: a for a in electricity.FEISHU_AGENTS}
    keys = [k for k in keys if k in valid][:3]
    if not keys:
        primary = _route_question(question)
        keys = [k for k in dict.fromkeys([primary, "compliance"]) if k in valid][:3]
    bridge = FeishuLiveBridge()
    rounds: list[dict[str, Any]] = []
    sources: set[str] = set()
    for key in keys:
        agent = valid[key]
        live = await asyncio.to_thread(bridge.ask, key, agent["name"], question)
        if live is not None:
            reply, src = live.reply, "live"
            sources.add("live")
        else:
            reply, src = electricity.feishu_agent_reply(key, question), "simulated"
            sources.add("simulated")
        electricity.feishu_send_message(agent["name"], reply, sender_type="agent", agent_key=key)
        rounds.append({"agent": agent, "reply": reply, "source": src})
    # Compile a huddle card and push it to the group
    elements: list[dict[str, Any]] = [
        {"tag": "div", "text": {"tag": "lark_md", "content": f"**会商议题**: {question[:300]}"}},
        {"tag": "hr"},
    ]
    for r in rounds:
        elements.append(
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**{r['agent']['icon']} {r['agent']['name']}**: {r['reply'][:800]}",
                },
            }
        )
    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "indigo",
            "title": {"tag": "plain_text", "content": f"[商会] 多智能体会商 · {len(rounds)}位专家"},
        },
        "elements": elements,
    }
    message_id = await asyncio.to_thread(bridge.push_card, card)
    return {
        "rounds": rounds,
        "mode": "live" if "live" in sources or message_id else "simulated",
        "message_id": message_id,
        "messages": electricity.feishu_get_messages(),
    }


@router.post("/electricity/feishu/morning-brief")
async def feishu_morning_brief() -> dict[str, Any]:
    """Assemble a daily operations brief from REAL system data and push it."""
    ov = electricity.MARKET_OVERVIEW
    tasks = electricity.WORKBENCH_TASKS
    snap = registry.snapshot()
    live_n = snap.get("live_count", 0)
    sim_n = snap.get("simulated_count", 0)
    todo = [t for t in tasks if str(t.get("status")) not in ("done", "completed")][:5]
    today = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"**GreenGrid 经营晨报** · {today}",
        f"日前均价 {ov.get('day_ahead_avg', '—')} 元/kWh，"
        f"峰 {ov.get('peak_price', '—')} / 谷 {ov.get('valley_price', '—')}，"
        f"峰谷价差 {ov.get('spread', '—')}",
        f"绿证价格 {ov.get('green_cert_price', '—')} 元/张",
        f"数据接入：真实 {live_n} 项 · 模拟 {sim_n} 项",
        f"今日待办 {len(todo)} 项：",
    ]
    for t in todo:
        lines.append(
            f"- [{t.get('priority', '')}] {t.get('title', '')}（截止 {t.get('deadline', '')}）"
        )
    brief_md = "\n".join(lines)
    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "blue",
            "title": {"tag": "plain_text", "content": "GreenGrid 经营晨报"},
        },
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md", "content": brief_md[:3000]}},
            {
                "tag": "note",
                "elements": [
                    {
                        "tag": "plain_text",
                        "content": "数字全部来自系统真实接口 · GreenGrid 算电协同平台",
                    }
                ],
            },
        ],
    }
    bridge = FeishuLiveBridge()
    message_id = await asyncio.to_thread(bridge.push_card, card)
    recorded = electricity.feishu_send_message("GreenGrid", brief_md, sender_type="system")
    return {
        "mode": "live" if message_id else "simulated",
        "message_id": message_id,
        "brief": brief_md,
        "recorded": recorded,
    }


# ---------------------------------------------------------------------------
# AutoPilot: one-click / schedulable closed loop (ingest -> forecast ->
# optimize -> storage -> safety -> rule-engine actions -> Feishu notify)
# ---------------------------------------------------------------------------


class _AutoPilotRunRequest(BaseModel):
    green_weight: float = 0.05
    rule_params: dict[str, Any] | None = None
    forecast_date: str | None = None
    forecast_source: str | None = "google"
    green_override: list[float] | None = None
    price_source: str = "mengxi"
    notify: bool = False


class _AutoPilotNotifyRequest(BaseModel):
    run_id: str


@router.get("/electricity/autopilot/rules")
async def autopilot_rules() -> dict[str, Any]:
    """Rule templates, default thresholds and the policy/paper basis."""
    return {
        "defaults": autopilot.DEFAULT_RULE_PARAMS,
        "policy_basis": autopilot.POLICY_BASIS,
    }


def _autopilot_card(run: dict[str, Any]) -> dict[str, Any]:
    md = autopilot.run_to_markdown(run)
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "template": "turquoise",
            "title": {"tag": "plain_text", "content": "GreenGrid 自动驾驶运行报告"},
        },
        "elements": [
            {
                "tag": "div",
                "text": {"tag": "lark_md", "content": md.replace("#", "").strip()[:3000]},
            },
            {
                "tag": "note",
                "elements": [
                    {
                        "tag": "plain_text",
                        "content": "全流程自动编排 · 数字由真实曲线现算 · GreenGrid",
                    }
                ],
            },
        ],
    }


@router.post("/electricity/autopilot/run")
async def autopilot_run(req: _AutoPilotRunRequest) -> dict[str, Any]:
    """Run the full automation loop once and (optionally) push it to Feishu."""
    if not -1.0 <= req.green_weight <= 1.0:
        raise DomainError("bad_green_weight", "绿电权重需在 -1~1 之间", 422)
    run = autopilot.run_autopilot(
        green_weight=req.green_weight,
        rule_params=req.rule_params,
        forecast_date=req.forecast_date,
        forecast_source=req.forecast_source,
        green_override=req.green_override,
        price_source=req.price_source,
    )
    pushed: dict[str, Any] | None = None
    if req.notify:
        bridge = FeishuLiveBridge()
        message_id = await asyncio.to_thread(bridge.push_card, _autopilot_card(run))
        pushed = {"mode": "live" if message_id else "simulated", "message_id": message_id}
    run["pushed"] = pushed
    return run


@router.get("/electricity/autopilot/runs")
async def autopilot_runs(limit: int = 20) -> dict[str, Any]:
    return {"runs": autopilot.list_runs(limit)}


@router.post("/electricity/autopilot/notify")
async def autopilot_notify(req: _AutoPilotNotifyRequest) -> dict[str, Any]:
    run = autopilot.get_run(req.run_id)
    if run is None:
        raise DomainError("run_not_found", f"找不到运行记录：{req.run_id}", 404)
    bridge = FeishuLiveBridge()
    message_id = await asyncio.to_thread(bridge.push_card, _autopilot_card(run))
    return {
        "mode": "live" if message_id else "simulated",
        "message_id": message_id,
        "run_id": req.run_id,
    }


# ---------------------------------------------------------------------------
# Compute-power coordination: data-source status, CSV import, day-ahead
# optimization and workload flexibility (batch-1 landing upgrade)
# ---------------------------------------------------------------------------


@router.get("/electricity/data-sources")
async def data_sources_status() -> dict[str, Any]:
    """Live/simulated status of every importable electricity data domain."""
    return registry.snapshot()


@router.post("/electricity/data-sources/reset/{domain}")
async def data_sources_reset(domain: str) -> dict[str, Any]:
    """Drop imported data for one domain and return to built-in simulation."""
    if domain not in DOMAIN_KEYS:
        raise DomainError("unknown_domain", f"未知数据域：{domain}", 404)
    registry.reset_domain(domain)
    return registry.snapshot()


@router.get("/electricity/import/template/{domain}")
async def import_template(domain: str) -> Response:
    """Download the canonical CSV template for a data domain."""
    if domain not in TEMPLATES:
        raise DomainError("unknown_domain", f"未知数据域：{domain}", 404)
    filename = f"greengrid_{domain}_template.csv"
    return Response(
        content=TEMPLATES[domain],
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/electricity/import/{domain}")
async def import_csv(
    domain: str,
    file: UploadFile = File(...),  # noqa: B008 - FastAPI DI idiom
) -> dict[str, Any]:
    """Parse and register an uploaded CSV file for a data domain."""
    if domain not in DOMAIN_KEYS:
        raise DomainError("unknown_domain", f"未知数据域：{domain}", 404)
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("gbk", errors="replace")
    result = parse_csv(domain, text)
    if result.ok:
        registry.mark_imported(
            domain,
            result.records,
            source_file=file.filename or "uploaded.csv",
            updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        )
    return {
        "domain": domain,
        "accepted": result.accepted,
        "skipped": result.skipped,
        "ok": result.ok,
        "errors": result.errors,
        "warnings": result.warnings,
        "mapped_columns": result.mapped_columns,
        "status": registry.snapshot(),
    }


class _OptimizeRequest(BaseModel):
    green_weight: float = 0.05
    peak_headroom: float = 0.0
    green_curve: list[float] | None = None


@router.post("/electricity/coordination/optimize")
async def coordination_optimize(req: _OptimizeRequest | None = None) -> dict[str, Any]:
    """Day-ahead flexible-load optimization on imported data or the sample."""
    green_weight = req.green_weight if req else 0.05
    peak_headroom = req.peak_headroom if req else 0.15
    green_curve = req.green_curve if req else None
    return run_day_ahead(
        green_weight=green_weight,
        peak_headroom=peak_headroom,
        green_override=green_curve,
    )


@router.get("/electricity/coordination/workload")
async def coordination_workload() -> dict[str, Any]:
    """Flexibility assessment of the imported workload list (empty in demo)."""
    tasks = registry.get_dataset("workload")
    assessment = assess_portfolio(tasks)
    assessment["source"] = "live" if tasks else "simulated"
    return assessment


# ---------------------------------------------------------------------------
# Batch-2 task 1: domestic TOU tariff + bundled public dataset adapters
# ---------------------------------------------------------------------------


@router.get("/electricity/domestic-tariff/options")
async def domestic_tariff_options() -> dict[str, Any]:
    """Voltage levels and season rules for the Mengxi TOU tariff selector."""
    return {
        "region": "蒙西电网（乌兰察布适用）",
        "default_voltage": domestic_tariff.DEFAULT_VOLTAGE_KEY,
        "options": domestic_tariff.tariff_options(),
        "season_rule": (
            "大风季1-5/9-12月（峰+68%、谷-52%）；小风季6-8月（峰+54%、谷-56%），"
            "另设尖峰19-21点、深谷13-15点"
        ),
    }


@router.get("/electricity/domestic-tariff/curve")
async def domestic_tariff_curve(
    voltage: str = domestic_tariff.DEFAULT_VOLTAGE_KEY,
    month: int = Query(4, ge=1, le=12),
    points: int = Query(24, ge=24, le=96),
) -> dict[str, Any]:
    """Preview the TOU price curve without touching the registry."""
    try:
        return domestic_tariff.tariff_curve(voltage, month, points)
    except KeyError as exc:
        raise DomainError("unknown_voltage", str(exc), 404) from exc
    except ValueError as exc:
        raise DomainError("bad_tariff_params", str(exc), 422) from exc


class _TariffApplyRequest(BaseModel):
    voltage: str = domestic_tariff.DEFAULT_VOLTAGE_KEY
    month: int = 4
    points: int = 24


@router.post("/electricity/domestic-tariff/apply")
async def domestic_tariff_apply(req: _TariffApplyRequest) -> dict[str, Any]:
    """Load the Mengxi TOU curve into the price_curve domain (public source)."""
    try:
        curve = cast(
            dict[str, Any], domestic_tariff.tariff_curve(req.voltage, req.month, req.points)
        )
    except KeyError as exc:
        raise DomainError("unknown_voltage", str(exc), 404) from exc
    except ValueError as exc:
        raise DomainError("bad_tariff_params", str(exc), 422) from exc
    records = [
        {
            "timestamp": curve["labels"][t],
            "price_yuan_kwh": curve["price_yuan_kwh"][t],
            "tou_level": curve["levels"][t],
        }
        for t in range(int(curve["points"]))
    ]
    registry.mark_imported(
        "price_curve",
        records,
        source_file=f"蒙西峰谷电价·{curve['voltage_label']}·{req.month}月",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note=f"公开分时电价（{curve['season']}），非企业结算价",
    )
    return {"ok": True, "curve": curve, "status": registry.snapshot()}


@router.get("/electricity/public-data/manifest")
async def public_data_manifest() -> dict[str, Any]:
    """Availability and selectable ranges of every bundled public dataset."""
    return public_data.manifest()


@router.get("/electricity/public-data/green-curve")
async def public_green_curve(
    date: str,
    pv_mw: float = Query(60.0, gt=0),
    wind_mw: float = Query(120.0, gt=0),
    load_mw: float = Query(200.0, gt=0),
) -> dict[str, Any]:
    try:
        return public_data.green_curve(date, pv_mw, wind_mw, load_mw)
    except (ValueError, KeyError) as exc:
        raise DomainError("bad_green_params", str(exc), 422) from exc


class _PublicWorkloadRequest(BaseModel):
    source: str = "alibaba_1"
    day_index: int = 0
    cluster_it_mw: float = 100.0


@router.post("/electricity/public-data/workload-apply")
async def public_workload_apply(req: _PublicWorkloadRequest) -> dict[str, Any]:
    """Load one day of a real cluster trace into the load_curve domain."""
    try:
        day = public_data.workload_day(req.source, req.day_index, req.cluster_it_mw)
    except (ValueError, KeyError) as exc:
        raise DomainError("bad_workload_params", str(exc), 422) from exc
    registry.mark_imported(
        "load_curve",
        day["records_for_registry"],
        source_file=f"公开集群轨迹·{day['source_label']}·第{req.day_index + 1}天",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note="真实集群CPU轨迹按假设满载功率折算，非企业实测",
    )
    return {
        "ok": True,
        "day": {k: v for k, v in day.items() if k != "records_for_registry"},
        "status": registry.snapshot(),
    }


@router.get("/electricity/public-data/de-price")
async def public_de_price(
    date: str,
    eur_to_cny: float = Query(7.8, gt=0),
) -> dict[str, Any]:
    """Preview one German day-ahead price day (algorithm validation only)."""
    try:
        return public_data.de_price_day(date, eur_to_cny)
    except (ValueError, KeyError) as exc:
        raise DomainError("bad_price_params", str(exc), 422) from exc


class _DePriceApplyRequest(BaseModel):
    date: str
    eur_to_cny: float = 7.8


@router.post("/electricity/public-data/de-price-apply")
async def public_de_price_apply(req: _DePriceApplyRequest) -> dict[str, Any]:
    """Load a German price day into price_curve (clearly labelled public/foreign)."""
    try:
        day = public_data.de_price_day(req.date, req.eur_to_cny)
    except (ValueError, KeyError) as exc:
        raise DomainError("bad_price_params", str(exc), 422) from exc
    records = [
        {"timestamp": day["hours"][t], "price_yuan_kwh": day["price_yuan_kwh"][t]}
        for t in range(24)
    ]
    registry.mark_imported(
        "price_curve",
        records,
        source_file=f"德国日前电价·{req.date}（算法验证）",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note="国外公开市场数据，仅用于算法极端场景验证",
    )
    return {"ok": True, "day": day, "status": registry.snapshot()}


@router.get("/electricity/public-data/shandong-spot/meta")
async def public_shandong_spot_meta() -> dict[str, Any]:
    """Provenance/selectable range of the domestic (Shandong) spot day-ahead series."""
    if not public_data.shandong_spot_meta().get("available"):
        raise DomainError("public_data_missing", "山东现货公开数据缺失（public_data/prices）", 404)
    return public_data.shandong_spot_meta()


@router.get("/electricity/public-data/shandong-spot")
async def public_shandong_spot(date: str) -> dict[str, Any]:
    """Preview one day of real Shandong day-ahead spot price (domestic)."""
    try:
        return public_data.shandong_dayahead_day(date)
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc
    except ValueError as exc:
        raise DomainError("bad_price_params", str(exc), 422) from exc


class _ShandongSpotApplyRequest(BaseModel):
    date: str


@router.post("/electricity/public-data/shandong-spot-apply")
async def public_shandong_spot_apply(req: _ShandongSpotApplyRequest) -> dict[str, Any]:
    """Load a real domestic day-ahead spot curve into the price_curve domain."""
    try:
        day = public_data.shandong_dayahead_day(req.date)
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc
    except ValueError as exc:
        raise DomainError("bad_price_params", str(exc), 422) from exc
    records = [
        {"timestamp": day["hours"][t], "price_yuan_kwh": day["price_yuan_kwh"][t]}
        for t in range(24)
    ]
    registry.mark_imported(
        "price_curve",
        records,
        source_file=f"山东现货日前电价·{req.date}（国内公开）",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note="山东电力现货市场日前出清公开曲线，非企业结算价",
    )
    return {"ok": True, "day": day, "status": registry.snapshot()}


# ---- 国内现货日报自动接入（收件箱解析/直链下载/载入） ----
class _SpotFetchRequest(BaseModel):
    url: str
    filename: str | None = None
    cookie: str | None = None
    referer: str | None = None


class _SpotApplyRequest(BaseModel):
    filename: str


@router.get("/electricity/spot/inbox")
async def spot_inbox() -> dict[str, Any]:
    """扫描现货日报收件箱，列出每份文件的解析情况。"""
    return {"inbox_dir": str(spot_report.INBOX_DIR), "files": spot_report.scan_inbox()}


@router.post("/electricity/spot/fetch")
async def spot_fetch(req: _SpotFetchRequest) -> dict[str, Any]:
    """从直链下载一份现货日报到收件箱（被反爬拦截时如实报错）。"""
    try:
        info = spot_report.fetch_report(
            req.url, req.filename, cookie=req.cookie, referer=req.referer
        )
    except spot_report.SpotReportError as exc:
        raise DomainError("spot_fetch_failed", str(exc), 422) from exc
    return {"ok": True, "file": info, "files": spot_report.scan_inbox()}


@router.post("/electricity/spot/apply")
async def spot_apply(req: _SpotApplyRequest) -> dict[str, Any]:
    """把收件箱里指定日报解析后载入 price_curve（国内公开来源）。"""
    target = spot_report.INBOX_DIR / req.filename
    try:
        series = spot_report.parse_report(target)
    except spot_report.SpotReportError as exc:
        raise DomainError("spot_parse_failed", str(exc), 422) from exc
    registry.mark_imported(
        "price_curve",
        series.to_registry_records(),
        source_file=f"{series.province or '国内'}现货日报·{series.date or series.filename}",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note=f"国内现货日报日前曲线（文件 {series.filename}），非企业结算价",
    )
    return {"ok": True, "meta": series.summary, "status": registry.snapshot()}


@router.get("/electricity/mengxi/channels")
async def mengxi_channels() -> dict[str, Any]:
    """蒙西公开栏目清单。"""
    return {
        "channels": [{"channel_id": k, "name": v} for k, v in mengxi_public.KNOWN_CHANNELS.items()]
    }


class _MengxiSearchRequest(BaseModel):
    keyword: str = ""
    channels: list[str] | None = None
    page_size: int = 30


@router.post("/electricity/mengxi/search")
async def mengxi_search(req: _MengxiSearchRequest) -> dict[str, Any]:
    """免登录搜索蒙西公开披露文档。"""
    try:
        docs = mengxi_public.search_documents(req.keyword, req.channels, req.page_size)
    except mengxi_public.MengxiPublicError as exc:
        raise DomainError("mengxi_public_failed", str(exc), 502) from exc
    return {"keyword": req.keyword, "count": len(docs), "documents": docs}


class _MengxiPullRequest(BaseModel):
    document_id: str


@router.post("/electricity/mengxi/pull")
async def mengxi_pull(req: _MengxiPullRequest) -> dict[str, Any]:
    """下载指定公开文档的附件（表格进现货收件箱）。"""
    try:
        result = mengxi_public.pull_document(req.document_id)
    except mengxi_public.MengxiPublicError as exc:
        raise DomainError("mengxi_public_failed", str(exc), 422) from exc
    return {"ok": True, **result, "files": spot_report.scan_inbox()}


# ---- 第二批第2项：负荷-绿电联合日前预测（模型由真实数据回测自动选择） ----


def _forecast_error(exc: Exception) -> DomainError:
    if isinstance(exc, public_data.PublicDataMissingError):
        return DomainError("public_data_missing", str(exc), 404)
    if isinstance(exc, KeyError):
        return DomainError("unknown_source", str(exc), 404)
    return DomainError("bad_forecast_params", str(exc), 422)


@router.get("/electricity/forecast/load")
async def forecast_load(
    source: str = Query("google"),
    day_index: int | None = Query(None, ge=7),
    cluster_it_mw: float = Query(100.0, gt=0),
) -> dict[str, Any]:
    """Day-ahead IT-load forecast from a real public cluster trace (walk-forward)."""
    try:
        return forecasting.load_forecast(source, day_index, cluster_it_mw)
    except (ValueError, KeyError, public_data.PublicDataMissingError) as exc:
        raise _forecast_error(exc) from exc


@router.get("/electricity/forecast/green")
async def forecast_green(
    date: str = Query(..., description="YYYY-MM-DD；未来14天走NWP，2025历史日走统计回测"),
    pv_mw: float = Query(60.0, ge=0),
    wind_mw: float = Query(120.0, ge=0),
    local_load_mw: float = Query(200.0, gt=0),
) -> dict[str, Any]:
    """Day-ahead renewable-share forecast (NWP physical conversion or statistical)."""
    try:
        return forecasting.green_forecast(date, pv_mw, wind_mw, local_load_mw)
    except (ValueError, public_data.PublicDataMissingError) as exc:
        raise _forecast_error(exc) from exc


@router.get("/electricity/forecast/joint")
async def forecast_joint(
    date: str = Query(...),
    source: str = Query("google"),
    day_index: int | None = Query(None, ge=7),
    pv_mw: float = Query(60.0, ge=0),
    wind_mw: float = Query(120.0, ge=0),
    cluster_it_mw: float = Query(100.0, gt=0),
) -> dict[str, Any]:
    """Joint 24h load (MW) + renewable-share forecast aligned on one hour axis."""
    try:
        return forecasting.joint_day_ahead(date, source, day_index, pv_mw, wind_mw, cluster_it_mw)
    except (ValueError, KeyError, public_data.PublicDataMissingError) as exc:
        raise _forecast_error(exc) from exc


class _ForecastLoadApplyRequest(BaseModel):
    source: str = "google"
    day_index: int | None = None
    cluster_it_mw: float = 100.0


@router.post("/electricity/forecast/apply-load")
async def forecast_apply_load(req: _ForecastLoadApplyRequest) -> dict[str, Any]:
    """把日前负荷预测写入 load_curve 注册表（标注为公开预测值，区别于实测）。"""
    try:
        day = forecasting.load_forecast(req.source, req.day_index, req.cluster_it_mw)
    except (ValueError, KeyError, public_data.PublicDataMissingError) as exc:
        raise _forecast_error(exc) from exc
    records = [{"timestamp": day["hours"][t], "total_mw": day["forecast_mw"][t]} for t in range(24)]
    nmae = day["backtest"]["nmae_pct"]
    registry.mark_imported(
        "load_curve",
        records,
        source_file=f"日前负荷预测·{day['source_label']}·第{day['day_index'] + 1}天",
        updated_at=datetime.now(UTC).isoformat(timespec="seconds"),
        source="public",
        note=f"预测值（模型 {day['model_selected']}，回测 nMAE {nmae}%，非实测）",
    )
    return {"ok": True, "forecast": day, "status": registry.snapshot()}


class _CapabilityProfileRequest(BaseModel):
    it_mw: float = 100.0
    cooling_ratio: float | None = None
    security_ratio: float | None = None
    cooling_release_pct: float | None = None
    cooling_max_hours: float | None = None
    storage_power_mw: float | None = None
    storage_capacity_mwh: float | None = None


@router.get("/electricity/capability/access-rules")
async def capability_access_rules() -> dict[str, Any]:
    """真实准入门槛规则书（蒙西细则/GB-T 44260，标注文号，供前端对照展示）。"""
    return {
        "rules": [
            {
                "key": r.key,
                "scene": r.scene,
                "metric": r.metric,
                "threshold": r.threshold,
                "limit_value": r.limit_value,
                "unit": r.unit,
                "source": r.source,
            }
            for r in capability_profile.ACCESS_RULES
        ],
        "response_class_legend": capability_profile.RESPONSE_CLASSES,
        "note": "门槛随各地细则滚动更新，正式申报前以电力交易中心/负荷管理中心最新公告为准",
    }


@router.post("/electricity/capability/profile")
async def capability_profile_build(req: _CapabilityProfileRequest) -> dict[str, Any]:
    """可调能力画像：算力块取任务清单实测，制冷/储能取显式假设参数。"""
    tasks = registry.get_dataset("workload")
    params = req.model_dump(exclude_none=True)
    it_mw = params.pop("it_mw")
    try:
        profile = capability_profile.build_profile(tasks, **params, it_mw=it_mw)
    except (ValueError, TypeError) as exc:
        raise DomainError("bad_capability_params", str(exc), 422) from exc
    profile["workload_rows"] = len(tasks)
    return profile


class _SafetyReviewRequest(BaseModel):
    cooling: dict[str, Any] | None = None
    storage: dict[str, Any] | None = None
    grid: dict[str, Any] | None = None
    electrical: dict[str, Any] | None = None
    sla: dict[str, Any] | None = None
    dr: dict[str, Any] | None = None


@router.get("/electricity/safety/rules")
async def safety_rules() -> dict[str, Any]:
    """安全边界红线手册（GB50174/ASHRAE/储能规范/650号文/GB-T44260，逐条标来源）。"""
    return safety_boundary.rules_catalog()


@router.post("/electricity/safety/review")
async def safety_review(req: _SafetyReviewRequest) -> dict[str, Any]:
    """对一份调度/储能/DR计划做安全审查，返回 pass/warn/block 与飞书告警钩子。"""
    plan = {k: v for k, v in req.model_dump(exclude_none=True).items() if v}
    try:
        return safety_boundary.review_plan(plan)
    except (ValueError, TypeError) as exc:
        raise DomainError("bad_safety_plan", str(exc), 422) from exc


class _StoragePlanRequest(BaseModel):
    load_mw: list[float] | None = None
    workload_source: str | None = None
    day_index: int = 200
    cluster_it_mw: float = 100.0
    price_yuan_kwh: list[float] | None = None
    tou_levels: list[str] | None = None
    month: int = 4
    power_mw: float = 10.0
    capacity_mwh: float = 40.0
    soc_init_pct: float = 50.0
    rte: float = storage_strategy.DEFAULT_RTE
    use_economic_band: bool = True
    demand_cap_mw: float | None = None
    demand_charge_yuan_per_kw_month: float | None = None


@router.get("/electricity/storage/defaults")
async def storage_defaults() -> dict[str, Any]:
    """储能策略默认参数与口径（SOC 带与安全门同源）。"""
    return storage_strategy.default_params()


@router.post("/electricity/storage/plan")
async def storage_plan(req: _StoragePlanRequest) -> dict[str, Any]:
    """峰谷套利+需量管理：负荷可直接传入，或指定公开轨迹来源/天号现取。"""
    if req.load_mw is not None:
        load = [float(x) for x in req.load_mw]
        lineage = "负荷：调用方传入"
    elif req.workload_source is not None:
        try:
            day = public_data.workload_day(req.workload_source, req.day_index, req.cluster_it_mw)
        except public_data.PublicDataMissingError as exc:
            raise DomainError("public_data_missing", str(exc), 404) from exc
        except (KeyError, ValueError) as exc:
            raise DomainError("bad_storage_params", str(exc), 422) from exc
        load = list(day["total_mw"])
        lineage = f"负荷：公开轨迹 {day['source_label']} 第{req.day_index}天（算法验证用）"
    else:
        raise DomainError("bad_storage_params", "必须提供 load_mw 或 workload_source", 422)
    try:
        plan = storage_strategy.build_storage_plan(
            load,
            price_yuan_kwh=req.price_yuan_kwh,
            tou_levels=req.tou_levels,
            month=req.month,
            power_mw=req.power_mw,
            capacity_mwh=req.capacity_mwh,
            soc_init_pct=req.soc_init_pct,
            rte=req.rte,
            use_economic_band=req.use_economic_band,
            demand_cap_mw=req.demand_cap_mw,
            demand_charge_yuan_per_kw_month=req.demand_charge_yuan_per_kw_month,
        )
    except storage_strategy.StoragePlanError as exc:
        raise DomainError("bad_storage_params", str(exc), 422) from exc
    plan["load_lineage"] = lineage
    return plan


class _SglsBalanceRequest(BaseModel):
    load_mw: list[float] | None = None
    renewable_mw: list[float] | None = None
    workload_source: str | None = None
    day_index: int = 200
    cluster_it_mw: float = 100.0
    date: str = "2025-06-21"
    pv_mw: float = 60.0
    wind_mw: float = 120.0
    site: str = "ulanqab"
    year: int = 2025
    power_mw: float = 10.0
    capacity_mwh: float = 40.0
    soc_init_pct: float = 50.0
    rte: float = storage_strategy.DEFAULT_RTE
    allow_export: bool = False
    grid_carbon_factor_kg_per_kwh: float | None = None


@router.post("/electricity/sgls/balance")
async def sgls_balance(req: _SglsBalanceRequest) -> dict[str, Any]:
    """源网荷储 24h 平衡 + S1/S2/S3 三方案对比；负荷/绿电可直传或由公开数据现取。"""
    if req.load_mw is not None and req.renewable_mw is not None:
        load = [float(x) for x in req.load_mw]
        renewable = [float(x) for x in req.renewable_mw]
        ren_meta = None
    else:
        if req.workload_source is None:
            raise DomainError(
                "bad_sgls_params", "必须同时提供 load_mw+renewable_mw 或 workload_source+date", 422
            )
        try:
            day = public_data.workload_day(req.workload_source, req.day_index, req.cluster_it_mw)
            ren_day = public_data.renewable_day(
                req.date, req.pv_mw, req.wind_mw, req.site, req.year
            )
        except public_data.PublicDataMissingError as exc:
            raise DomainError("public_data_missing", str(exc), 404) from exc
        except (KeyError, ValueError) as exc:
            raise DomainError("bad_sgls_params", str(exc), 422) from exc
        load = list(day["total_mw"])
        renewable = list(ren_day["renewable_mw"])
        ren_meta = {
            "date": req.date,
            "site": req.site,
            "year": req.year,
            "pv_mw": req.pv_mw,
            "wind_mw": req.wind_mw,
        }
    try:
        balance = microgrid_balance.build_balance(
            load,
            renewable,
            power_mw=req.power_mw,
            capacity_mwh=req.capacity_mwh,
            soc_init_pct=req.soc_init_pct,
            rte=req.rte,
            allow_export=req.allow_export,
            grid_carbon_factor_kg_per_kwh=req.grid_carbon_factor_kg_per_kwh,
        )
        scenarios = microgrid_balance.compare_scenarios(
            load,
            renewable,
            power_mw=req.power_mw,
            capacity_mwh=req.capacity_mwh,
            soc_init_pct=req.soc_init_pct,
            rte=req.rte,
            grid_carbon_factor_kg_per_kwh=req.grid_carbon_factor_kg_per_kwh,
        )
    except microgrid_balance.BalanceError as exc:
        raise DomainError("bad_sgls_params", str(exc), 422) from exc
    return {
        "renewable_meta": ren_meta,
        "selected_allow_export": req.allow_export,
        "balance": balance,
        "scenarios": scenarios["scenarios"],
        "scenario_note": scenarios["note"],
    }


class _DrRunRequest(BaseModel):
    start_hour: int = 18
    end_hour: int = 20
    requested_mw: float = 5.0
    fast: bool = False
    performance_floor_pct: float = 80.0
    workload_source: str = "google"
    event_day_index: int = 200
    baseline_days: int = 5
    cluster_it_mw: float = 100.0
    it_mw: float = 100.0
    declared_mw: float | None = None
    bid_price_yuan_mwh: float = 300.0
    history_curves: list[list[float]] | None = None
    actual_event_mw: list[float] | None = None
    simulated_delivery_pct: float | None = None


@router.get("/electricity/dr/stages")
async def dr_stages() -> dict[str, Any]:
    """VPP/需求响应六环节闭环的阶段门说明（供前端做步骤条）。"""
    return {
        "stages": [
            {"key": "invitation", "name": "1 邀约", "desc": "平台下发时段/需求容量/补偿/考核门槛"},
            {
                "key": "capability",
                "name": "2 能力评估",
                "desc": "对照可调能力画像判断接/部分接/不接",
            },
            {"key": "declaration", "name": "3 申报", "desc": "冻结申报容量与报价，事后不可改"},
            {"key": "dispatch", "name": "4 执行", "desc": "分解到算力/制冷/储能，过安全边界审查门"},
            {"key": "metering", "name": "5 计量核证", "desc": "响应量=基线-实测，算执行率/偏差"},
            {"key": "settlement", "name": "6 结算", "desc": "有效响应按响应电量×补偿结算"},
        ]
    }


@router.post("/electricity/dr/run")
async def dr_run(req: _DrRunRequest) -> dict[str, Any]:
    """跑一次需求响应全链；基线默认取事件日前 N 个公开轨迹日同时段均值。"""
    invitation = {
        "start_hour": req.start_hour,
        "end_hour": req.end_hour,
        "requested_mw": req.requested_mw,
        "fast": req.fast,
        "performance_floor_pct": req.performance_floor_pct,
    }
    if req.history_curves is not None:
        history = [[float(x) for x in c] for c in req.history_curves]
        lineage = "caller_supplied"
    else:
        try:
            if req.baseline_days < 1:
                raise DomainError("bad_dr_params", "baseline_days 至少为 1", 422)
            history = [
                list(
                    public_data.workload_day(
                        req.workload_source, req.event_day_index - 1 - k, req.cluster_it_mw
                    )["total_mw"]
                )
                for k in range(req.baseline_days)
            ]
            history.reverse()
            lineage = f"public:{req.workload_source} 事件日前{req.baseline_days}日同时段均值"
        except public_data.PublicDataMissingError as exc:
            raise DomainError("public_data_missing", str(exc), 404) from exc
        except (KeyError, IndexError) as exc:
            raise DomainError("bad_dr_params", f"事件日/基线日索引越界：{exc}", 422) from exc
    try:
        case = dr_workflow.run_dr_case(
            invitation,
            history,
            profile_params={"it_mw": req.it_mw},
            declared_mw=req.declared_mw,
            bid_price_yuan_mwh=req.bid_price_yuan_mwh,
            actual_event_mw=req.actual_event_mw,
            simulated_delivery_pct=req.simulated_delivery_pct,
            performance_floor_pct=req.performance_floor_pct,
        )
    except dr_workflow.DRWorkflowError as exc:
        raise DomainError("bad_dr_params", str(exc), 422) from exc
    except (ValueError, KeyError) as exc:
        raise DomainError("bad_dr_params", str(exc), 422) from exc
    case["baseline_lineage"] = lineage
    return case


class _SettlementLine(BaseModel):
    category: str
    item: str
    system_estimate_yuan: float | None = None
    bill_amount_yuan: float | None = None
    note: str | None = None


class _SettlementOptimization(BaseModel):
    planned_savings_yuan: float | None = None
    realized_savings_yuan: float | None = None
    planned_energy_mwh: float | None = None
    actual_energy_mwh: float | None = None


class _SettlementDr(BaseModel):
    expected_reward_yuan: float | None = None
    bill_reward_yuan: float | None = None


class _SettlementReviewRequest(BaseModel):
    period: str | None = None
    tolerance_pct: float = 3.0
    statement: list[_SettlementLine]
    optimization: _SettlementOptimization | None = None
    dr: _SettlementDr | None = None


@router.get("/electricity/settlement/template")
async def settlement_template() -> dict[str, Any]:
    """企业月度电费结算单填报模板（科目+CSV）。"""
    return settlement_review.template_payload()


@router.post("/electricity/settlement/review")
async def settlement_review_run(req: _SettlementReviewRequest) -> dict[str, Any]:
    """把企业账单逐科目与系统事前账对账，并复盘优化兑现与 DR 到账。"""
    try:
        return settlement_review.build_review(
            [line.model_dump() for line in req.statement],
            optimization=req.optimization.model_dump() if req.optimization else None,
            dr=req.dr.model_dump() if req.dr else None,
            period=req.period,
            tolerance_pct=req.tolerance_pct,
            lineage="enterprise",
        )
    except settlement_review.SettlementReviewError as exc:
        raise DomainError("bad_settlement_input", str(exc), 422) from exc
    except ValueError as exc:
        raise DomainError("bad_settlement_input", str(exc), 422) from exc


@router.post("/electricity/settlement/demo")
async def settlement_demo() -> dict[str, Any]:
    """用公开数据模拟一整月复盘，演示流程（结果标注 simulated_demo，非真实账单）。"""
    try:
        return settlement_review.demo_review()
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc


class _CarbonTenant(BaseModel):
    name: str
    energy_kwh: float
    green_kwh: float = 0.0
    certified: bool = True


class _CarbonBillRequest(BaseModel):
    province: str | None = None
    region: str | None = None
    national_scope: str = "national_avg"
    carbon_price_yuan_per_t: float | None = None
    period: str | None = None
    tenants: list[_CarbonTenant]


@router.get("/electricity/carbon-billing/factors")
async def carbon_billing_factors() -> dict[str, Any]:
    """官方电力碳因子清单（全国3口径/7区域/30省，公告2024年第33号）。"""
    try:
        return carbon_billing.available_factors()
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc


@router.post("/electricity/carbon-billing/build")
async def carbon_billing_build(req: _CarbonBillRequest) -> dict[str, Any]:
    """按租户分电量算位置法/市场法碳账单（绿电无凭证不抵扣）。"""
    try:
        return carbon_billing.build_carbon_bill(
            [t.model_dump() for t in req.tenants],
            province=req.province,
            region=req.region,
            national_scope=req.national_scope,
            carbon_price_yuan_per_t=req.carbon_price_yuan_per_t,
            period=req.period,
        )
    except carbon_billing.CarbonBillingError as exc:
        raise DomainError("bad_carbon_input", str(exc), 422) from exc
    except ValueError as exc:
        raise DomainError("bad_carbon_input", str(exc), 422) from exc


@router.post("/electricity/carbon-billing/demo")
async def carbon_billing_demo() -> dict[str, Any]:
    """公开数据演练多租户碳账单（租户为演示划分，标注 simulated_demo）。"""
    try:
        return carbon_billing.demo_carbon_bill()
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc


class _EnergyCheckRequest(BaseModel):
    annual_electricity_kwh: float
    pue: float
    green_share_pct: float | None = None
    in_national_hub: bool = False
    is_new_build: bool = True
    rack_rate_pct: float | None = None
    annual_coal_t: float = 0.0


@router.get("/electricity/energy-review/policy")
async def energy_review_policy() -> dict[str, Any]:
    """节能审查/碳评现行政策门槛与材料清单（31号令、GB40879、970号文）。"""
    return {
        "refs": energy_review.POLICY_REFS,
        "thresholds": {
            "tce_national": energy_review.TCE_NATIONAL,
            "tce_provincial": energy_review.TCE_PROVINCIAL,
            "tce_exempt": energy_review.TCE_EXEMPT,
            "elec_tce_per_kwh": energy_review.ELEC_TCE_PER_KWH_EQUIVALENT,
            "pue_grade_1": energy_review.PUE_GRADE_1,
            "pue_grade_2": energy_review.PUE_GRADE_2,
            "pue_limit": energy_review.PUE_LIMIT,
            "hub_green_share_pct": energy_review.HUB_GREEN_SHARE_TARGET_PCT,
            "rack_rate_pct": energy_review.RACK_RATE_TARGET_PCT,
        },
        "materials": energy_review.REPORT_MATERIALS,
    }


@router.post("/electricity/energy-review/check")
async def energy_review_check(req: _EnergyCheckRequest) -> dict[str, Any]:
    """项目节能审查+碳排放评价自查。"""
    try:
        return energy_review.self_check(
            annual_electricity_kwh=req.annual_electricity_kwh,
            pue=req.pue,
            green_share_pct=req.green_share_pct,
            in_national_hub=req.in_national_hub,
            is_new_build=req.is_new_build,
            rack_rate_pct=req.rack_rate_pct,
            annual_coal_t=req.annual_coal_t,
        )
    except energy_review.EnergyReviewError as exc:
        raise DomainError("bad_energy_input", str(exc), 422) from exc


class _GreenCertLedgerRequest(BaseModel):
    purchases: list[dict[str, Any]]
    retirements: list[dict[str, Any]] = []
    claims: dict[str, float] = {}
    period: str | None = None


@router.post("/electricity/green-cert/ledger")
async def green_cert_build(req: _GreenCertLedgerRequest) -> dict[str, Any]:
    """绿证买入/核销台账汇总 + 申报绿电的凭证覆盖核查。"""
    try:
        ledger = green_cert_ledger.build_ledger(req.purchases, req.retirements)
        if req.claims:
            ledger["coverage"] = green_cert_ledger.coverage_check(ledger, req.claims, req.period)
        return ledger
    except green_cert_ledger.GreenCertError as exc:
        raise DomainError("bad_green_cert", str(exc), 422) from exc


@router.post("/electricity/green-cert/demo")
async def green_cert_demo() -> dict[str, Any]:
    """绿证台账演练（与多租户碳账单 demo 同口径，租户C 演示凭证缺口）。"""
    return green_cert_ledger.demo_ledger()


class _RollingReplayRequest(BaseModel):
    prices_da: list[float]
    rigid_fc: list[float]
    flex_fc: list[float]
    green_fc: list[float]
    rigid_real: list[float]
    flex_real: list[float]
    green_real: list[float]
    prices_now: list[float] | None = None
    roll_at: list[int] = [4, 8, 12, 16, 20]
    price_trigger_pct: float = 0.10
    load_trigger_mw: float = 5.0
    supply_capacity_mw: float | None = None
    security_load_mw: float | None = None


@router.get("/electricity/rolling/evidence")
async def rolling_evidence() -> dict[str, Any]:
    """日内滚动策略的41天真实回测证据（为什么默认无触发不重算）。"""
    return rolling_dispatch.BACKTEST_EVIDENCE


@router.post("/electricity/rolling/replay")
async def rolling_replay(req: _RollingReplayRequest) -> dict[str, Any]:
    """触发式日内滚动回放：日前 vs 死守 vs 滚动，用实际序列结算。"""
    try:
        return rolling_dispatch.rolling_replay(
            prices_da=req.prices_da,
            rigid_fc=req.rigid_fc,
            flex_fc=req.flex_fc,
            green_fc=req.green_fc,
            rigid_real=req.rigid_real,
            flex_real=req.flex_real,
            green_real=req.green_real,
            prices_now=req.prices_now,
            roll_at=tuple(req.roll_at),
            price_trigger_pct=req.price_trigger_pct,
            load_trigger_mw=req.load_trigger_mw,
            supply_capacity_mw=req.supply_capacity_mw,
            security_load_mw=req.security_load_mw,
        )
    except rolling_dispatch.RollingDispatchError as exc:
        raise DomainError("bad_rolling_input", str(exc), 422) from exc


@router.post("/electricity/rolling/demo")
async def rolling_demo() -> dict[str, Any]:
    """公开数据演练：真实负荷/绿电轨迹+价格排序反转压力情景。"""
    try:
        return rolling_dispatch.demo_rolling()
    except public_data.PublicDataMissingError as exc:
        raise DomainError("public_data_missing", str(exc), 404) from exc


def _route_question(question: str) -> str:
    """Auto-route a question to the right agent based on keyword scoring."""
    routes = [
        ("policy", ["政策", "42号", "688", "补贴", "试点", "法规", "奖励", "红头文件"]),
        (
            "green",
            [
                "绿电",
                "绿证",
                "光伏",
                "ppa",
                "直连",
                "新能源",
                "风电",
                "分布式",
                "自发自用",
                "采购",
                "补购",
                "渠道",
            ],
        ),
        (
            "efficiency",
            ["pue", "液冷", "制冷", "节能", "能效", "空调", "温度", "高温", "冷板", "浸没", "散热"],
        ),
        (
            "trading",
            [
                "电价",
                "日前",
                "现货",
                "套利",
                "合约",
                "峰谷",
                "价格",
                "行情",
                "申报策略",
                "购电",
                "长协",
                "竞价",
                "96点",
                "曲线",
                "比例",
                "结构",
            ],
        ),
        (
            "finance",
            ["融资", "债券", "reits", "贷款", "碳交易", "ccer", "证券", "碳资产", "碳市场"],
        ),
        (
            "compute",
            [
                "负荷",
                "训练",
                "调度",
                "算力",
                "弹性",
                "削峰",
                "需求响应",
                "ai预测",
                "集群",
                "迁移",
                "压减",
                "任务编排",
                "新增",
                "扩容",
                "上线",
            ],
        ),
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
        return max(scores, key=lambda k: scores[k])
    return "trading"


# ---------------------------------------------------------------------------
# v2 features: RL Router, C2PA Token Passport, EU AI Act compliance
# ---------------------------------------------------------------------------


def _require_rl_router(container: ServiceContainer) -> RLRouter:
    rl = container.rl_router
    if rl is None:
        raise DomainError("rl_router_disabled", "RL 路由器未启用。", 409)
    return rl


@router.get("/rl/status")
async def rl_status(container: ContainerDep, session: SessionDep) -> dict[str, Any]:
    """RL router runtime status, synced with the enabled model catalog."""
    rl = container.rl_router
    if rl is None:
        return {"enabled": False, "message": "RL 路由器未启用。"}
    enabled_models = (
        await session.scalars(select(ModelRecord.id).where(ModelRecord.enabled.is_(True)))
    ).all()
    rl.candidate_model_ids = list(enabled_models)
    return {"enabled": True, **rl.get_stats()}


@router.get("/rl/decisions")
async def rl_decisions(
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[dict[str, Any]]:
    """Most recent RL routing decisions (newest first)."""
    rl = container.rl_router
    if rl is None:
        return []
    decisions: list[dict[str, Any]] = []
    for entry in reversed(rl.decision_log[-limit:]):
        state = entry.get("state") or {}
        request_hash = hashlib.sha256(
            json.dumps(state, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        decisions.append(
            {
                "timestamp": entry.get("timestamp"),
                "request_hash": request_hash,
                "recommended_model": entry.get("rl_model_id"),
                "baseline_model": entry.get("rule_based_model_id"),
                "reward": None,
                "mode": entry.get("mode"),
            }
        )
    return decisions


@router.post("/rl/mode")
async def rl_set_mode(
    container: ContainerDep,
    mode: Annotated[str, Query()],
) -> dict[str, Any]:
    """Switch the RL router operating mode (disabled/shadow/advisory/autonomous)."""
    rl = _require_rl_router(container)
    try:
        target_mode = RLMode(mode)
        rl.set_mode(target_mode)
    except ValueError as exc:
        raise DomainError("rl_mode_invalid", str(exc), 400) from exc
    return {"enabled": True, **rl.get_stats()}


@router.post("/rl/train")
async def rl_train(container: ContainerDep) -> dict[str, Any]:
    """Trigger one PPO training step using the collected transition buffer."""
    rl = _require_rl_router(container)
    result = rl.train_step()
    result.setdefault("collected", len(rl.transitions_buffer))
    result.setdefault("required", rl.policy.config.min_trajectories_per_update)
    if result.get("status") == "updated":
        result["loss"] = float(result.get("total_loss", result.get("policy_loss", 0.0)))
        rewards = rl.policy.episode_rewards[-20:]
        result["reward_mean"] = sum(rewards) / len(rewards) if rewards else 0.0
    return result


@router.get("/compliance/ai-act")
async def compliance_ai_act() -> dict[str, Any]:
    """Generate the EU AI Act compliance assessment for the GreenGrid platform."""
    platform = GreenFlexComplianceInfo(version="1.0.0")
    report = generate_compliance_report(platform_info=platform)
    return report.to_dict()


@router.get("/compliance/ai-act/markdown")
async def compliance_ai_act_markdown() -> Response:
    """Download the EU AI Act compliance report as Markdown."""
    platform = GreenFlexComplianceInfo(version="1.0.0")
    report = generate_compliance_report(platform_info=platform)
    return Response(
        content=report.to_markdown(),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="greengrid-ai-act.md"'},
    )


@router.get("/passports/{passport_id}/c2pa")
async def passport_c2pa(passport_id: str, session: SessionDep) -> dict[str, Any]:
    """Build a signed (simulated HMAC-SHA256) C2PA manifest for a token passport."""
    view = await get_passport(session, passport_id)
    payload = view.payload
    model_info = payload.get("model", {})
    usage = payload.get("usage", {})
    facility = payload.get("facility_energy", {})
    location_carbon = payload.get("location_carbon", {})
    gpu_energy = payload.get("gpu_energy", {})
    integrity = payload.get("content_integrity", {})

    input_tokens = int(usage.get("input_tokens", 0) or 0)
    output_tokens = int(usage.get("output_tokens", 0) or 0)
    c2pa_passport = TokenPassportC2PA(
        passport_id=view.passport_id,
        created_at=view.created_at.isoformat(),
        model_id=str(model_info.get("catalog_id", "")),
        model_display_name=str(model_info.get("runtime_name", "")),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        energy_micro_wh=int(facility.get("micro_wh", 0) or 0),
        carbon_micro_g=int(location_carbon.get("micro_g_co2e", 0) or 0),
        energy_provenance_tier=str(gpu_energy.get("provenance", "insufficient_data")),
        order_id=view.order_id,
        input_hash=str(integrity.get("input_manifest_sha256", "")),
        output_hash=str(integrity.get("result_manifest_sha256", "")),
    )
    secret_key = get_settings().c2pa_secret_key
    raw_manifest = c2pa_passport.generate_c2pa_manifest(secret_key=secret_key).to_dict()
    signature_valid = c2pa_passport.verify_c2pa_manifest(secret_key=secret_key)
    claim = raw_manifest.get("claim", {})
    signature = raw_manifest.get("signature", {})

    result = c2pa_passport.to_dict()
    result["c2pa_manifest"] = {
        "claim_generator": claim.get("claim_generator", "GreenGrid/1.0.0"),
        "format": raw_manifest.get("format_version", "1.3"),
        "title": raw_manifest.get("title", ""),
        "manifest_id": raw_manifest.get("manifest_id"),
        "assertions": claim.get("assertions", []),
        "signature": signature.get("signature", ""),
        "signature_valid": signature_valid,
    }
    return result
