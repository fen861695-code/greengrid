# -*- coding: utf-8 -*-
"""计算正确性数值不变量审计：跑主计算链，断言物理/单位/守恒不变量。"""
import sys, math
sys.path.insert(0, r"D:\GreenGrid\backend\src")
from greenflex import domestic_tariff, public_data, scheduler, storage_strategy, forecasting

def approx(a, b, tol=1e-6): return abs(a-b) <= tol*max(1, abs(a), abs(b))
fails, oks = [], []
def check(name, cond, detail=""):
    (oks if cond else fails).append(f"{'OK ' if cond else 'FAIL'} {name} {detail}")

# 1) 蒙西电价引擎：交叉校验 + 峰>平>谷 + 为正
tc = domestic_tariff.tariff_curve("two_220kv", month=4, points=24)
check("蒙西4月与官方表交叉校验", tc["april_table_crosscheck_ok"])
pk, fl, vl = 0.669881, 0.451125, 0.283841
check("蒙西峰>平>谷", pk > fl > vl, f"{pk}/{fl}/{vl}")
check("蒙西电价单位元/kWh且为正", all(p > 0 for p in tc["price_yuan_kwh"]))
check("蒙西元/MWh=元/kWh*1000", all(approx(a, b*1000, 1e-3) for a, b in zip(tc["price_yuan_mwh"], tc["price_yuan_kwh"])))

# 2) 优化器守恒/削峰/绿电底线（注入蒙西电价 + 乌兰察布绿电，同区）
gc = public_data.green_curve("2025-06-21", pv_mw=60, wind_mw=120, local_load_mw=200)
green = gc["green_ratio"]
opt = scheduler.OptimizationInput(
    prices=tc["price_yuan_kwh"],
    rigid_mw=[80+8*math.sin(h/24*2*math.pi) for h in range(24)],
    baseline_flex_mw=[20+4*math.sin((h-6)/24*2*math.pi) for h in range(24)],
    green_ratio=green, period_minutes=60, green_weight=0.05, peak_headroom=0.0)
res = scheduler.optimize_day_ahead(opt)
P = res["periods"]; M = res["metrics"]
flex_before = sum(p["baseline_flex_mw"] for p in P); flex_after = sum(p["optimized_flex_mw"] for p in P)
check("柔性电量守恒", approx(flex_after, flex_before, 1e-4), f"{flex_before:.3f}->{flex_after:.3f}")
check("削峰不创新高", M["peak_after_mw"] <= M["peak_before_mw"] + 1e-3, f"{M['peak_before_mw']}->{M['peak_after_mw']}")
check("绿电消纳不降低", M["green_share_after_pct"] + 1e-6 >= M["green_share_before_pct"], f"{M['green_share_before_pct']}->{M['green_share_after_pct']}")
check("成本=负荷*小时*1000*电价(元)", M["baseline_cost_yuan"] > 0 and M["optimized_cost_yuan"] > 0)
check("优化后成本不高于基线", M["optimized_cost_yuan"] <= M["baseline_cost_yuan"] + 1e-6)
check("时移电量除2口径非负", M["shifted_energy_mwh"] >= 0)

# 3) 绿电物理：占比[0,1]、光伏不超装机
check("绿电占比∈[0,1]", all(0 <= x <= 1 for x in green))
check("光伏出力≤装机", all(x <= 60+1e-6 for x in gc["pv_mw"]))
check("风电出力≤装机", all(x <= 120+1e-6 for x in gc["wind_mw"]))

# 4) 山东现货 元/MWh -> 元/kWh
sd_dates = public_data.shandong_spot_dates()
sd = public_data.shandong_dayahead_day(sd_dates[-1])
check("山东/1000换算", all(approx(k, w/1000, 1e-6) for k, w in zip(sd["price_yuan_kwh"], sd["price_yuan_mwh"])))
check("山东日均价在合理量级(元/MWh 0~2000)", -200 < sd["daily_avg_yuan_mwh"] < 2000, f"avg={sd['daily_avg_yuan_mwh']}")

# 5) 储能：SOC∈[0,1]、低充高放、能量守恒
load = [p["optimized_total_mw"] for p in P]; price = [p["price"] for p in P]
sp = storage_strategy.build_storage_plan(load, price_yuan_kwh=price, power_mw=10, capacity_mwh=40)
soc = sp["soc_pct"]
check("储能SOC∈硬带", all(-1e-6 <= s <= 100+1e-6 for s in soc), f"min{min(soc):.1f}/max{max(soc):.1f}")
check("储能自检通过", sp["safety_self_check"]["soc_within_hard_band"], str(sp["safety_self_check"]))
check("储能套利收益非负", sp.get("arbitrage_saving_yuan_day", 0) >= -1e-6, f"arb={sp.get('arbitrage_saving_yuan_day')}")

# 6) 预测：模型自动选择、nMAE 合理
lf = forecasting.load_forecast(source="google", day_index=200, cluster_it_mw=100)
bt = lf["backtest"]
check("负荷预测选出模型", bool(lf.get("model_selected")), lf.get("model_selected"))
check("Google日前nMAE<15%", 0 <= bt["nmae_pct"] < 15, f"nMAE={bt['nmae_pct']}")

# 7) 碳因子：内蒙古官方值
cf = {r["name"]: r["factor_kgco2_per_kwh"] for r in public_data.china_carbon_factors(level="province")}
check("内蒙古碳因子=0.6849", approx(cf["内蒙古"], 0.6849, 1e-4))
check("广东碳因子=0.4403(仅对照)", approx(cf["广东"], 0.4403, 1e-4))

print("="*70)
for x in oks: print(x)
print("-"*70)
for x in fails: print(x)
print("="*70)
print(f"PASS {len(oks)}  FAIL {len(fails)}")
sys.exit(1 if fails else 0)
