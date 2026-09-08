from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from greenflex import (
    capability_profile,
    carbon_billing,
    domestic_tariff,
    dr_workflow,
    electricity,
    energy_review,
    forecasting,
    green_cert_ledger,
    microgrid_balance,
    public_data,
    safety_boundary,
    settlement_review,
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
