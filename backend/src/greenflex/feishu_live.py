"""Live Feishu (Lark) Aily agent bridge.

Routes questions to the seven *real* Aily agents that live inside the tenant's
Feishu workspace: the question is posted into the configured group chat while
@mentioning the target agent, the agent answers inside the message thread, and
we poll that thread to collect the answer.

The bridge drives the local ``lark-cli`` (user identity) via subprocess, so no
app secret is required. Every failure mode (CLI missing, not configured,
timeout, malformed response) degrades to ``None`` and callers fall back to the
offline keyword replies, guaranteeing demos keep working without network.
"""

from __future__ import annotations

import glob
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, cast

from greenflex.config import Settings, get_settings

logger = logging.getLogger("greenflex.feishu_live")

# Well-known locations where the Doubao-managed lark-cli may be installed.
_CLI_GLOB_WIN = (
    r"%LOCALAPPDATA%\Doubao\User Data\Default"
    r"\sandbox_envs_dir\envs\*\override_dlcs\lark-cli.exe"
)
_CLI_GLOB = os.path.expandvars(_CLI_GLOB_WIN) if os.name == "nt" else ""


@dataclass(frozen=True, slots=True)
class LiveReply:
    """A successful answer collected from a real Feishu Aily agent."""

    reply: str
    message_id: str
    thread_id: str
    agent_open_id: str
    latency_ms: int


def parse_agent_open_ids(raw: str) -> dict[str, str]:
    """Parse ``policy:ou_xxx,green:ou_yyy`` style mapping into a dict."""
    result: dict[str, str] = {}
    for chunk in raw.replace("，", ",").split(","):
        chunk = chunk.strip()
        if not chunk or ":" not in chunk:
            continue
        key, open_id = chunk.split(":", 1)
        key, open_id = key.strip(), open_id.strip()
        if key and open_id:
            result[key] = open_id
    return result


def extract_post_text(message: dict[str, Any]) -> str:
    """Extract plain text from an im/v1 message (post or text body)."""
    body = message.get("body") or {}
    raw = body.get("content")
    if not raw:
        return ""
    try:
        content = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        return str(raw)
    # Prefer markdown v2 rows, then classic post rows, then plain text.
    rows = content.get("content_v2") or content.get("content")
    if isinstance(rows, list):
        paragraphs: list[str] = []
        for row in rows:
            parts: list[str] = []
            if isinstance(row, list):
                for node in row:
                    if isinstance(node, dict) and node.get("text"):
                        parts.append(str(node["text"]))
            line = "".join(parts).strip()
            if line:
                paragraphs.append(line)
        if paragraphs:
            return "\n".join(paragraphs)
    text = content.get("text")
    return str(text).strip() if text else ""


def find_lark_cli(configured: str | None = None) -> str | None:
    """Locate the lark-cli executable from config, PATH or known globs."""
    if configured:
        path = Path(configured)
        if path.is_file():
            return str(path)
    on_path = shutil.which("lark-cli")
    if on_path:
        return on_path
    if _CLI_GLOB:
        hits = sorted(glob.glob(_CLI_GLOB))
        if hits:
            return hits[0]
    return None


class FeishuLiveBridge:
    """Drive real Aily agents through lark-cli group-thread conversations."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.agent_open_ids = parse_agent_open_ids(self.settings.feishu_agent_openids)
        self.cli_path = find_lark_cli(self.settings.feishu_lark_cli)

    # ----- availability -------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(
            self.settings.feishu_live_enabled
            and self.settings.feishu_chat_id
            and self.agent_open_ids
            and self.cli_path
        )

    def status(self) -> dict[str, Any]:
        """Diagnostic payload for the /feishu/status endpoint."""
        reasons: list[str] = []
        if not self.settings.feishu_live_enabled:
            reasons.append("live_switch_off")
        if not self.settings.feishu_chat_id:
            reasons.append("missing_chat_id")
        if not self.agent_open_ids:
            reasons.append("missing_agent_open_ids")
        if not self.cli_path:
            reasons.append("lark_cli_not_found")
        return {
            "mode": "live" if self.enabled else "simulated",
            "enabled_flag": bool(self.settings.feishu_live_enabled),
            "cli_found": bool(self.cli_path),
            "chat_configured": bool(self.settings.feishu_chat_id),
            "agents_configured": sorted(self.agent_open_ids),
            "reasons": reasons,
        }

    # ----- low level CLI ------------------------------------------------
    def _run_json(self, args: list[str], cwd: str, timeout: float) -> dict[str, Any] | None:
        assert self.cli_path is not None
        try:
            proc = subprocess.run(  # noqa: S603 - trusted local lark-cli, argv list, no shell
                [self.cli_path, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=cwd,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.warning("lark-cli invocation failed: %s %s", args[:3], exc)
            return None
        payload = self._parse_payload(proc.stdout, cwd)
        if payload is None:
            logger.warning(
                "lark-cli returned no JSON: rc=%s stderr=%s",
                proc.returncode,
                proc.stderr[:200],
            )
        return payload

    @staticmethod
    def _parse_payload(stdout: str, cwd: str) -> dict[str, Any] | None:
        text = (stdout or "").strip()
        if not text:
            return None
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return None
        # lark-cli dumps "binary" responses (raw api) to a file and returns
        # only a {saved_path} descriptor; read and parse that file instead.
        saved = data.get("saved_path") if isinstance(data, dict) else None
        if isinstance(saved, str) and saved:
            saved_path = Path(saved)
            if not saved_path.is_absolute():
                saved_path = Path(cwd) / saved_path
            try:
                loaded = json.loads(saved_path.read_text(encoding="utf-8"))
                return cast("dict[str, Any]", loaded) if isinstance(loaded, dict) else None
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("failed to read lark-cli saved payload %s: %s", saved_path, exc)
                return None
        return cast("dict[str, Any]", data) if isinstance(data, dict) else None

    # ----- conversation flow -------------------------------------------
    def ask(self, agent_key: str, agent_name: str, question: str) -> LiveReply | None:
        """Ask one real agent and block until it answers (or timeout)."""
        if not self.enabled:
            return None
        open_id = self.agent_open_ids.get(agent_key)
        if not open_id:
            logger.info("no open_id configured for agent %s", agent_key)
            return None
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="feishu_live_") as tmp:
            message_id = self._send_mention(tmp, open_id, agent_name, question)
            if not message_id:
                return None
            thread_id, reply_text = self._collect_reply(tmp, message_id, started)
            if not reply_text or not thread_id:
                return None
            return LiveReply(
                reply=reply_text,
                message_id=message_id,
                thread_id=thread_id,
                agent_open_id=open_id,
                latency_ms=int((time.monotonic() - started) * 1000),
            )

    # ----- one-way push (group message / interactive card) -------------
    def _send_raw(self, cwd: str, msg_type: str, body: dict[str, Any]) -> str | None:
        """Send one message of any type to the configured group chat."""
        content = json.dumps(body, ensure_ascii=False)
        payload = self._run_json(
            [
                "im",
                "+messages-send",
                "--as",
                self.settings.feishu_identity,
                "--chat-id",
                self.settings.feishu_chat_id or "",
                "--msg-type",
                msg_type,
                "--content",
                content,
            ],
            cwd,
            timeout=15,
        )
        if not payload or payload.get("ok") is not True:
            logger.warning("send raw(%s) failed: %s", msg_type, str(payload)[:300])
            return None
        message_id = (payload.get("data") or {}).get("message_id")
        return str(message_id) if message_id else None

    def push_text(self, text: str) -> str | None:
        """Send a plain-text message to the group (no @mention)."""
        if not self.enabled or not text.strip():
            return None
        with tempfile.TemporaryDirectory(prefix="feishu_live_") as tmp:
            return self._send_raw(tmp, "text", {"text": text})

    def push_card(self, card: dict[str, Any]) -> str | None:
        """Send an interactive card (classic schema) to the group."""
        if not self.enabled:
            return None
        with tempfile.TemporaryDirectory(prefix="feishu_live_") as tmp:
            return self._send_raw(tmp, "interactive", card)

    # ----- real Feishu objects (task / doc / bitable / calendar) --------
    def _raw_api(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        timeout: float = 20,
    ) -> dict[str, Any] | None:
        """Call any OpenAPI endpoint through lark-cli's raw escape hatch."""
        if not self.enabled:
            return None
        with tempfile.TemporaryDirectory(prefix="feishu_live_") as tmp:
            args = ["api", method.upper(), path, "--as", self.settings.feishu_identity]
            if params is not None:
                args += ["--params", json.dumps(params, ensure_ascii=False)]
            if data is not None:
                args += ["--data", json.dumps(data, ensure_ascii=False)]
            return self._run_json(args, tmp, timeout=timeout)

    @staticmethod
    def _api_ok(payload: dict[str, Any] | None) -> bool:
        return payload is not None and payload.get("code", 0) == 0

    def create_task(
        self, title: str, description: str = "", due_ms: int | None = None
    ) -> dict[str, Any] | None:
        """Create a real Feishu task (task v2). None on any failure."""
        if not self.enabled or not title.strip():
            return None
        body: dict[str, Any] = {
            "summary": title.strip()[:200],
            "description": description.strip()[:4000],
        }
        if due_ms:
            body["due"] = {"timestamp": str(int(due_ms)), "is_all_day": False}
        payload = self._raw_api("POST", "/open-apis/task/v2/tasks", data=body)
        if not self._api_ok(payload):
            logger.warning("create_task failed: %s", str(payload)[:300])
            return None
        assert payload is not None
        data = payload.get("data") or {}
        task = data.get("task") or data
        guid = task.get("guid")
        return {
            "kind": "task",
            "id": str(guid) if guid else None,
            "url": f"https://applink.feishu.cn/client/todo/detail?guid={guid}" if guid else None,
        }

    def create_markdown_doc(self, name: str, markdown: str) -> dict[str, Any] | None:
        """Create a real Drive-native Markdown cloud document."""
        if not self.enabled or not name.strip():
            return None
        file_name = name.strip()
        if not file_name.lower().endswith(".md"):
            file_name += ".md"
        with tempfile.TemporaryDirectory(prefix="feishu_live_") as tmp:
            (Path(tmp) / "doc.md").write_text(markdown[:200000], encoding="utf-8")
            payload = self._run_json(
                [
                    "markdown",
                    "+create",
                    "--as",
                    self.settings.feishu_identity,
                    "--name",
                    file_name[:120],
                    "--content",
                    "@doc.md",
                ],
                tmp,
                timeout=30,
            )
        if not payload or (payload.get("code") not in (None, 0)):
            logger.warning("create_markdown_doc failed: %s", str(payload)[:300])
            return None
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        token = (data or {}).get("token") or (data or {}).get("obj_token")
        url = (data or {}).get("url")
        if not url and token:
            url = f"https://feishu.cn/file/{token}"
        return {"kind": "doc", "id": str(token) if token else None, "url": url}

    # --- bitable ledger (created once, token cached on local disk) -----
    @staticmethod
    def _state_path() -> Path:
        return Path(__file__).resolve().parents[2] / "data" / "feishu_live_state.json"

    def _load_state(self) -> dict[str, Any]:
        try:
            loaded = json.loads(self._state_path().read_text(encoding="utf-8"))
            return cast("dict[str, Any]", loaded)
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_state(self, state: dict[str, Any]) -> None:
        path = self._state_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            logger.warning("save feishu state failed: %s", exc)

    def ensure_ledger(self) -> dict[str, str] | None:
        """Find or create the 'GreenGrid 协同台账' bitable and its table."""
        if not self.enabled:
            return None
        state = self._load_state()
        app_token = state.get("ledger_app_token")
        table_id = state.get("ledger_table_id")
        if app_token and table_id:
            return {"app_token": app_token, "table_id": table_id}
        # 1) create bitable app: POST /bitable/v1/apps -> data.app.app_token
        created = self._raw_api(
            "POST",
            "/open-apis/bitable/v1/apps",
            data={"name": "GreenGrid 协同台账"},
        )
        if not self._api_ok(created):
            logger.warning("create bitable failed: %s", str(created)[:300])
            return None
        assert created is not None
        app = ((created.get("data") or {}).get("app")) or {}
        app_token = app.get("app_token")
        default_table_id = app.get("default_table_id")
        if not app_token:
            return None
        # 2) create table with fields
        tbl = self._raw_api(
            "POST",
            f"/open-apis/bitable/v1/apps/{app_token}/tables",
            data={
                "table": {
                    "name": "协同记录",
                    "default_view_name": "全部记录",
                    "fields": [
                        {"field_name": "标题", "type": 1},
                        {"field_name": "动作", "type": 1},
                        {"field_name": "摘要", "type": 1},
                        {"field_name": "来源页面", "type": 1},
                    ],
                }
            },
        )
        table_id = None
        if tbl is not None:
            table_id = (tbl.get("data") or {}).get("table_id")
        if not table_id:
            # reuse the default table that ships with the new app
            table_id = default_table_id
        if not table_id:
            return None
        state.update({"ledger_app_token": app_token, "ledger_table_id": table_id})
        self._save_state(state)
        return {"app_token": app_token, "table_id": table_id}

    def add_ledger_record(
        self, action: str, title: str, summary: str = "", source: str = ""
    ) -> dict[str, Any] | None:
        """Insert one row into the real bitable ledger."""
        if not self.enabled or not title.strip():
            return None
        loc = self.ensure_ledger()
        if not loc:
            return None
        body = {
            "fields": {
                "标题": title.strip()[:200],
                "动作": action.strip()[:40],
                "摘要": summary.strip()[:2000],
                "来源页面": source.strip()[:80],
            }
        }
        rec = self._raw_api(
            "POST",
            f"/open-apis/bitable/v1/apps/{loc['app_token']}/tables/{loc['table_id']}/records",
            data=body,
        )
        if not self._api_ok(rec):
            logger.warning("add ledger record failed: %s", str(rec)[:300])
            return None
        assert rec is not None
        record = (rec.get("data") or {}).get("record") or {}
        return {
            "kind": "base",
            "id": str(record.get("record_id")) if record.get("record_id") else None,
            "url": f"https://feishu.cn/base/{loc['app_token']}?table={loc['table_id']}",
        }

    def create_calendar_event(
        self,
        title: str,
        start_ms: int,
        end_ms: int | None = None,
        description: str = "",
    ) -> dict[str, Any] | None:
        """Create a real primary-calendar event (e.g. declaration deadline)."""
        if not self.enabled or not title.strip() or not start_ms:
            return None
        primary = self._raw_api("GET", "/open-apis/calendar/v4/calendars/primary")
        if not self._api_ok(primary):
            return None
        assert primary is not None
        pdata = primary.get("data") or {}
        calendars = pdata.get("calendars") or []
        cal_id = pdata.get("calendar_id")
        if not cal_id and calendars:
            cal_id = calendars[0].get("calendar_id")
        if not cal_id:
            logger.warning("primary calendar missing: %s", str(primary)[:200])
            return None
        end = end_ms or start_ms + 30 * 60 * 1000
        # calendar v4 timestamps are SECONDS (string), not milliseconds
        body = {
            "summary": title.strip()[:200],
            "description": description.strip()[:4000],
            "start_time": {"timestamp": str(int(start_ms // 1000))},
            "end_time": {"timestamp": str(int(end // 1000))},
        }
        ev = self._raw_api("POST", f"/open-apis/calendar/v4/calendars/{cal_id}/events", data=body)
        if not self._api_ok(ev):
            logger.warning("create calendar event failed: %s", str(ev)[:300])
            return None
        assert ev is not None
        event = (ev.get("data") or {}).get("event") or {}
        eid = event.get("event_id")
        return {
            "kind": "calendar",
            "id": str(eid) if eid else None,
            "url": "https://applink.feishu.cn/client/calendar/event/detail",
        }

    def list_chat_messages(self, limit: int = 15) -> list[dict[str, Any]]:
        """Pull the latest real messages from the configured group chat."""
        if not self.enabled:
            return []
        payload = self._raw_api(
            "GET",
            "/open-apis/im/v1/messages",
            params={
                "container_id_type": "chat",
                "container_id": self.settings.feishu_chat_id or "",
                "sort_type": "ByCreateTimeDesc",
                "page_size": min(max(limit, 1), 50),
            },
        )
        if not self._api_ok(payload):
            return []
        assert payload is not None
        items = ((payload.get("data") or {}).get("items")) or []
        out: list[dict[str, Any]] = []
        for item in items[:limit]:
            text = extract_post_text(item)
            if not text:
                continue
            sender = item.get("sender") or {}
            sid = sender.get("id")
            sender_id = sid.get("open_id") if isinstance(sid, dict) else sid
            out.append(
                {
                    "message_id": item.get("message_id"),
                    "sender_type": sender.get("sender_type", "unknown"),
                    "sender_id": sender_id,
                    "msg_type": item.get("msg_type"),
                    "text": text[:1500],
                    "create_time": item.get("create_time"),
                }
            )
        out.reverse()
        return out

    def _send_mention(self, cwd: str, open_id: str, agent_name: str, question: str) -> str | None:
        content = json.dumps(
            {"text": f'<at user_id="{open_id}">{agent_name}</at> {question}'},
            ensure_ascii=False,
        )
        payload = self._run_json(
            [
                "im",
                "+messages-send",
                "--as",
                self.settings.feishu_identity,
                "--chat-id",
                self.settings.feishu_chat_id or "",
                "--msg-type",
                "text",
                "--content",
                content,
            ],
            cwd,
            timeout=15,
        )
        if not payload or payload.get("ok") is not True:
            logger.warning("send mention failed: %s", str(payload)[:300])
            return None
        message_id = (payload.get("data") or {}).get("message_id")
        return str(message_id) if message_id else None

    def _get_message(self, cwd: str, message_id: str) -> dict[str, Any] | None:
        payload = self._run_json(
            [
                "api",
                "GET",
                f"/open-apis/im/v1/messages/{message_id}",
                "--as",
                self.settings.feishu_identity,
            ],
            cwd,
            timeout=15,
        )
        if not payload or payload.get("code") != 0:
            return None
        items = ((payload.get("data") or {}).get("items")) or []
        return items[0] if items and isinstance(items[0], dict) else None

    def _collect_reply(
        self, cwd: str, message_id: str, started: float
    ) -> tuple[str | None, str | None]:
        """Poll until the agent answers in the (lazily created) message thread.

        Feishu only assigns ``thread_id`` to the root message once the first
        thread reply exists, so thread discovery and reply collection share
        one deadline-driven loop. Aily agents emit progress markers
        ("Working"/"Completed") which must be skipped, and the final answer
        is returned either right after "Completed" or once it stays identical
        across two polls (agents without progress markers).
        """
        deadline = started + self.settings.feishu_live_timeout_seconds
        thread_id: str | None = None
        last_answer: str | None = None
        stable_rounds = 0
        while time.monotonic() < deadline:
            root = self._get_message(cwd, message_id)
            sent_ts = 0
            if root:
                thread_id = str(root["thread_id"]) if root.get("thread_id") else thread_id
                try:
                    sent_ts = int(root.get("create_time", 0))
                except (TypeError, ValueError):
                    sent_ts = 0
            if thread_id:
                payload = self._list_thread(cwd, thread_id)
                completed, answer = self._thread_state(payload, sent_ts)
                if answer:
                    if completed:
                        return thread_id, answer
                    if answer == last_answer:
                        stable_rounds += 1
                        if stable_rounds >= 2:
                            return thread_id, answer
                    else:
                        stable_rounds = 0
                        last_answer = answer
            time.sleep(self.settings.feishu_live_poll_seconds)
        logger.warning("timed out waiting for reply to %s (thread=%s)", message_id, thread_id)
        return thread_id, last_answer

    def _list_thread(self, cwd: str, thread_id: str) -> dict[str, Any] | None:
        params = json.dumps(
            {
                "container_id_type": "thread",
                "container_id": thread_id,
                "sort_type": "ByCreateTimeAsc",
                "page_size": 20,
            }
        )
        return self._run_json(
            [
                "api",
                "GET",
                "/open-apis/im/v1/messages",
                "--as",
                self.settings.feishu_identity,
                "--params",
                params,
            ],
            cwd,
            timeout=15,
        )

    # Aily progress markers posted into the thread before the real answer.
    _STATUS_TOKENS: ClassVar[frozenset[str]] = frozenset(
        {"working", "completed", "thinking", "processing", "running"}
    )

    @classmethod
    def _thread_state(cls, payload: dict[str, Any] | None, sent_ts: int) -> tuple[bool, str | None]:
        """Return (completed_marker_seen, latest non-status app answer)."""
        if not payload or payload.get("code") != 0:
            return False, None
        items = ((payload.get("data") or {}).get("items")) or []
        answers: list[str] = []
        completed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            sender = item.get("sender") or {}
            if sender.get("sender_type") != "app":
                continue
            try:
                created = int(item.get("create_time", "0"))
            except (TypeError, ValueError):
                created = 0
            if sent_ts and created <= sent_ts:
                continue
            text = extract_post_text(item)
            if not text:
                continue
            normalized = text.strip().lower()
            if normalized in cls._STATUS_TOKENS:
                if normalized == "completed":
                    completed = True
                continue
            answers.append(text)
        return completed, (answers[-1] if answers else None)
