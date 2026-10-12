"""蒙西（内蒙古电力交易中心）公开信息抓取器——免登录、不绕反爬。

实测结论（2026-09-10）：
- 官网是 www.imptc.com（旧域名 impc.cn 已失效），Vue 单页应用，数据走
  ``/out`` 这个公开 JSON 网关，**不需要登录、没有 WAF 拦截**。
- 公开区只发布通知公告、规则、手册、绿证与汇总信息；每日 96 点日前/实时
  出清曲线属于市场成员信息，在交易技术支持系统内（需市场主体账号 + 人脸
  识别登录），公开区没有。因此：
  - 本模块负责把公开区“能公开的披露文件”自动搜出来、附件下载进现货收件箱；
  - 真正的 96 点日报仍需企业用市场主体账号导出（走 spot_report 的文件投放/
    登录态 Cookie 通道），这里不做任何验证码破解或越权访问。

接口（均为 POST JSON，已实测免登录）：
- /qctc-pm-scfw-server/home/getPublicDocument  公开文档列表（按栏目 channelId）
- /qctc-pm-scfw-server/home/downLoad            公开附件下载（返回二进制）
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from greenflex import spot_report

MENGXI_BASE = "https://www.imptc.com/out"
_DOC_LIST = "/qctc-pm-scfw-server/home/getPublicDocument"
_DOWNLOAD = "/qctc-pm-scfw-server/home/downLoad"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) GreenGrid-MengxiPublic/1.0"
_TIMEOUT = 25

# 已实测存在的公开栏目（标签按栏目实际内容命名，可按需用任意 channelId 扩展）
KNOWN_CHANNELS: dict[str, str] = {
    "101322733501268123": "市场动态",
    "101322733501268124": "政策规则",
    "101322733501268125": "通知公告",
    "101322733501268126": "操作手册",
    "101322733501268127": "交易通知",
    "101322733501268129": "规则体系",
    "101322733501268131": "绿证信息",
    "101322733501268132": "业务手册",
    "101322733501268133": "绿证数据",
}
_SPREADSHEET = (".csv", ".xlsx")


class MengxiPublicError(RuntimeError):
    """蒙西公开接口访问失败。"""


@dataclass
class MengxiDoc:
    document_id: str
    channel_id: str
    title: str
    create_time: str | None
    attachments: list[tuple[str, str]]  # (存储路径, 文件名)

    def to_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "channel_id": self.channel_id,
            "title": self.title,
            "create_time": self.create_time,
            "attachments": [{"path": p, "name": n} for p, n in self.attachments],
            "has_spreadsheet": any(n.lower().endswith(_SPREADSHEET) for _, n in self.attachments),
        }


def _post_json(path: str, body: dict[str, object]) -> dict[str, object]:
    req = urllib.request.Request(  # noqa: S310 - 固定官方 https 地址
        MENGXI_BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "User-Agent": _UA},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:  # noqa: S310
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        raise MengxiPublicError(f"访问蒙西公开接口失败：{type(exc).__name__}") from exc
    if not isinstance(payload, dict) or payload.get("code") not in (0, "0"):
        raise MengxiPublicError(str(payload.get("msg", "接口返回异常"))[:120])
    return payload


def _row_to_doc(row: dict[str, object]) -> MengxiDoc:
    atts: list[tuple[str, str]] = []
    for slot in ("One", "Two", "Three", "Four", "Five"):
        path = row.get(f"attachment{slot}")
        name = row.get(f"attachment{slot}Name")
        if isinstance(path, str) and path and isinstance(name, str) and name:
            atts.append((path, name))
    return MengxiDoc(
        document_id=str(row.get("documentId", "")),
        channel_id=str(row.get("channelId", "")),
        title=str(row.get("title", "")).strip(),
        create_time=cast("str | None", row.get("createTime"))
        if isinstance(row.get("createTime"), str)
        else None,
        attachments=atts,
    )


def list_documents(channel_id: str, page: int = 1, page_size: int = 20) -> list[MengxiDoc]:
    """列出某公开栏目的文档。"""
    payload = _post_json(
        _DOC_LIST,
        {"channelId": channel_id, "currentPage": page, "pageSize": page_size},
    )
    data = cast("dict[str, Any]", payload.get("data") or {})
    rows = (
        data.get("docuemntList")  # 官方接口拼写如此
        or data.get("documentList")
        or []
    )
    return [_row_to_doc(r) for r in rows if isinstance(r, dict)]


def search_documents(
    keyword: str,
    channels: list[str] | None = None,
    page_size: int = 30,
) -> list[dict[str, object]]:
    """跨栏目按标题关键词搜索公开文档（空关键词返回全部）。"""
    chan = channels or list(KNOWN_CHANNELS)
    kw = keyword.strip()
    hits: list[dict[str, object]] = []
    for cid in chan:
        for doc in list_documents(cid, 1, page_size):
            if not kw or kw in doc.title:
                item = doc.to_dict()
                item["channel_name"] = KNOWN_CHANNELS.get(cid, cid)
                hits.append(item)
    hits.sort(key=lambda x: str(x.get("create_time") or ""), reverse=True)
    return hits


def download_attachment(file_path: str, file_name: str) -> Path:
    """下载一个公开附件：表格进现货收件箱，其余文档进披露归档目录。"""
    req = urllib.request.Request(  # noqa: S310 - 固定官方 https 地址
        MENGXI_BASE + _DOWNLOAD,
        data=json.dumps({"fileId": file_path, "fileName": file_name}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": _UA},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:  # noqa: S310
            raw = resp.read()
    except Exception as exc:
        raise MengxiPublicError(f"附件下载失败：{type(exc).__name__}") from exc
    if not raw or raw[:1] in (b"{", b"["):
        raise MengxiPublicError("附件接口未返回文件（可能需要市场主体登录权限）")
    suffix = Path(file_name).suffix.lower()
    if suffix in _SPREADSHEET:
        target_dir = spot_report.ensure_inbox()
    else:
        target_dir = spot_report.PUBLIC_ROOT / "prices" / "mengxi_disclosure"
        target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / Path(file_name).name
    target.write_bytes(raw)
    return target


def pull_document(document_id: str, channels: list[str] | None = None) -> dict[str, object]:
    """按 documentId 找到文档并下载其全部附件，返回落地结果。"""
    for cid in channels or list(KNOWN_CHANNELS):
        for doc in list_documents(cid, 1, 50):
            if doc.document_id != document_id:
                continue
            saved = [str(download_attachment(path, name)) for path, name in doc.attachments]
            return {"title": doc.title, "saved": saved}
    raise MengxiPublicError("没在公开栏目找到该文档，可能需要市场主体登录权限")
