# -*- coding: utf-8 -*-
r"""GreenGrid 端到端生产环境模拟（全功能回归）。

模拟 100MW AI 数据中心（乌兰察布/蒙西）真实一天工作流：
  D-1：电价→绿电→负荷→联合预测→能力画像→安全审查→储能→源网荷储→日前优化
  D日：DR 全链→日内滚动
  月底：结算复盘→碳账单→节能审查→绿证台账
  平台：模型目录/碳信号/RL/合规/飞书智能体；另含异常边界用例。
结果写 analysis/e2e_result.json。
运行（backend）：$env:PYTHONPATH="src"; python -X utf8 ..\analysis\e2e_production_sim.py
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from greenflex.api import create_app
from greenflex.catalog import seed_catalog
from greenflex.db import Base, get_session
from greenflex.providers import UnavailableInferenceProvider, UnavailableTelemetryProvider

BASE = "/api/v1"
RESULT_PATH = Path(__file__).resolve().parent / "e2e_result.json"
steps: list[dict] = []


async def build_client() -> AsyncIterator[AsyncClient]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool,
                                 connect_args={"check_same_thread": False})
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with factory() as session:
        await seed_catalog(session)

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app = create_app()
    app.state.container.inference = UnavailableInferenceProvider()
    app.state.container.telemetry = UnavailableTelemetryProvider()
    app.dependency_overrides[get_session] = override_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c
    await engine.dispose()


def rec(phase, name, ok, detail, ms):
    steps.append({"phase": phase, "name": name, "ok": ok, "detail": detail, "ms": ms})
    print(f"[{'PASS' if ok else 'FAIL'}] {phase} | {name} | {detail} | {ms}ms")


async def call(c, phase, name, method, path, json_body=None, expect=200, checks=None):
    t0 = time.perf_counter()
    r = await c.request(method, BASE + path, json=json_body)
    ms = int((time.perf_counter() - t0) * 1000)
    ok_status = r.status_code == expect
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    notes, check_ok = [], True
    for label, fn in (checks or {}).items():
        try:
            passed = bool(fn(body))
        except Exception as exc:  # noqa: BLE001
            passed, label = False, f"{label}(异常{exc})"
        notes.append(f"{'✓' if passed else '✗'} {label}")
        check_ok = check_ok and passed
    ok = ok_status and check_ok
    rec(phase, name, ok, f"HTTP {r.status_code}(期望{expect}) " + "; ".join(notes), ms)
    if not ok:
        rec(phase, name + "[片段]", False, json.dumps(body, ensure_ascii=False)[:400], 0)
    return body


async def main() -> int:
    async for c in build_client():
        await call(c, "0-开机", "数据源初始3模拟", "get", "/electricity/data-sources",
                   checks={"3域": lambda b: len(b["domains"]) == 3,
                           "全模拟": lambda b: all(d["mode"] == "simulated" for d in b["domains"])})

        await call(c, "1-日前", "蒙西电价档位", "get", "/electricity/domestic-tariff/options",
                   checks={"含220kV档": lambda b: any(o["key"] == "two_220kv" for o in b["options"])})
        curve = await call(c, "1-日前", "蒙西220kV 4月曲线", "get",
                           "/electricity/domestic-tariff/curve?voltage=two_220kv&month=4",
                           checks={"24点": lambda b: len(b["price_yuan_kwh"]) == 24,
                                   "交叉核对通过": lambda b: b["april_table_crosscheck_ok"],
                                   "峰6平9谷9": lambda b: b["level_slot_counts"] == {"峰": 6, "平": 9, "谷": 9}})
        await call(c, "1-日前", "应用蒙西电价", "post", "/electricity/domestic-tariff/apply",
                   {"voltage": "two_220kv", "month": 4},
                   checks={"电价公开": lambda b: next(d for d in b["status"]["domains"] if d["key"] == "price_curve")["source"] == "public"})
        await call(c, "1-日前", "公开数据清单", "get", "/electricity/public-data/manifest",
                   checks={"气象归档": lambda b: b["weather_archive_available"],
                   "两园区": lambda b: len(b["weather_sites"]) >= 2})
        gc = await call(c, "1-日前", "绿电曲线0621", "get",
                        "/electricity/public-data/green-curve?date=2025-06-21&pv_mw=60&wind_mw=120&local_load_mw=200",
                        checks={"24点": lambda b: len(b["green_ratio"]) == 24,
                                "0-1": lambda b: all(0 <= x <= 1 for x in b["green_ratio"])})
        await call(c, "1-日前", "Google负荷载入", "post", "/electricity/public-data/workload-apply",
                   {"source": "google", "day_index": 200, "cluster_it_mw": 100},
                   checks={"负荷公开": lambda b: next(d for d in b["status"]["domains"] if d["key"] == "load_curve")["source"] == "public"})
        await call(c, "1-日前", "两公开一模拟", "get", "/electricity/data-sources",
                   checks={"2条live": lambda b: b["live_count"] == 2})
        await call(c, "1-日前", "负荷样本外预测", "get",
                   "/electricity/forecast/load?source=google&day_index=200&cluster_it_mw=100",
                   checks={"24预测": lambda b: len(b["forecast_mw"]) == 24,
                           "24真实": lambda b: len(b["realized_mw"]) == 24,
                           "blend25": lambda b: b["model_selected"] == "blend_lag24_25",
                           "nMAE<15%": lambda b: b["backtest"]["nmae_pct"] < 15})
        await call(c, "1-日前", "绿电walk-forward", "get", "/electricity/forecast/green?date=2025-06-21",
                   checks={"统计模式": lambda b: b["mode"] == "statistical_walk_forward",
                           "有OOS误差": lambda b: b["day_out_of_sample_mae"] >= 0})
        await call(c, "1-日前", "联合预测", "get",
                   "/electricity/forecast/joint?date=2025-06-21&source=google&day_index=200&pv_mw=60&wind_mw=120&cluster_it_mw=100",
                   checks={"双侧": lambda b: "load_forecast_mw" in b and "green_forecast" in b})
        await call(c, "1-日前", "预测送入优化器", "post", "/electricity/forecast/apply-load",
                   {"source": "google", "day_index": 200, "cluster_it_mw": 100},
                   checks={"标预测值": lambda b: "预测" in (next(d for d in b["status"]["domains"] if d["key"] == "load_curve")["note"] or "")})
        await call(c, "1-日前", "可调能力画像", "post", "/electricity/capability/profile",
                   {"it_mw": 100, "cooling_ratio": 0.35, "security_ratio": 0.1,
                    "storage_power_mw": 10, "storage_capacity_mwh": 40},
                   checks={"准入清单3项": lambda b: len(b["access_checklist"]) == 3,
                           "有申报建议": lambda b: len(b["bid_suggestion"]) >= 5})
        await call(c, "1-日前", "安全规则目录", "get", "/electricity/safety/rules",
                   checks={"规则≥5": lambda b: len(b["rules"]) >= 5})
        await call(c, "1-日前", "安全审查(正常)", "post", "/electricity/safety/review",
                   {"electrical": {"total_load_mw": [90.0] * 24, "supply_capacity_mw": 120.0}},
                   checks={"非block": lambda b: b["verdict"] != "block"})
        await call(c, "1-日前", "储能默认值", "get", "/electricity/storage/defaults",
                   checks={"效率>0": lambda b: b["default_rte"] > 0})
        await call(c, "1-日前", "储能充放计划", "post", "/electricity/storage/plan",
                   {"workload_source": "google", "day_index": 200, "power_mw": 10, "capacity_mwh": 40},
                   checks={"24点": lambda b: len(b["charge_mw"]) == 24,
                           "SOC在0-100": lambda b: all(0 <= x <= 100 for x in b["soc_pct"]),
                           "有经济性": lambda b: len(b["economics"]) >= 5})
        await call(c, "1-日前", "源网荷储平衡", "post", "/electricity/sgls/balance",
                   {"workload_source": "google", "day_index": 200, "date": "2025-06-21",
                    "power_mw": 10, "capacity_mwh": 40},
                   checks={"3情景": lambda b: len(b["scenarios"]) == 3,
                           "有平衡表": lambda b: len(b["balance"]) >= 10})
        await call(c, "1-日前", "日前优化(挂绿电)", "post", "/electricity/coordination/optimize",
                   {"green_curve": gc["green_ratio"]},
                   checks={"省钱≥0": lambda b: b["metrics"]["savings_yuan"] >= 0,
                           "24时段": lambda b: len(b["periods"]) == 24,
                           "绿电消纳不降": lambda b:
                           b["metrics"]["green_share_after_pct"] >= b["metrics"]["green_share_before_pct"] - 1e-9})

        await call(c, "2-当日", "DR六环节", "get", "/electricity/dr/stages",
                   checks={"6环": lambda b: len(b["stages"]) == 6})
        await call(c, "2-当日", "DR邀约演练", "post", "/electricity/dr/run",
                   {"start_hour": 18, "end_hour": 20, "requested_mw": 5, "event_day_index": 200},
                   checks={"6门齐全": lambda b: len(b["stage_gates"]) == 6,
                           "有调度结果": lambda b: len(b["dispatch"]) >= 5})
        await call(c, "2-当日", "滚动回测证据", "get", "/electricity/rolling/evidence",
                   checks={"0胜率": lambda b: b["scheduled_replan_winrate_pct"] == 0,
                           "41天": lambda b: b["days"] == 41})
        await call(c, "2-当日", "日内滚动演练", "post", "/electricity/rolling/demo",
                   checks={"跑赢死守": lambda b: b["savings_yuan"]["rolling_beats_dayahead"] > 0,
                           "0违规": lambda b: b["safety_violation_count"] == 0,
                           "5轮": lambda b: len(b["roll_log"]) == 5})

        await call(c, "3-月底", "结算模板11科目", "get", "/electricity/settlement/template",
                   checks={"11项": lambda b: len(b["template_items"]) == 11,
                           "7类": lambda b: len(b["categories"]) == 7})
        await call(c, "3-月底", "结算复盘demo", "post", "/electricity/settlement/demo",
                   checks={"有总评": lambda b: b["verdict"] in ("pass", "warn", "fail", "fully_reconciled", "mismatch"),
                           "有优化复盘": lambda b: len(b["optimization_review"]) >= 3})
        await call(c, "3-月底", "官方碳因子", "get", "/electricity/carbon-billing/factors",
                   checks={"30省": lambda b: len(b["provinces"]) == 30,
                           "内蒙古0.6849": lambda b:
                           any(p["name"] == "内蒙古" and abs(p["factor_kgco2_per_kwh"] - 0.6849) < 1e-6
                               for p in b["provinces"])})
        await call(c, "3-月底", "碳账单demo", "post", "/electricity/carbon-billing/demo",
                   checks={"位置法≥市场法": lambda b:
                           b["totals"]["location_based_t"] >= b["totals"]["market_based_t"] - 1e-6,
                           "3租户": lambda b: len(b["tenants"]) == 3})
        await call(c, "3-月底", "碳账单(广东两租户)", "post", "/electricity/carbon-billing/build",
                   {"province": "广东", "carbon_price_yuan_per_t": 90, "tenants": [
                       {"name": "A", "energy_kwh": 1_000_000, "green_kwh": 200_000, "certified": True},
                       {"name": "B", "energy_kwh": 500_000}]},
                   checks={"广东0.4403": lambda b: abs(b["factor_kgco2_per_kwh"] - 0.4403) < 1e-6})
        await call(c, "3-月底", "节能政策口径", "get", "/electricity/energy-review/policy",
                   checks={"4份政策": lambda b: len(b["refs"]) == 4,
                           "9阈值": lambda b: len(b["thresholds"]) == 9})
        await call(c, "3-月底", "节能审查8亿kWh", "post", "/electricity/energy-review/check",
                   {"annual_electricity_kwh": 8e8, "pue": 1.22, "green_share_pct": 85,
                    "in_national_hub": True, "rack_rate_pct": 65},
                   checks={"省级": lambda b: b["authority"]["level"] == "provincial",
                           "须碳评": lambda b: b["authority"]["carbon_evaluation_required"],
                           "98320吨标煤": lambda b: abs(b["annual_tce"] - 98320) < 1,
                           "7项检查": lambda b: len(b["checks"]) == 7})
        await call(c, "3-月底", "绿证台账demo", "post", "/electricity/green-cert/demo",
                   checks={"2证书": lambda b: len(b["certificates"]) == 2,
                           "3租户覆盖": lambda b: len(b["coverage"]["tenants"]) == 3,
                           "C有缺口": lambda b:
                           any(t["verdict"] != "covered" for t in b["coverage"]["tenants"])})

        await call(c, "4-平台", "模型目录", "get", "/models", checks={"非空": lambda b: len(b) >= 1})
        await call(c, "4-平台", "电网区域", "get", "/signals/regions", checks={"有区域": lambda b: len(b["regions"]) >= 1})
        await call(c, "4-平台", "碳日历周", "get", "/signals/calendar?region=CN_NORTH&date=2026-09-09",
                   checks={"7天": lambda b: len(b["days"]) == 7})
        await call(c, "4-平台", "RL状态", "get", "/rl/status", checks={"有模式": lambda b: "mode" in b})
        await call(c, "4-平台", "AI法案合规", "get", "/compliance/ai-act", checks={"非空": lambda b: len(b) >= 1})
        await call(c, "4-平台", "飞书7智能体", "get", "/electricity/feishu/agents",
                   checks={"7个": lambda b: len(b["agents"]) == 7})
        await call(c, "4-平台", "工作台总览", "get", "/electricity/workbench", checks={"非空": lambda b: len(b) >= 1})
        await call(c, "4-平台", "价格分析", "get", "/electricity/price", checks={"200": lambda b: True})
        await call(c, "4-平台", "负荷调度", "get", "/electricity/load", checks={"200": lambda b: True})
        await call(c, "4-平台", "交易策略", "get", "/electricity/strategy", checks={"200": lambda b: True})
        await call(c, "4-平台", "绿电概览", "get", "/electricity/green", checks={"200": lambda b: True})
        await call(c, "4-平台", "需求响应概览", "get", "/electricity/demand-response", checks={"200": lambda b: True})
        await call(c, "4-平台", "结算概览", "get", "/electricity/settlement", checks={"200": lambda b: True})

        await call(c, "5-异常", "day_index过早", "get",
                   "/electricity/forecast/load?source=google&day_index=2", expect=422)
        await call(c, "5-异常", "未知负荷源", "get",
                   "/electricity/forecast/load?source=mars&day_index=200", expect=422)  # 修复后未知源=422
        await call(c, "5-异常", "滚动序列不等长", "post", "/electricity/rolling/replay",
                   {"prices_da": [0.4] * 24, "rigid_fc": [80.0] * 23, "flex_fc": [12.0] * 24,
                    "green_fc": [0.5] * 24, "rigid_real": [80.0] * 24, "flex_real": [12.0] * 24,
                    "green_real": [0.5] * 24}, expect=422)
        await call(c, "5-异常", "未知省份", "post", "/electricity/carbon-billing/build",
                   {"province": "火星省", "tenants": [{"name": "A", "energy_kwh": 1}]}, expect=422)
        await call(c, "5-异常", "节能缺字段", "post", "/electricity/energy-review/check",
                   {"pue": 1.2}, expect=422)
        await call(c, "5-异常", "储能负功率", "post", "/electricity/storage/plan",
                   {"power_mw": -5}, expect=422)
        await call(c, "5-异常", "超容量必拦截", "post", "/electricity/safety/review",
                   {"electrical": {"total_load_mw": [130.0] * 24, "supply_capacity_mw": 100.0}},
                   checks={"出block": lambda b: b["verdict"] == "block" or
                           any(x.get("level") == "block" for x in b["checks"])})

    passed = sum(1 for s in steps if s["ok"])
    failed = [s for s in steps if not s["ok"]]
    summary = {"total": len(steps), "passed": passed, "failed": len(failed),
               "fail_names": [f"{s['phase']}/{s['name']}" for s in failed],
               "total_ms": sum(s["ms"] for s in steps)}
    RESULT_PATH.write_text(json.dumps({"summary": summary, "steps": steps}, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    print("\n===== 汇总 =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
