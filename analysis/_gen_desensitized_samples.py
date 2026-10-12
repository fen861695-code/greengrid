# -*- coding: utf-8 -*-
"""生成 4 份最低程度脱敏样例 CSV，并用真实导入器 parse_csv 验证可导入。"""
import io, os, math, sys, csv
TPL = r"D:\GreenGrid\docs\数据模板"
os.makedirs(TPL, exist_ok=True)

def w(name, rows):
    p = os.path.join(TPL, name)
    with io.open(p, "w", encoding="utf-8", newline="") as f:
        cw = csv.writer(f)
        cw.writerows(rows)
    print("written", name, len(rows)-1, "rows")

# ---------- 1) 机房负荷曲线：1天96点(15min)，数值原样、无任何身份列 ----------
rows = [["timestamp", "total_mw", "it_mw", "cooling_mw", "pue"]]
for q in range(96):
    h = q / 4.0
    it = 9.6 + 0.9 * math.sin((h - 9) / 24 * 2 * math.pi) + (0.5 if 9 <= h <= 22 else 0)
    cool = 1.55 + 0.85 * max(0, math.sin((h - 14) / 24 * 2 * math.pi))  # 午后制冷偏高
    aux = 0.35
    total = it + cool + aux
    pue = total / it
    ts = f"2026-08-18 {int(h):02d}:{int((h % 1) * 60):02d}"
    rows.append([ts, round(total, 3), round(it, 3), round(cool, 3), round(pue, 3)])
w("脱敏样例_机房负荷曲线.csv", rows)

# ---------- 2) 电价曲线：1天96点，峰谷平真实形态，数值原样 ----------
def mengxi_price(h):
    # 大风季工商业两部制电度价（元/kWh）：谷0.283841 平0.451125 峰0.669881
    if 23 <= h or h < 7: return 0.283841
    if (7 <= h < 9) or (11 <= h < 17) or (21 <= h < 23): return 0.451125
    return 0.669881
rows = [["timestamp", "price_yuan_kwh", "green_ratio", "carbon_intensity"]]
for q in range(96):
    h = q / 4.0
    price = mengxi_price(h)
    green = min(0.85, max(0.12, 0.30 + 0.42 * max(0, math.sin((h - 13) / 24 * 2 * math.pi))))
    carbon = round(0.6849 * (1 - 0.45 * green), 4)  # 绿电越高碳强度越低
    ts = f"2026-08-18 {int(h):02d}:{int((h % 1) * 60):02d}"
    rows.append([ts, round(price, 4), round(green, 3), carbon])
w("脱敏样例_电价曲线.csv", rows)

# ---------- 3) 算力任务清单：任务顺序编号、只留任务大类，无业务/人员/主机 ----------
rows = [["task_id", "task_type", "power_mw", "gpu_count", "duration_hours",
         "deadline_hours", "interruptible", "earliest_hour", "latest_hour"]]
tasks = [
    ("离线训练", 2.0, 256, 6, 24, "是", 0, 23),
    ("在线推理", 0.5, 64, 24, 0, "否", 0, 24),
    ("批处理", 1.2, 128, 2, 8, "是", 2, 18),
    ("离线训练", 1.6, 192, 4, 12, "是", 0, 20),
    ("渲染", 0.8, 96, 3, 10, "是", 1, 19),
    ("在线推理", 0.4, 48, 24, 0, "否", 0, 24),
    ("批处理", 1.0, 128, 1.5, 6, "是", 3, 17),
    ("离线训练", 2.2, 256, 8, 30, "是", 0, 23),
    ("批处理", 0.6, 64, 2, 8, "是", 0, 22),
    ("离线训练", 1.4, 160, 5, 18, "是", 0, 21),
    ("在线推理", 0.45, 48, 24, 0, "否", 0, 24),
    ("渲染", 0.7, 80, 2.5, 9, "是", 2, 20),
]
for i, t in enumerate(tasks, 1):
    rows.append([f"T{i:04d}", *t])
w("脱敏样例_算力任务清单.csv", rows)

# ---------- 4) 月度结算单：科目枚举固定，金额为样例，无户号/对手方 ----------
rows = [["category", "category_zh", "item", "system_estimate_yuan", "bill_amount_yuan", "note"]]
settle = [
    ("energy_charge", "电量电费(尖/峰/平/谷分时)", "尖峰电量电费", "", 4120000, ""),
    ("energy_charge", "电量电费(尖/峰/平/谷分时)", "高峰电量电费", "", 9860000, ""),
    ("energy_charge", "电量电费(尖/峰/平/谷分时)", "平段电量电费", "", 7340000, ""),
    ("energy_charge", "电量电费(尖/峰/平/谷分时)", "低谷电量电费", "", 3180000, ""),
    ("demand_charge", "基本(需量/容量)电费", "最大需量电费", "", 1260000, ""),
    ("power_factor_charge", "力调电费", "功率因数调整", "", -38000, "奖励为负"),
    ("green_trade", "绿电/绿证交易", "绿电溢价+绿证", "", 264000, ""),
    ("dr_compensation", "需求响应补偿", "削峰2次+填谷1次", "", -400000, "补偿冲减电费"),
    ("surcharge", "政府性基金及附加", "基金附加", "", 512000, ""),
    ("other", "其他", "其他费用", "", 46000, ""),
]
rows.extend(settle)
w("脱敏样例_月度结算单.csv", rows)

# ---------- 用真实导入器验证前 3 个域可被系统解析 ----------
sys.path.insert(0, r"D:\GreenGrid\backend\src")
from greenflex.data_import import parse_csv
for domain, fn in [
    ("load_curve", "脱敏样例_机房负荷曲线.csv"),
    ("price_curve", "脱敏样例_电价曲线.csv"),
    ("workload", "脱敏样例_算力任务清单.csv"),
]:
    text = io.open(os.path.join(TPL, fn), encoding="utf-8").read()
    r = parse_csv(domain, text)
    print(f"[VERIFY] {domain}: parsed={len(r.records)} errors={len(r.errors)} cols={r.mapped_columns}")
    assert len(r.records) > 0 and not r.errors, (domain, r.errors)
print("ALL SAMPLES IMPORTABLE")
