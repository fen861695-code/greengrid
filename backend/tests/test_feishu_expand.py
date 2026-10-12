"""Tests for the expanded real-Feishu capabilities (task/doc/bitable/calendar/
relay/morning brief) and their graceful simulated fallback."""

from __future__ import annotations

from typing import Any

import pytest

from greenflex.config import Settings
from greenflex.feishu_live import FeishuLiveBridge


def _settings(tmp_path: Any, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "feishu_live_enabled": True,
        "feishu_chat_id": "oc_test",
        "feishu_agent_openids": "policy:ou_a,trading:ou_b,compliance:ou_c",
        "feishu_lark_cli": str(tmp_path / "cli.exe"),
    }
    base.update(overrides)
    return Settings(**base)


# ===================== bridge unit: real object creation =====================


def test_create_task_posts_task_v2_and_builds_url(tmp_path: Any) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(tmp_path))
    calls: list[list[str]] = []

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        calls.append(args)
        return {"code": 0, "data": {"task": {"guid": "task-1"}}}

    bridge._run_json = scripted  # type: ignore[method-assign]
    out = bridge.create_task("日前申报", "记得提交", due_ms=1_800_000_000_000)
    assert out and out["id"] == "task-1" and out["url"].endswith("task-1")
    assert calls[0][1] == "POST" and calls[0][2] == "/open-apis/task/v2/tasks"
    assert "summary" in calls[0][calls[0].index("--data") + 1]


def test_create_task_failure_returns_none(tmp_path: Any) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(tmp_path))
    bridge._run_json = lambda *a, **k: {"code": 9991663, "msg": "denied"}  # type: ignore[method-assign]
    assert bridge.create_task("x") is None


def test_create_markdown_doc_uses_markdown_shortcut(tmp_path: Any) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(tmp_path))
    calls: list[list[str]] = []

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        calls.append(args)
        return {"code": 0, "data": {"token": "doccn1", "url": "https://feishu.cn/docx/x"}}

    bridge._run_json = scripted  # type: ignore[method-assign]
    out = bridge.create_markdown_doc("优化日报", "# hi")
    assert out and out["id"] == "doccn1" and out["kind"] == "doc"
    assert calls[0][0] == "markdown" and calls[0][1] == "+create"
    # name auto-suffixed with .md
    name_val = calls[0][calls[0].index("--name") + 1]
    assert name_val.endswith(".md")


def test_ledger_create_app_and_record(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(FeishuLiveBridge, "_state_path", staticmethod(lambda: state_file))
    bridge = FeishuLiveBridge(_settings(tmp_path))
    seq = [
        {"code": 0, "data": {"app": {"app_token": "bascn1", "default_table_id": "tblDef"}}},
        {"code": 0, "data": {"table_id": "tbl1"}},  # create named table
        {"code": 0, "data": {"record": {"record_id": "rec1"}}},  # insert record
    ]

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        return seq.pop(0)

    bridge._run_json = scripted  # type: ignore[method-assign]
    out = bridge.add_ledger_record("写入多维表台账", "优化结果", "日省3万", "协同优化")
    assert out and out["id"] == "rec1" and "bascn1" in out["url"]
    assert state_file.exists()  # token cached
    # second call reuses cached app/table (no create calls left)
    seq.append({"code": 0, "data": {"record": {"record_id": "rec2"}}})
    out2 = bridge.add_ledger_record("写入多维表台账", "第二条", "", "")
    assert out2 and out2["id"] == "rec2"


def test_calendar_event_uses_primary_calendar(tmp_path: Any) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(tmp_path))
    paths: list[str] = []

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        paths.append(args[2])
        if "primary" in args[2]:
            return {"code": 0, "data": {"calendars": [{"calendar_id": "cal1"}]}}
        return {"code": 0, "data": {"event": {"event_id": "ev1"}}}

    bridge._run_json = scripted  # type: ignore[method-assign]
    out = bridge.create_calendar_event("申报截止", 1_800_000_000_000)
    assert out and out["id"] == "ev1" and out["kind"] == "calendar"
    assert any("cal1/events" in p for p in paths)


def test_list_chat_messages_normalizes_and_ascends(tmp_path: Any) -> None:
    (tmp_path / "cli.exe").write_text("x", encoding="utf-8")
    bridge = FeishuLiveBridge(_settings(tmp_path))
    bridge._run_json = lambda *a, **k: {  # type: ignore[method-assign]
        "code": 0,
        "data": {
            "items": [
                {
                    "message_id": "om2",
                    "msg_type": "text",
                    "create_time": "2",
                    "sender": {"sender_type": "app", "id": {"open_id": "ou_b"}},
                    "body": {"content": '{"text":"后发的"}'},
                },
                {
                    "message_id": "om1",
                    "msg_type": "text",
                    "create_time": "1",
                    "sender": {"sender_type": "user", "id": {"open_id": "ou_me"}},
                    "body": {"content": '{"text":"先发的"}'},
                },
            ]
        },
    }
    msgs = bridge.list_chat_messages()
    assert [m["text"] for m in msgs] == ["先发的", "后发的"]


# ===================== endpoints: simulated fallback =====================


@pytest.fixture(autouse=True)
def _force_simulated(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeBridge:
        def push_text(self, text: str) -> str | None:
            return None

        def push_card(self, card: dict[str, Any]) -> str | None:
            return None

        def ask(self, *a: Any, **k: Any) -> None:
            return None

        def create_task(self, *a: Any, **k: Any) -> None:
            return None

        def create_markdown_doc(self, *a: Any, **k: Any) -> None:
            return None

        def add_ledger_record(self, *a: Any, **k: Any) -> None:
            return None

        def create_calendar_event(self, *a: Any, **k: Any) -> None:
            return None

        def list_chat_messages(self, limit: int = 15) -> list[Any]:
            return []

    monkeypatch.setattr("greenflex.routes.FeishuLiveBridge", lambda: _FakeBridge())


async def test_create_task_validation_and_fallback(api_client) -> None:
    bad = await api_client.post("/api/v1/electricity/feishu/create-task", json={"title": "  "})
    assert bad.status_code == 422
    ok = await api_client.post("/api/v1/electricity/feishu/create-task", json={"title": "核对清单"})
    assert ok.status_code == 200 and ok.json()["mode"] == "simulated"


async def test_create_doc_and_ledger_fallback(api_client) -> None:
    doc = await api_client.post(
        "/api/v1/electricity/feishu/create-doc",
        json={"title": "优化日报", "markdown": "# 标题"},
    )
    assert doc.status_code == 200 and doc.json()["mode"] == "simulated"
    led = await api_client.post(
        "/api/v1/electricity/feishu/ledger",
        json={"action": "写入多维表台账", "title": "一条记录"},
    )
    assert led.status_code == 200 and led.json()["mode"] == "simulated"


async def test_calendar_event_validation(api_client) -> None:
    bad = await api_client.post(
        "/api/v1/electricity/feishu/calendar-event",
        json={"title": "x", "start_ms": 0},
    )
    assert bad.status_code == 422
    ok = await api_client.post(
        "/api/v1/electricity/feishu/calendar-event",
        json={"title": "申报窗口", "start_ms": 1_800_000_000_000},
    )
    assert ok.status_code == 200


async def test_group_messages_simulated(api_client) -> None:
    resp = await api_client.get("/api/v1/electricity/feishu/group-messages")
    assert resp.status_code == 200
    assert resp.json()["mode"] == "simulated"


async def test_relay_compiles_multi_agent_rounds(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/feishu/relay",
        json={"question": "明天电价和绿电怎么配合？", "agent_keys": ["trading", "green"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["rounds"]) == 2
    assert {r["agent"]["key"] for r in data["rounds"]} == {"trading", "green"}
    # every round carries an offline reply
    assert all(r["reply"] for r in data["rounds"])


async def test_relay_empty_question_422(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/feishu/relay", json={"question": ""})
    assert resp.status_code == 422


async def test_morning_brief_contains_real_metrics(api_client) -> None:
    resp = await api_client.post("/api/v1/electricity/feishu/morning-brief")
    assert resp.status_code == 200
    data = resp.json()
    assert "经营晨报" in data["brief"]
    assert "数据接入" in data["brief"] and "待办" in data["brief"]


async def test_action_task_kind_includes_created_field(api_client) -> None:
    resp = await api_client.post(
        "/api/v1/electricity/feishu/action",
        json={"kind": "task", "title": "把这个建成飞书任务"},
    )
    assert resp.status_code == 200
    assert "created" in resp.json()
