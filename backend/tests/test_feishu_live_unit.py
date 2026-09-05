"""Unit tests for the live Feishu Aily bridge (no real lark-cli calls)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from greenflex.config import Settings
from greenflex.feishu_live import (
    FeishuLiveBridge,
    extract_post_text,
    find_lark_cli,
    parse_agent_open_ids,
)


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "feishu_live_enabled": True,
        "feishu_chat_id": "oc_test",
        "feishu_agent_openids": "policy:ou_a,green:ou_b",
        "feishu_live_timeout_seconds": 10,
        "feishu_live_poll_seconds": 0.2,
    }
    base.update(overrides)
    return Settings(**base)


def _bridge(tmp_path: Any, **overrides: Any) -> FeishuLiveBridge:
    fake_cli = tmp_path / "lark-cli.exe"
    fake_cli.write_text("x", encoding="utf-8")
    overrides.setdefault("feishu_lark_cli", str(fake_cli))
    return FeishuLiveBridge(_settings(**overrides))


# ---------- parsing helpers ----------


def test_parse_agent_open_ids_handles_separators_and_garbage() -> None:
    raw = "policy:ou_a， green:ou_b, broken, :ou_c, x:"
    result = parse_agent_open_ids(raw)
    assert result == {"policy": "ou_a", "green": "ou_b"}


def test_extract_post_text_prefers_content_v2() -> None:
    msg = {
        "body": {
            "content": json.dumps(
                {
                    "content": [[{"tag": "text", "text": "old"}]],
                    "content_v2": [
                        [{"tag": "md", "text": "第一段"}],
                        [{"tag": "md", "text": "第二段"}],
                    ],
                },
                ensure_ascii=False,
            )
        }
    }
    assert extract_post_text(msg) == "第一段\n第二段"


def test_extract_post_text_falls_back_to_classic_and_text() -> None:
    classic = {"body": {"content": json.dumps({"content": [[{"tag": "text", "text": "行"}]]})}}
    assert extract_post_text(classic) == "行"
    plain = {"body": {"content": json.dumps({"text": "纯文本"})}}
    assert extract_post_text(plain) == "纯文本"
    assert extract_post_text({"body": {"content": "not json"}}) == "not json"
    assert extract_post_text({}) == ""


def test_find_lark_cli_configured_missing_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("greenflex.feishu_live.shutil.which", lambda _name: "/usr/bin/lark-cli")
    assert find_lark_cli("Z:/does/not/exist.exe") == "/usr/bin/lark-cli"
    monkeypatch.setattr("greenflex.feishu_live.shutil.which", lambda _name: None)
    monkeypatch.setattr("greenflex.feishu_live.glob.glob", lambda _pat: [])
    assert find_lark_cli(None) is None


# ---------- payload parsing ----------


def test_parse_payload_reads_saved_file(tmp_path: Any) -> None:
    saved = tmp_path / "download.txt"
    saved.write_text(json.dumps({"code": 0, "data": {"items": []}}), encoding="utf-8")
    out = FeishuLiveBridge._parse_payload(json.dumps({"saved_path": saved.name}), str(tmp_path))
    assert out == {"code": 0, "data": {"items": []}}


def test_parse_payload_rejects_garbage() -> None:
    assert FeishuLiveBridge._parse_payload("", ".") is None
    assert FeishuLiveBridge._parse_payload("not json", ".") is None


# ---------- status ----------


def test_status_reports_live_when_complete(tmp_path: Any) -> None:
    status = _bridge(tmp_path).status()
    assert status["mode"] == "live"
    assert status["cli_found"] is True
    assert status["agents_configured"] == ["green", "policy"]


def test_status_lists_missing_reasons(tmp_path: Any) -> None:
    bridge = _bridge(
        tmp_path,
        feishu_live_enabled=False,
        feishu_chat_id=None,
        feishu_agent_openids="",
        feishu_lark_cli=None,
    )
    # Isolate from any lark-cli actually installed on the host machine.
    bridge.cli_path = None
    status = bridge.status()
    assert status["mode"] == "simulated"
    assert "live_switch_off" in status["reasons"]
    assert "missing_chat_id" in status["reasons"]
    assert "missing_agent_open_ids" in status["reasons"]
    assert "lark_cli_not_found" in status["reasons"]


# ---------- full ask flow with scripted CLI ----------


class _ScriptedCli:
    def __init__(self, bridge: FeishuLiveBridge) -> None:
        self.bridge = bridge
        self.thread_calls = 0

    def __call__(self, args: list[str], cwd: str, timeout: float) -> dict[str, Any] | None:
        if args[1] == "+messages-send":
            return {"ok": True, "data": {"message_id": "om_1"}}
        if args[2].endswith("/messages/om_1"):
            return {"code": 0, "data": {"items": [{"thread_id": "omt_1", "create_time": "1000"}]}}
        # thread listing: empty first, app reply afterwards
        self.thread_calls += 1
        if self.thread_calls == 1:
            return {"code": 0, "data": {"items": []}}
        body = json.dumps(
            {"content_v2": [[{"tag": "md", "text": "真实智能体回答"}]]}, ensure_ascii=False
        )
        return {
            "code": 0,
            "data": {
                "items": [
                    {
                        "sender": {"sender_type": "app"},
                        "create_time": "2000",
                        "msg_type": "post",
                        "body": {"content": body},
                    }
                ]
            },
        }


def test_ask_happy_path_collects_real_reply(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _bridge(tmp_path)
    bridge._run_json = _ScriptedCli(bridge)  # type: ignore[method-assign]
    monkeypatch.setattr("greenflex.feishu_live.time.sleep", lambda _s: None)
    result = bridge.ask("policy", "政策研究与试点申报专员", "有什么新政策？")
    assert result is not None
    assert result.reply == "真实智能体回答"
    assert result.thread_id == "omt_1"
    assert result.message_id == "om_1"
    assert result.agent_open_id == "ou_a"
    assert result.latency_ms >= 0


def test_ask_returns_none_when_disabled(tmp_path: Any) -> None:
    bridge = _bridge(tmp_path, feishu_live_enabled=False)
    assert bridge.ask("policy", "name", "q") is None


def test_ask_returns_none_for_unmapped_agent(tmp_path: Any) -> None:
    bridge = _bridge(tmp_path)
    assert bridge.ask("unknown", "name", "q") is None


def test_ask_returns_none_when_send_fails(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _bridge(tmp_path)

    def fail_send(args: list[str], cwd: str, timeout: float) -> dict[str, Any] | None:
        return {"ok": False, "error": {"message": "boom"}}

    bridge._run_json = fail_send  # type: ignore[method-assign]
    assert bridge.ask("policy", "name", "q") is None


def test_ask_times_out_without_app_reply(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = _bridge(tmp_path)

    def scripted(args: list[str], cwd: str, timeout: float) -> dict[str, Any]:
        if args[1] == "+messages-send":
            return {"ok": True, "data": {"message_id": "om_1"}}
        if args[2].endswith("/messages/om_1"):
            return {"code": 0, "data": {"items": [{"thread_id": "omt_1"}]}}
        return {"code": 0, "data": {"items": []}}

    bridge._run_json = scripted  # type: ignore[method-assign]
    monkeypatch.setattr("greenflex.feishu_live.time.sleep", lambda _s: None)
    # Deadline already elapsed once the poll loop starts.
    ticks = iter([0.0, 999.0, 999.0])
    monkeypatch.setattr("greenflex.feishu_live.time.monotonic", lambda: next(ticks))
    assert bridge.ask("policy", "name", "q") is None


def _app_msg(text: str, ts: str) -> dict[str, Any]:
    return {
        "sender": {"sender_type": "app"},
        "create_time": ts,
        "msg_type": "post",
        "body": {"content": json.dumps({"content_v2": [[{"tag": "md", "text": text}]]})},
    }


def test_thread_state_skips_status_and_picks_latest_answer() -> None:
    payload = {
        "code": 0,
        "data": {
            "items": [
                {
                    "sender": {"sender_type": "user"},
                    "create_time": "3000",
                    "body": {"content": '{"text":"mine"}'},
                },
                _app_msg("Working", "3100"),
                _app_msg("first draft", "3200"),
                _app_msg("Completed", "3300"),
                _app_msg("final answer", "3400"),
            ]
        },
    }
    completed, answer = FeishuLiveBridge._thread_state(payload, sent_ts=1000)
    assert completed is True
    assert answer == "final answer"


def test_thread_state_without_completed_marker_returns_latest() -> None:
    payload = {"code": 0, "data": {"items": [_app_msg("only answer", "2000")]}}
    completed, answer = FeishuLiveBridge._thread_state(payload, sent_ts=1000)
    assert completed is False
    assert answer == "only answer"


def test_thread_state_ignores_old_and_requires_app() -> None:
    payload = {
        "code": 0,
        "data": {
            "items": [
                _app_msg("old scheduled", "500"),
                {
                    "sender": {"sender_type": "user"},
                    "create_time": "3000",
                    "body": {"content": '{"text":"user text"}'},
                },
            ]
        },
    }
    completed, answer = FeishuLiveBridge._thread_state(payload, sent_ts=1000)
    assert completed is False
    assert answer is None
