"""Unit tests for RuntimeSettingsStore (cloud API key/URL precedence and persistence)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from greenflex.runtime_settings import (
    RuntimeSettingsStore,
    _mask_key,
    validate_api_key,
)


def test_mask_key() -> None:
    assert _mask_key("short") == "***"
    assert _mask_key("sk-abcd1234EFGH") == "sk-a***EFGH"


@pytest.mark.parametrize(
    ("key", "ok"),
    [
        ("sk-abcdef123456", True),
        ("ABCDefgh_-.123456", True),
        ("short", False),  # < 8 chars
        ("key with space", False),  # illegal character
        ("", False),
    ],
)
def test_validate_api_key(key: str, ok: bool) -> None:
    assert validate_api_key(key) is ok


def test_in_memory_set_get_delete() -> None:
    store = RuntimeSettingsStore()
    assert store.get("missing", "fallback") == "fallback"
    store.set("openai_api_key", "sk-abcdef123456")
    assert store.get("openai_api_key") == "sk-abcdef123456"
    store.set("openai_api_key", None)
    assert store.get("openai_api_key", "gone") == "gone"
    store.set("openai_api_key", "sk-abcdef123456")
    store.set("openai_api_key", "")  # empty string also clears
    assert store.get("openai_api_key", "gone") == "gone"


def test_update_batch() -> None:
    store = RuntimeSettingsStore()
    store.update(
        {
            "openai_api_key": "sk-aaaa1111bbbb",
            "anthropic_api_key": "sk-cccc2222dddd",
            "google_api_key": None,
        }
    )
    assert store.get("openai_api_key") == "sk-aaaa1111bbbb"
    assert store.get("anthropic_api_key") == "sk-cccc2222dddd"
    assert store.get("google_api_key", "x") == "x"


def test_persistence_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    store = RuntimeSettingsStore(persist_path=path)
    store.set("deepseek_api_key", "sk-deepseek9999")
    assert path.exists()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["deepseek_api_key"] == "sk-deepseek9999"

    reloaded = RuntimeSettingsStore(persist_path=path)
    assert reloaded.get("deepseek_api_key") == "sk-deepseek9999"


def test_corrupt_persistence_recovers(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{not valid json", encoding="utf-8")
    store = RuntimeSettingsStore(persist_path=path)
    assert store.get("anything", "default") == "default"


def test_non_dict_persistence_ignored(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(["a", "b"]), encoding="utf-8")
    store = RuntimeSettingsStore(persist_path=path)
    assert store.get("a", "default") == "default"


def test_api_key_override_takes_precedence() -> None:
    store = RuntimeSettingsStore()
    # Runtime override wins over environment / empty default
    assert store.get_api_key("openai") == ""
    store.set("openai_api_key", "sk-runtime9999aa")
    assert store.get_api_key("openai") == "sk-runtime9999aa"
    assert store.is_configured("openai") is True
    store.set("openai_api_key", None)
    assert store.is_configured("openai") is False
    # Unknown provider has no mapping
    assert store.get_api_key("unknown-vendor") == ""


def test_base_url_override_and_default() -> None:
    store = RuntimeSettingsStore()
    assert store.get_base_url("openai").startswith("https://api.openai.com")
    store.set("openai_base_url", "https://proxy.local/v1")
    assert store.get_base_url("openai") == "https://proxy.local/v1"
    assert store.get_base_url("not-a-provider") == ""


def test_timeout_override() -> None:
    store = RuntimeSettingsStore()
    default = store.get_timeout()
    store.set("cloud_api_timeout_seconds", "42")
    assert store.get_timeout() == 42
    store.set("cloud_api_timeout_seconds", "not-a-number")
    assert store.get_timeout() == default


def test_provider_status_shape() -> None:
    store = RuntimeSettingsStore()
    store.set("openai_api_key", "sk-abcdefgh1234")
    status = store.provider_status()
    assert len(status) == 6
    by_provider = {row["provider"]: row for row in status}
    openai_row = by_provider["openai"]
    assert openai_row["configured"] is True
    assert openai_row["key_preview"] == "sk-a***1234"
    assert by_provider["google"]["configured"] is False
    assert by_provider["google"]["key_preview"] is None
    labels = RuntimeSettingsStore.provider_labels()
    assert labels["bytedance"] == "火山引擎方舟"
    urls = RuntimeSettingsStore.default_base_urls()
    assert "deepseek" in urls and len(urls) == 6
