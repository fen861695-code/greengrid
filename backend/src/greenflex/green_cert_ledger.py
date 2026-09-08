"""绿证（GEC）买入—持有—核销台账与抵扣覆盖核查（第二批第 10 项）。

绿证是数据中心声明"用了绿电"、在碳账单市场法下做零碳抵扣的唯一凭证。
本模块把绿证全生命周期记成台账，并守住三条硬规矩：
1. 1 张绿证 = 1 MWh = 1000 kWh 可再生能源电量；
2. 一证一核销：核销（retire）后才算真正被消费，未核销的持有量不得用于抵扣；
3. 同一证书不得重复核销、核销不得超过买入量；租户申报的绿电量必须有
   已核销证书覆盖，否则就是"无凭证绿电"，市场法碳账单不予抵扣（与 carbon_billing 闭环）。

政策依据：
* 《关于做好可再生能源绿色电力证书全覆盖工作 促进可再生能源电力消费的通知》
  （发改能源〔2023〕1044号）：风电、光伏等可再生能源发电全覆盖核发绿证，
  1 个绿证对应 1000 kWh，绿证一证一核销，核销后不得再次交易；
* 《关于推动可再生能源绿色电力证书交易 做好绿色电力环境价值核算的通知》等配套规则。
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

KWH_PER_CERT = 1000  # 1 张绿证 = 1 MWh = 1000 kWh


class GreenCertError(ValueError):
    """绿证台账输入或核销不合法。"""


def _num(v: Any, name: str) -> float:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        raise GreenCertError(f"{name} 必须是数字")
    if v < 0:
        raise GreenCertError(f"{name} 不能为负")
    return float(v)


def build_ledger(
    purchases: list[dict[str, Any]],
    retirements: list[dict[str, Any]],
) -> dict[str, Any]:
    """汇总买入/核销记录，逐证书算持有余额并做守恒校验。

    purchase: cert_id/source/volume_mwh/buy_date(/note)
    retirement: cert_id/tenant/period/volume_mwh/retire_date(/purpose)
    """
    bought: dict[str, dict[str, Any]] = {}
    for p in purchases:
        cid = str(p.get("cert_id", "")).strip()
        if not cid:
            raise GreenCertError("买入记录缺少 cert_id")
        vol = _num(p.get("volume_mwh"), f"{cid} 买入量")
        if vol <= 0:
            raise GreenCertError(f"{cid} 买入量必须大于 0")
        if cid in bought:
            raise GreenCertError(f"证书 {cid} 重复买入登记")
        bought[cid] = {
            "volume_mwh": vol,
            "retired_mwh": 0.0,
            "source": p.get("source", "unknown"),
            "buy_date": p.get("buy_date"),
            "note": p.get("note"),
        }

    ret_rows: list[dict[str, Any]] = []
    for r in retirements:
        cid = str(r.get("cert_id", "")).strip()
        if cid not in bought:
            raise GreenCertError(f"核销记录引用了未买入的证书 {cid}")
        vol = _num(r.get("volume_mwh"), f"{cid} 核销量")
        if vol <= 0:
            raise GreenCertError(f"{cid} 核销量必须大于 0")
        bought[cid]["retired_mwh"] += vol
        if bought[cid]["retired_mwh"] > bought[cid]["volume_mwh"] + 1e-9:
            raise GreenCertError(
                f"证书 {cid} 累计核销 {bought[cid]['retired_mwh']:.2f} MWh "
                f"超过买入 {bought[cid]['volume_mwh']:.2f} MWh（一证一核销，禁止重复声明）"
            )
        ret_rows.append({**r, "volume_mwh": vol})

    cert_rows = []
    total_buy = total_ret = 0.0
    for cid, b in bought.items():
        held = b["volume_mwh"] - b["retired_mwh"]
        total_buy += b["volume_mwh"]
        total_ret += b["retired_mwh"]
        cert_rows.append(
            {
                "cert_id": cid,
                "source": b["source"],
                "buy_date": b["buy_date"],
                "purchased_mwh": round(b["volume_mwh"], 3),
                "retired_mwh": round(b["retired_mwh"], 3),
                "held_mwh": round(held, 3),
                "status": "held" if held > 1e-9 else "retired",
            }
        )

    # 按租户/周期汇总已核销量
    by_tenant_period: dict[tuple[str, str], float] = defaultdict(float)
    by_tenant: dict[str, float] = defaultdict(float)
    for r in ret_rows:
        tenant = str(r.get("tenant", "未指定租户"))
        period = str(r.get("period", "未指定周期"))
        by_tenant_period[(tenant, period)] += r["volume_mwh"]
        by_tenant[tenant] += r["volume_mwh"]

    return {
        "certificates": cert_rows,
        "retirements": ret_rows,
        "totals": {
            "purchased_mwh": round(total_buy, 3),
            "retired_mwh": round(total_ret, 3),
            "held_mwh": round(total_buy - total_ret, 3),
            "purchased_certs": round(total_buy),
            "retired_certs": round(total_ret),
            "held_certs": round(total_buy - total_ret),
        },
        "retired_by_tenant_mwh": {k: round(v, 3) for k, v in by_tenant.items()},
        "policy_ref": "发改能源〔2023〕1044号：1张绿证=1000kWh，一证一核销，核销后不得再次交易",
    }


def coverage_check(
    ledger: dict[str, Any],
    claims: dict[str, float],
    period: str | None = None,
) -> dict[str, Any]:
    """核对各租户"申报绿电量(kWh)"是否被已核销绿证覆盖。"""
    rows = []
    total_claim = total_covered = 0.0
    for tenant, claim_kwh in claims.items():
        claim = _num(claim_kwh, f"{tenant} 申报绿电量")
        retired_mwh = ledger["retired_by_tenant_mwh"].get(tenant, 0.0)
        retired_kwh = retired_mwh * KWH_PER_CERT
        covered = min(claim, retired_kwh)
        shortfall = max(0.0, claim - retired_kwh)
        pct = (covered / claim * 100) if claim > 0 else 100.0
        rows.append(
            {
                "tenant": tenant,
                "claimed_green_kwh": round(claim, 1),
                "retired_cert_kwh": round(retired_kwh, 1),
                "covered_kwh": round(covered, 1),
                "shortfall_kwh": round(shortfall, 1),
                "coverage_pct": round(pct, 2),
                "verdict": "covered" if shortfall <= 1e-6 else "shortfall",
                "advice": "已核销证书覆盖，市场法可零碳抵扣"
                if shortfall <= 1e-6
                else "申报绿电缺绿证支撑，缺口部分市场法不予抵扣（需补买并核销绿证/绿电合同）",
            }
        )
        total_claim += claim
        total_covered += covered
    overall_pct = (total_covered / total_claim * 100) if total_claim > 0 else 100.0
    return {
        "period": period,
        "tenants": rows,
        "totals": {
            "claimed_kwh": round(total_claim, 1),
            "covered_kwh": round(total_covered, 1),
            "shortfall_kwh": round(total_claim - total_covered, 1),
            "coverage_pct": round(overall_pct, 2),
        },
        "all_covered": all(r["verdict"] == "covered" for r in rows) if rows else True,
    }


def demo_ledger() -> dict[str, Any]:
    """公开数据演练：与第9项碳账单 demo 同口径（租户C 故意无核销证书）。"""
    purchases = [
        {
            "cert_id": "GEC-WIND-2025-0001",
            "source": "wind",
            "volume_mwh": 10400,
            "buy_date": "2025-06-30",
            "note": "乌兰察布风电绿证批次1",
        },
        {
            "cert_id": "GEC-PV-2025-0002",
            "source": "solar",
            "volume_mwh": 6250,
            "buy_date": "2025-06-30",
            "note": "乌兰察布光伏绿证批次2",
        },
    ]
    retirements = [
        {
            "cert_id": "GEC-WIND-2025-0001",
            "tenant": "租户A·在线推理",
            "period": "2025-06",
            "volume_mwh": 10380,
            "retire_date": "2025-07-05",
            "purpose": "6月市场法碳账单抵扣",
        },
        {
            "cert_id": "GEC-PV-2025-0002",
            "tenant": "租户B·离线训练",
            "period": "2025-06",
            "volume_mwh": 6230,
            "retire_date": "2025-07-05",
            "purpose": "6月市场法碳账单抵扣",
        },
    ]
    ledger = build_ledger(purchases, retirements)
    # A/B 申报绿电与已核销匹配；C 申报了绿电但没买证/核销 → 暴露缺口
    claims = {
        "租户A·在线推理": 10_380_000.0,
        "租户B·离线训练": 6_230_000.0,
        "租户C·渲染批处理": 4_152_000.0,
    }
    coverage = coverage_check(ledger, claims, period="2025-06")
    ledger["coverage"] = coverage
    ledger["lineage"] = "simulated_demo"
    ledger["demo_note"] = (
        "绿证批次与租户均为演示；租户C 故意只申报绿电但未买入/核销绿证，以演示抵扣缺口"
    )
    return ledger
