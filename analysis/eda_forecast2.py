"""EDA 第二轮：验证周期性质、测试混合基线、计算残差分位数（预测区间用）。"""
from __future__ import annotations

import csv
import math
import statistics as st
from pathlib import Path

ROOT = Path(r"D:\GreenGrid\public_data")


def mae(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def load_weather():
    rows = []
    with (ROOT / "weather" / "ulanqab_2025_hourly_archive.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append((r["time"], float(r["shortwave_radiation"]), float(r["wind_speed_100m"])))
    return rows


def wp(v):
    if v < 3 or v >= 25:
        return 0.0
    if v >= 12:
        return 1.0
    return ((v - 3) / 9) ** 3


def main():
    # 1) 验证阿里 168 周期
    for fname in ["Alibaba_CPU_Data_Hourly_1.csv", "Alibaba_CPU_Data_Hourly_2.csv",
                  "GoogleCluster_CPU_Data_Hourly_1.csv"]:
        with (ROOT / "workload" / fname).open(encoding="utf-8") as f:
            vals = [float(r["cpu_load"]) for r in csv.DictReader(f)]
        diffs = [abs(vals[i] - vals[i - 168]) for i in range(168, len(vals))]
        exact = sum(1 for d in diffs if d == 0)
        print(f"{fname}: 168滞后完全相等比例={exact/len(diffs):.3%}, 最大差={max(diffs):.4f}")
        # 24 周期呢
        d24 = [abs(vals[i] - vals[i - 24]) for i in range(24, len(vals))]
        print(f"  24滞后完全相等比例={sum(1 for d in d24 if d==0)/len(d24):.3%}")

    # 2) 绿电：更多日前基线（24h 预测视角，禁止用 1h 持续）
    w = load_weather()
    green = [min(1.0, (60 * max(0.0, min(1.0, ghi / 1000)) * 0.85 + 120 * wp(ws)) / 200)
             for _, ghi, ws in w]
    hod = [int(t[11:13]) for t, _, _ in w]
    mon = [t[:7] for t, _, _ in w]
    n = len(green)

    # 月-小时气候态（全样本，回测时用扩展窗口：只允许用 i 之前的数据）
    def expanding_climo(use_month=True, last_k=None):
        hist: dict = {}
        a, p = [], []
        for i in range(n):
            key = (mon[i], hod[i]) if use_month else hod[i]
            pool = hist.get(key, [])
            if len(pool) >= 7:
                window = pool[-last_k:] if last_k else pool
                a.append(green[i]); p.append(st.mean(window))
            hist.setdefault(key, []).append(green[i])
        return mae(a, p)

    print("\n绿电日前基线 MAE:")
    print(" 月-小时气候态:", round(expanding_climo(True), 4))
    print(" 小时气候态(不分月):", round(expanding_climo(False), 4))
    print(" 月-小时近30天:", round(expanding_climo(True, 30), 4))
    print(" 月-小时近14天:", round(expanding_climo(True, 14), 4))

    # lag24 与气候态混合权重扫描
    hist: dict = {}
    cands = {w_: [] for w_ in (0.0, 0.25, 0.5, 0.75, 1.0)}
    actual = []
    for i in range(n):
        key = (mon[i], hod[i])
        pool = hist.get(key, [])
        if i >= 24 and len(pool) >= 7:
            cl = st.mean(pool)
            actual.append(green[i])
            for w_ in cands:
                cands[w_].append(w_ * green[i - 24] + (1 - w_) * cl)
        hist.setdefault(key, []).append(green[i])
    for w_, preds in cands.items():
        print(f" 混合(lag24权重{w_}): MAE={mae(actual, preds):.4f}")

    # 近3日同时均值
    a, p = [], []
    for i in range(3 * 24, n):
        a.append(green[i])
        p.append(st.mean(green[i - 24:i - 23] + green[i - 48:i - 47] + green[i - 72:i - 71]))
    print(" 近3日同时均值:", round(mae(a, p), 4))

    # 3) 负荷：日前视角混合基线（Google；阿里用168）
    with (ROOT / "workload" / "GoogleCluster_CPU_Data_Hourly_1.csv").open(encoding="utf-8") as f:
        gvals = [float(r["cpu_load"]) for r in csv.DictReader(f)]
    hist2: dict = {}
    cands = {w_: [] for w_ in (0.0, 0.25, 0.5, 0.75, 1.0)}
    act = []
    for i, v in enumerate(gvals):
        pool = hist2.get(i % 24, [])
        if i >= 24 and len(pool) >= 7:
            cl = st.mean(pool)
            act.append(v)
            for w_ in cands:
                cands[w_].append(w_ * gvals[i - 24] + (1 - w_) * cl)
        hist2.setdefault(i % 24, []).append(v)
    print("\nGoogle 负荷日前混合 MAE:")
    for w_, preds in cands.items():
        print(f" lag24权重{w_}: {mae(act, preds):.4f} (nMAE {100*mae(act,preds)/st.mean(gvals):.1f}%)")

    # 4) 选定基线的残差分位数（预测区间）
    def quantiles(xs, qs):
        xs = sorted(xs)
        return [xs[min(len(xs) - 1, int(q * len(xs)))] for q in qs]

    # 绿电：月-小时气候态残差
    hist = {}
    resid = []
    for i in range(n):
        key = (mon[i], hod[i])
        pool = hist.get(key, [])
        if len(pool) >= 7:
            resid.append(green[i] - st.mean(pool))
        hist.setdefault(key, []).append(green[i])
    qs = quantiles(resid, [0.1, 0.25, 0.5, 0.75, 0.9])
    print("\n绿电气候态残差分位 P10/25/50/75/90:", [round(q, 3) for q in qs],
          "std=", round(st.pstdev(resid), 3))

    # Google 负荷：小时气候态残差
    hist2 = {}
    resid2 = []
    for i, v in enumerate(gvals):
        pool = hist2.get(i % 24, [])
        if len(pool) >= 7:
            resid2.append(v - st.mean(pool))
        hist2.setdefault(i % 24, []).append(v)
    qs2 = quantiles(resid2, [0.1, 0.25, 0.5, 0.75, 0.9])
    print("Google负荷残差分位:", [round(q, 3) for q in qs2], "std=", round(st.pstdev(resid2), 3))


if __name__ == "__main__":
    main()
