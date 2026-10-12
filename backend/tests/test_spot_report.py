"""国内现货日报自动接入器测试（收件箱解析/换算/聚合/端点）。"""

from __future__ import annotations

import pytest

from greenflex import spot_report


@pytest.fixture
def inbox(monkeypatch, tmp_path):
    monkeypatch.setattr(spot_report, "INBOX_DIR", tmp_path)
    return tmp_path


def _write(path, text, enc="utf-8"):
    path.write_bytes(text.encode(enc))


def test_parse_hourly_csv_mwh(inbox):
    f = inbox / "广东现货日前电价_2026-09-09.csv"
    lines = ["时刻,日前价格(元/MWh)"]
    for h in range(24):
        lines.append(f"{h + 1:02d}:00,{300 + h}")
    _write(f, "\n".join(lines))
    s = spot_report.parse_report(f)
    assert s.province == "广东"
    assert s.date == "2026-09-09"
    assert len(s.price_yuan_kwh) == 24
    # 元/MWh -> 元/kWh
    assert abs(s.price_yuan_kwh[0] - 0.300) < 1e-9
    assert s.granularity == "hourly24"


def test_parse_15min_aggregates_to_hourly(inbox):
    f = inbox / "山东_20260114.csv"
    lines = ["时刻,日前出清电价"]
    for q in range(96):
        hh, mm = divmod(q, 4)
        # 小时末口径：00:15..01:00 属第 0 小时
        clock_h = hh + (1 if mm == 3 else 0)
        minute = (mm + 1) * 15 if mm < 3 else 0
        lines.append(f"{clock_h:02d}:{minute:02d},400")
    _write(f, "\n".join(lines))
    s = spot_report.parse_report(f)
    assert len(s.price_yuan_kwh) == 24
    assert all(abs(v - 0.4) < 1e-9 for v in s.price_yuan_kwh)
    assert s.raw_points == 96
    assert s.granularity == "q15_96"


def test_gbk_encoding_and_kwh(inbox):
    f = inbox / "mengxi.csv"
    lines = ["时间,日前统一结算点电价(元/kWh)"] + [f"{h:02d}:00,0.45" for h in range(24)]
    _write(f, "\n".join(lines), enc="gbk")
    s = spot_report.parse_report(f)
    assert len(s.price_yuan_kwh) == 24
    assert abs(s.price_yuan_kwh[10] - 0.45) < 1e-9


def test_bad_file_raises(inbox):
    f = inbox / "bad.csv"
    _write(f, "随便,乱填\nfoo,bar\nbaz,qux")
    with pytest.raises(spot_report.SpotReportError):
        spot_report.parse_report(f)


def test_scan_inbox_tolerates_bad_file(inbox):
    _write(
        inbox / "ok_广东_2026-09-01.csv",
        "时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,300" for h in range(24)),
    )
    _write(inbox / "bad.csv", "a,b\nx,y")
    files = spot_report.scan_inbox()
    assert len(files) == 2
    by = {f["filename"]: f for f in files}
    assert by["ok_广东_2026-09-01.csv"]["ok"] is True
    assert by["bad.csv"]["ok"] is False and "error" in by["bad.csv"]


def test_newest_usable(inbox):
    _write(
        inbox / "a_2026-09-01.csv",
        "时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,300" for h in range(24)),
    )
    s = spot_report.newest_usable()
    assert s is not None and len(s.price_yuan_kwh) == 24


def test_fetch_rejects_non_http(inbox):
    with pytest.raises(spot_report.SpotReportError):
        spot_report.fetch_report("file:///etc/passwd")


async def test_spot_endpoints_roundtrip(api_client, inbox):
    # 先空
    r = await api_client.get("/api/v1/electricity/spot/inbox")
    assert r.status_code == 200 and r.json()["files"] == []
    # 放一份再扫描
    (inbox / "广东_2026-09-09.csv").write_bytes(
        ("时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,{300 + h}" for h in range(24))).encode()
    )
    r = await api_client.get("/api/v1/electricity/spot/inbox")
    assert r.json()["files"][0]["ok"] is True
    # 载入
    r = await api_client.post(
        "/api/v1/electricity/spot/apply", json={"filename": "广东_2026-09-09.csv"}
    )
    assert r.status_code == 200
    assert r.json()["meta"]["points"] == 24


async def test_spot_apply_missing_422(api_client, inbox):
    r = await api_client.post("/api/v1/electricity/spot/apply", json={"filename": "nope.csv"})
    assert r.status_code == 422


async def test_autopilot_inbox_price_source(api_client, inbox):
    (inbox / "广东_2026-09-09.csv").write_bytes(
        ("时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,{300 + h}" for h in range(24))).encode()
    )
    r = await api_client.post(
        "/api/v1/electricity/autopilot/run",
        json={"forecast_date": "2025-06-21", "price_source": "inbox"},
    )
    assert r.status_code == 200
    opt = next(s for s in r.json()["stages"] if s["key"] == "optimize")
    assert "现货日报" in opt["detail"]


def test_price_only_import_does_not_zero_cost():
    """回归：只载入电价、未载负荷时，负荷用示例兜底，成本不得为 0。"""
    from greenflex import scheduler
    from greenflex.data_sources import registry

    records = [
        {"timestamp": f"2026-01-14 {h:02d}:00", "price_yuan_kwh": 0.3 + h * 0.004}
        for h in range(24)
    ]
    registry.mark_imported(
        "price_curve",
        records,
        source_file="t",
        updated_at="2026-01-14T00:00:00",
        source="public",
    )
    try:
        result = scheduler.run_day_ahead()
        assert result["source"] == "live+sample"
        assert result["metrics"]["baseline_cost_yuan"] > 0
        assert result["metrics"]["optimized_cost_yuan"] > 0
    finally:
        registry.reset_domain("price_curve")


def test_fetch_passes_login_cookie(monkeypatch, inbox):
    """带登录态 Cookie 下载：请求头必须带上 Cookie/Referer，内容落盘并解析。"""
    captured = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return (
                "时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,300" for h in range(24))
            ).encode()

    def _fake_urlopen(req, timeout=30):
        captured["cookie"] = req.headers.get("Cookie")
        captured["referer"] = req.headers.get("Referer")
        return _Resp()

    monkeypatch.setattr(spot_report.urllib.request, "urlopen", _fake_urlopen)
    info = spot_report.fetch_report(
        "https://example.local/gd.csv",
        cookie="SID=abc123",
        referer="https://example.local/login",
    )
    assert captured["cookie"] == "SID=abc123"
    assert captured["referer"] == "https://example.local/login"
    assert info["points"] == 24
