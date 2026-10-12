"""国内电力现货日报自动接入器（零新依赖）。

解决的问题：广东/蒙西等省级电力交易中心的日前现货 96 点曲线，没有稳定公开
API（官网有反爬、公众号多为图片），但市场主体账户可以导出 CSV/Excel，行业
媒体也会转载数据文件。本模块提供三条可自动化的落地通道：

  1. 收件箱解析（最稳）：把每天的日报文件（.csv/.xlsx）丢进
     public_data/prices/spot_inbox/，本模块自动识别省份/日期/列，归一化成
     24 或 96 点、统一为 元/kWh；前端一键载入，或让自动驾驶直接用最新一份。
  2. 直链下载：拿到文件直链（交易中心/媒体/企业内网）后 fetch_report 下载，
     带浏览器 UA；被 WAF 拦截时如实报错，不伪造数据。
  3. 定时：配合 Windows 任务计划/服务器 cron 周期调用，实现无人值守。

支持模糊列名（时刻/时间/时段 + 日前价格/日前出清电价/统一结算点电价等）、
15 分钟 96 点自动聚合到小时 24 点（小时末口径，与山东加载器一致）、
元/MWh 与 元/kWh 自动换算。
"""

from __future__ import annotations

import csv
import io as _io
import re
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

PUBLIC_ROOT = Path(__file__).resolve().parents[3] / "public_data"
INBOX_DIR = PUBLIC_ROOT / "prices" / "spot_inbox"
_SUPPORTED = {".csv", ".xlsx"}

_TIME_KEYS = ("时刻", "时间", "时段", "time", "点")
_PRICE_KEYS = (
    "日前价格",
    "日前出清",
    "日前电价",
    "日前统一",
    "统一结算点电价",
    "日前市场",
    "dayahead",
    "day_ahead",
    "日前",
)
_DATE_KEYS = ("日期", "date", "交易日")
_PROVINCE_KEYWORDS = {
    "广东": "广东",
    "山东": "山东",
    "蒙西": "蒙西",
    "内蒙古": "蒙西",
    "山西": "山西",
    "浙江": "浙江",
    "江苏": "江苏",
    "甘肃": "甘肃",
    "青海": "青海",
    "宁夏": "宁夏",
    "河北": "河北",
    "南方": "广东",
}
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GreenGrid-SpotIngest/1.0"


class SpotReportError(ValueError):
    """日报文件无法解析或格式不符。"""


@dataclass
class SpotSeries:
    filename: str
    province: str | None
    date: str | None
    price_yuan_kwh: list[float]
    raw_points: int
    granularity: str  # hourly24 / q15_96
    unit: str
    columns: list[str] = field(default_factory=list)

    def to_registry_records(self) -> list[dict[str, object]]:
        n = len(self.price_yuan_kwh)
        date = self.date or "1900-01-01"
        return [
            {
                "timestamp": f"{date} {t:02d}:00",
                "price_yuan_kwh": round(self.price_yuan_kwh[t], 6),
            }
            for t in range(n)
        ]

    @property
    def summary(self) -> dict[str, object]:
        px = self.price_yuan_kwh
        return {
            "province": self.province,
            "date": self.date,
            "points": len(px),
            "granularity": self.granularity,
            "unit": self.unit,
            "min": round(min(px), 4),
            "max": round(max(px), 4),
            "avg": round(sum(px) / len(px), 4),
        }


# ---------- 底层表格读取（csv / xlsx，零依赖） ----------


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_csv(path: Path) -> list[list[str]]:
    text = _decode_bytes(path.read_bytes())
    rows = [r for r in csv.reader(_io.StringIO(text)) if any(c.strip() for c in r)]
    return [[c.strip() for c in r] for r in rows]


def _col_to_letters(idx: int) -> str:
    letters = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _read_xlsx(path: Path) -> list[list[str]]:
    """最小化 XLSX 读取：共享字符串 + 第一张工作表，足够应付导出表。"""
    with zipfile.ZipFile(path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))  # noqa: S314 - 本机自有的 xlsx
            ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            for si in root.findall(f"{ns}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{ns}t")))
        sheet_name = next(
            (
                n
                for n in zf.namelist()
                if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
            ),
            None,
        )
        if sheet_name is None:
            raise SpotReportError("xlsx 内没有工作表")
        root = ET.fromstring(zf.read(sheet_name))  # noqa: S314 - 本机自有的 xlsx
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        out: list[list[str]] = []
        for row in root.iter(f"{ns}row"):
            cells: dict[int, str] = {}
            for c in row.findall(f"{ns}c"):
                ref = c.get("r", "A1")
                col_letters = re.sub(r"[^A-Z]", "", ref)
                col = 0
                for ch in col_letters:
                    col = col * 26 + (ord(ch) - 64)
                col -= 1
                ctype = c.get("t")
                v = c.find(f"{ns}v")
                if ctype == "s" and v is not None and v.text is not None:
                    val = shared[int(v.text)]
                elif ctype == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(f"{ns}t"))
                else:
                    val = v.text if v is not None and v.text is not None else ""
                cells[col] = val
            if cells:
                width = max(cells) + 1
                out.append([cells.get(i, "") for i in range(width)])
        return out


def _load_rows(path: Path) -> list[list[str]]:
    ext = path.suffix.lower()
    if ext == ".csv":
        return _read_csv(path)
    if ext == ".xlsx":
        return _read_xlsx(path)
    raise SpotReportError(f"不支持的文件类型：{ext}（仅 .csv/.xlsx）")


# ---------- 列识别与归一化 ----------


def _match_column(header: list[str], keys: tuple[str, ...]) -> int:
    lowered = [h.strip().lower() for h in header]
    for kw in keys:
        for i, h in enumerate(lowered):
            if kw.lower() in h:
                return i
    return -1


def _parse_hour(time_str: str, hour_end: bool) -> int | None:
    m = re.search(r"(\d{1,2}):(\d{2})", time_str)
    if not m:
        m2 = re.search(r"^\s*(\d{1,2})\s*$", time_str)
        return int(m2.group(1)) if m2 else None
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh == 24 and mm == 0:
        return 23
    if hour_end:
        # 小时末口径：01:00/01:15/01:30/01:45 属于第 0 小时
        return hh - 1 if mm == 0 and hh >= 1 else hh
    # 小时起点口径：00:00..23:00 直接对应第 hh 小时
    return min(hh, 23)


def _is_hour_end(time_strings: list[str]) -> bool:
    """判别时间标签口径：含 24:00 或以 00:15 起步（无 00:00）为小时末，否则小时起点。"""
    joined = [t.strip() for t in time_strings if t.strip()]
    has_2400 = any(re.match(r"^24:00", t) for t in joined)
    has_0000 = any(re.match(r"^0?0:00", t) for t in joined)
    if has_2400:
        return True
    if has_0000:
        return False
    return True


def _detect_date(text: str) -> str | None:
    m = re.search(r"(20\d{2})[-_/.年]?(\d{1,2})[-_/.月]?(\d{1,2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date().isoformat()
        except ValueError:
            return None
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).date().isoformat()
        except ValueError:
            return None
    return None


def _detect_province(text: str) -> str | None:
    for kw, name in _PROVINCE_KEYWORDS.items():
        if kw in text:
            return name
    return None


def parse_report(path: str | Path) -> SpotSeries:
    p = Path(path)
    if not p.exists():
        raise SpotReportError(f"文件不存在：{p.name}")
    rows = _load_rows(p)
    if len(rows) < 2:
        raise SpotReportError("文件没有数据行")

    header_idx, time_col, price_col, date_col = _find_header(rows)
    header = rows[header_idx]
    header_text = " ".join(header)
    unit = (
        "元/kWh"
        if "kwh" in header_text.lower().replace("·", "") or "元/千瓦时" in header_text
        else "元/MWh"
    )

    time_strings = [r[time_col] for r in rows[header_idx + 1 :] if time_col < len(r)]
    hour_end = _is_hour_end(time_strings)
    buckets: dict[int, list[float]] = {}
    file_date = _detect_date(p.name)
    province = _detect_province(p.name + " " + header_text)
    for r in rows[header_idx + 1 :]:
        if price_col >= len(r) or time_col >= len(r):
            continue
        hour = _parse_hour(r[time_col], hour_end)
        try:
            val = float(r[price_col].replace(",", "").strip())
        except (ValueError, AttributeError):
            continue
        if hour is None or not 0 <= hour <= 23:
            continue
        if date_col >= 0 and date_col < len(r) and not file_date:
            file_date = _detect_date(r[date_col])
        buckets.setdefault(hour, []).append(val)

    if not buckets:
        raise SpotReportError("没识别到有效的「时刻 + 日前价格」列，请确认表头与单位")

    raw_points = sum(len(v) for v in buckets.values())
    # 同一小时多个 15 分钟点 -> 取均值
    hourly = [sum(buckets[h]) / len(buckets[h]) for h in range(24) if h in buckets]
    if len(hourly) < 24:
        # 有的表只给交易时段；仍按已有小时返回，但提示不满 24 点
        present = sorted(buckets)
        hourly = [sum(buckets[h]) / len(buckets[h]) for h in present]
    # 单位换算：元/MWh -> 元/kWh；量级兜底（均值>5 基本可判定是 MWh）
    if unit == "元/MWh":
        hourly = [v / 1000.0 for v in hourly]
    elif hourly and sum(hourly) / len(hourly) > 5:
        hourly = [v / 1000.0 for v in hourly]
        unit = "元/MWh(按量级判定)"
    granularity = "q15_96" if raw_points >= 48 else "hourly24"
    return SpotSeries(
        filename=p.name,
        province=province,
        date=file_date,
        price_yuan_kwh=[round(v, 6) for v in hourly],
        raw_points=raw_points,
        granularity=granularity,
        unit=unit,
        columns=[h for h in header if h],
    )


def _find_header(rows: list[list[str]]) -> tuple[int, int, int, int]:
    for idx, row in enumerate(rows[:10]):
        t = _match_column(row, _TIME_KEYS)
        pr = _match_column(row, _PRICE_KEYS)
        if t >= 0 and pr >= 0:
            return idx, t, pr, _match_column(row, _DATE_KEYS)
    raise SpotReportError(
        "没找到时间列和日前价格列（需含“时刻/时间”和“日前价格/日前出清电价”等字样）"
    )


# ---------- 收件箱扫描 / 直链下载 ----------


def ensure_inbox() -> Path:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    return INBOX_DIR


def scan_inbox() -> list[dict[str, object]]:
    ensure_inbox()
    out: list[dict[str, object]] = []
    for p in sorted(INBOX_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.suffix.lower() not in _SUPPORTED:
            continue
        item: dict[str, object] = {
            "filename": p.name,
            "size_kb": round(p.stat().st_size / 1024, 1),
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes"),
            "ok": False,
        }
        try:
            s = parse_report(p)
            item.update({"ok": True, **s.summary})
        except Exception as exc:  # 扫描要对单文件容错
            item["error"] = f"{type(exc).__name__}: {exc}"
        out.append(item)
    return out


def newest_usable() -> SpotSeries | None:
    for meta in scan_inbox():
        if meta.get("ok"):
            return parse_report(INBOX_DIR / str(meta["filename"]))
    return None


def fetch_report(
    url: str,
    save_name: str | None = None,
    cookie: str | None = None,
    referer: str | None = None,
) -> dict[str, object]:
    """下载一份日报。

    反爬说明：412/5 秒盾多为“缺登录态 Cookie 或 JS 挑战”。用本企业市场主体
    账户在浏览器登录后，把该站的 Cookie 串复制进来即可通过（访问的是本账号
    本就有权查看的内容，不做验证码破解/IP 池等违规手段）。若对方是必须执行
    JS 的强挑战，需要改用真实浏览器自动化（见 scripts/）。
    """
    if not url.startswith(("http://", "https://")):
        raise SpotReportError("直链必须以 http(s):// 开头")
    headers = {"User-Agent": _UA, "Accept": "*/*"}
    if cookie:
        headers["Cookie"] = cookie.strip()
    if referer:
        headers["Referer"] = referer.strip()
    req = urllib.request.Request(  # noqa: S310 - 仅允许 http(s)，由操作员显式提供
        url, headers=headers
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - 已限定 http(s)
            raw = resp.read()
    except Exception as exc:
        raise SpotReportError(
            f"下载失败（可能被反爬拦截，需要带登录态/换企业内网直链）：{type(exc).__name__}"
        ) from exc
    name = save_name or url.split("?")[0].rstrip("/").split("/")[-1] or "spot_report"
    if Path(name).suffix.lower() not in _SUPPORTED:
        ctype = ""
        name = name + (".xlsx" if "sheet" in ctype or "excel" in ctype else ".csv")
    target = ensure_inbox() / name
    target.write_bytes(raw)
    series = parse_report(target)
    return {"saved": str(target), **series.summary}
