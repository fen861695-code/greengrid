"""蒙西公开抓取器测试（网络全部 mock，不依赖外网）。"""

from __future__ import annotations

import pytest

from greenflex import mengxi_public


def _payload():
    return {
        "code": 0,
        "data": {
            "docuemntList": [
                {
                    "documentId": "d1",
                    "channelId": "101322733501268125",
                    "title": "蒙西现货日前出清披露 2026-09-09",
                    "createTime": "2026-09-09 09:00:00",
                    "attachmentOne": "scfw/aaa.csv",
                    "attachmentOneName": "日前出清.csv",
                },
                {
                    "documentId": "d2",
                    "channelId": "101322733501268125",
                    "title": "关于人脸识别登录的通知",
                    "createTime": "2026-08-07 11:00:00",
                },
            ]
        },
    }


def test_list_and_search(monkeypatch):
    monkeypatch.setattr(mengxi_public, "_post_json", lambda path, body: _payload())
    docs = mengxi_public.list_documents("101322733501268125")
    assert len(docs) == 2
    assert docs[0].attachments == [("scfw/aaa.csv", "日前出清.csv")]
    hits = mengxi_public.search_documents("现货", channels=["101322733501268125"])
    assert len(hits) == 1 and hits[0]["document_id"] == "d1"
    assert hits[0]["has_spreadsheet"] is True


def test_search_empty_keyword_returns_all(monkeypatch):
    monkeypatch.setattr(mengxi_public, "_post_json", lambda path, body: _payload())
    hits = mengxi_public.search_documents("", channels=["101322733501268125"])
    assert len(hits) == 2


def test_interface_error_maps(monkeypatch):
    def _raise(path, body):
        raise mengxi_public.MengxiPublicError("访问失败")

    monkeypatch.setattr(mengxi_public, "_post_json", _raise)
    with pytest.raises(mengxi_public.MengxiPublicError):
        mengxi_public.list_documents("x")


def test_download_spreadsheet_to_inbox(monkeypatch, tmp_path):
    monkeypatch.setattr(mengxi_public.spot_report, "INBOX_DIR", tmp_path)
    csv_bytes = ("时刻,日前价格\n" + "\n".join(f"{h + 1:02d}:00,300" for h in range(24))).encode()

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return csv_bytes

    monkeypatch.setattr(mengxi_public.urllib.request, "urlopen", lambda req, timeout=25: _Resp())
    path = mengxi_public.download_attachment("scfw/aaa.csv", "日前出清.csv")
    assert path.exists() and path.parent == tmp_path
    assert path.read_bytes() == csv_bytes


def test_pull_document(monkeypatch, tmp_path):
    monkeypatch.setattr(mengxi_public, "_post_json", lambda path, body: _payload())
    monkeypatch.setattr(mengxi_public.spot_report, "INBOX_DIR", tmp_path)

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"x,y\n1,2\n"

    monkeypatch.setattr(mengxi_public.urllib.request, "urlopen", lambda req, timeout=25: _Resp())
    out = mengxi_public.pull_document("d1", channels=["101322733501268125"])
    assert out["title"].startswith("蒙西现货")
    assert len(out["saved"]) == 1


async def test_mengxi_endpoints(api_client, monkeypatch):
    monkeypatch.setattr(mengxi_public, "_post_json", lambda path, body: _payload())
    r = await api_client.get("/api/v1/electricity/mengxi/channels")
    assert r.status_code == 200 and len(r.json()["channels"]) >= 9

    r = await api_client.post(
        "/api/v1/electricity/mengxi/search",
        json={"keyword": "现货", "channels": ["101322733501268125"]},
    )
    assert r.status_code == 200 and r.json()["count"] == 1
