"""Unit tests for concierge memory, hybrid provider routing and Feishu agent helpers."""

from __future__ import annotations

import pytest

from greenflex.cloud_provider import CloudAPIProvider
from greenflex.concierge.memory import ConversationMemory, Message
from greenflex.electricity import (
    _AGENT_REPLIES,
    _feishu_messages,
    feishu_agent_reply,
    feishu_get_messages,
    feishu_send_message,
)
from greenflex.hybrid_provider import HybridInferenceProvider
from greenflex.ports import GenerationRequest
from greenflex.simulated_provider import SimulatedInferenceProvider

# ---------------------------------------------------------------------------
# ConversationMemory
# ---------------------------------------------------------------------------


def test_memory_prepends_system_and_records_turns() -> None:
    memory = ConversationMemory("你是助手")
    memory.add("s1", "user", "你好")
    memory.add("s1", "assistant", "在的")
    messages = memory.get_messages("s1")
    assert messages[0] == {"role": "system", "content": "你是助手"}
    assert messages[1]["content"] == "你好"
    assert messages[2]["role"] == "assistant"
    # Unknown session only has the system prompt
    assert len(memory.get_messages("s2")) == 1


def test_memory_truncates_long_content() -> None:
    memory = ConversationMemory("sys")
    memory.add("s", "user", "x" * 5000)
    stored = memory.get_messages("s")[1]["content"]
    assert stored.endswith("...(truncated)")
    assert len(stored) < 5000


def test_memory_add_raw_and_to_dict() -> None:
    memory = ConversationMemory("sys")
    msg = Message(
        role="tool",
        content="result",
        tool_call_id="call-1",
        name="search",
        tool_calls=[{"id": "call-1"}],
    )
    memory.add_raw("s", msg)
    out = memory.get_messages("s")[1]
    assert out["tool_call_id"] == "call-1"
    assert out["name"] == "search"
    assert out["tool_calls"] == [{"id": "call-1"}]


def test_memory_evicts_oldest_when_over_limit() -> None:
    memory = ConversationMemory("sys")
    for i in range(30):
        memory.add("s", "user", f"问题{i}")
    # max kept = 10 turns * 2 + 4 = 24
    assert len(memory.get_messages("s")) <= 25
    memory.clear("s")
    assert len(memory.get_messages("s")) == 1


# ---------------------------------------------------------------------------
# HybridInferenceProvider
# ---------------------------------------------------------------------------


def _request(model_name: str) -> GenerationRequest:
    return GenerationRequest(
        model_name=model_name,
        prompt="普通测试问题",
        system_prompt=None,
        max_output_tokens=64,
    )


async def test_hybrid_simulates_local_model() -> None:
    hybrid = HybridInferenceProvider(
        cloud=CloudAPIProvider(runtime_settings=None),
        simulated=SimulatedInferenceProvider(enable_random_variation=False),
    )
    assert await hybrid.available_models() == {}
    result = await hybrid.generate(_request("qwen2.5-7b-q4"))
    assert result.source == "simulated"


async def test_hybrid_falls_back_when_cloud_unconfigured() -> None:
    hybrid = HybridInferenceProvider(
        cloud=CloudAPIProvider(runtime_settings=None),
        simulated=SimulatedInferenceProvider(enable_random_variation=False),
        fallback_to_simulated=True,
    )
    result = await hybrid.generate(_request("cloud:openai/gpt-4o"))
    assert result.source == "simulated"


async def test_hybrid_raises_when_fallback_disabled() -> None:
    from greenflex.domain import DomainError

    hybrid = HybridInferenceProvider(
        cloud=CloudAPIProvider(runtime_settings=None),
        fallback_to_simulated=False,
    )
    with pytest.raises(DomainError):
        await hybrid.generate(_request("cloud:openai/gpt-4o"))


# ---------------------------------------------------------------------------
# Feishu electricity agents
# ---------------------------------------------------------------------------


def test_feishu_agent_keyword_reply() -> None:
    keyword = _AGENT_REPLIES["policy"][0][0][0]
    reply = feishu_agent_reply("policy", f"请问{keyword}具体怎么规定")
    assert isinstance(reply, str) and reply


def test_feishu_agent_default_fallback_is_deterministic() -> None:
    question = "完全匹配不到关键词的独特问题xyz123"
    first = feishu_agent_reply("policy", question)
    second = feishu_agent_reply("policy", question)
    assert first == second  # sha256-selected default reply is deterministic


def test_feishu_message_stream_roundtrip() -> None:
    _feishu_messages.clear()
    msg = feishu_send_message("张三", "PUE 怎么优化", agent_key="efficiency")
    assert msg["sender"] == "张三"
    assert msg["agent_key"] == "efficiency"
    assert msg["id"].startswith("m")
    listed = feishu_get_messages(limit=10)
    assert listed[-1] is msg
    _feishu_messages.clear()
