"""Tests for global Feishu action endpoints + bridge push helpers."""

from __future__ import annotations

from typing import Any

import pytest

from greenflex.config import Settings
from greenflex.feishu_live import FeishuLiveBridge


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "feishu_live_enabled": True,
        "feishu_chat_id": "oc_test",
        "feishu_agent_openids": "policy:ou_a",
    }
    base.update(overrides)
    return Settings(**base)


# ---------- bridge push helpers ----------


def test_push_returns_none_when_disabled(tmp_path: Any) -> None:
    fake = tmp_path / "cli.exe"
    fake.write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(feishu_live_enabled=False, feishu_lark_cli=str(fake)))
    assert bridge.push_text("hi") is None
    assert bridge.push_card({"a": 1}) is None


def test_push_text_and_card_send_correct_msg_type(tmp_path: Any) -> None:
    fake = tmp_path / "cli.exe"
    fake.write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(feishu_lark_cli=str(fake)))
    seen: list[list[str]] = []

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        seen.append(args)
        return {"ok": True, "data": {"message_id": "om_x"}}

    bridge._run_json = scripted  # type: ignore[method-assign]
    assert bridge.push_text("大家好") == "om_x"
    assert bridge.push_card({"header": {}}) == "om_x"
    assert seen[0][seen[0].index("--msg-type") + 1] == "text"
    assert seen[1][seen[1].index("--msg-type") + 1] == "interactive"


def test_push_empty_text_is_noop(tmp_path: Any) -> None:
    fake = tmp_path / "cli.exe"
    fake.write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(feishu_lark_cli=str(fake)))
    bridge._run_json = lambda *a, **k: pytest.fail("should not call cli")  # type: ignore[method-assign]
    assert bridge.push_text("   ") is None


# ---------- API endpoints (force simulated bridge, never touch real lark-cli) ----------


@pytest.fixture(autouse=True)
def _force_simulated(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeBridge:
        def push_text(self, text: str) -> str | None:
            return None

        def push_card(self, card: dict[str, Any]) -> str | None:
            return None

        def create_task(self, *a: Any, **k: Any) -> None:
            return None

        def create_markdown_doc(self, *a: Any, **k: Any) -> None:
            return None

        def add_ledger_record(self, *a: Any, **k: Any) -> None:
            return None

    monkeypatch.setattr("greenflex.routes.FeishuLiveBridge", lambda: _FakeBridge())


async def test_feishu_push_simulated_records_locally(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/feishu/push", json={"text": "日报已生成"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["mode"] == "simulated"
    assert data["delivered"] is False
    assert data["recorded"]["content"] == "日报已生成"
    msgs = await api_client.get("/api/v1/electricity/feishu/messages")
    assert any(m["content"] == "日报已生成" for m in msgs.json()["messages"])


async def test_feishu_push_empty_text_422(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/feishu/push", json={"text": "  "})
    assert resp.status_code == 422


@pytest.mark.parametrize("kind", ["group", "approval", "task", "doc", "base"])
async def test_feishu_action_all_kinds(api_client, kind: str) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/feishu/action",
        json={
            "kind": kind,
            "title": "日前优化方案",
            "summary": "日省 27769 元",
            "fields": [["节省比例", "3.75%"], ["绿电消纳", "37.12%"]],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["kind"] == kind
    assert data["action_label"]
    assert "note" in data


async def test_feishu_action_invalid_kind_422(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/feishu/action", json={"kind": "nope", "title": "x"}
    )
    assert resp.status_code == 422
