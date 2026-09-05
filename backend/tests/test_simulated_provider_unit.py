"""Unit tests for SimulatedInferenceProvider.

Covers prompt task detection, tier inference heuristics, placeholder
output construction and deterministic async generation.
"""

from __future__ import annotations

import pytest

from greenflex.domain import TaskType
from greenflex.ports import GenerationRequest
from greenflex.simulated_provider import (
    SimulatedInferenceProvider,
    _estimate_prompt_tokens,
    detect_task_type,
)


def _request(
    prompt: str, model_name: str = "qwen2.5-7b-q4", max_tokens: int = 512
) -> GenerationRequest:
    return GenerationRequest(
        model_name=model_name,
        prompt=prompt,
        system_prompt=None,
        max_output_tokens=max_tokens,
    )


TASK_DETECT_CASES = [
    ("把这些评论分类一下", TaskType.CLASSIFICATION),
    ("提取关键信息", TaskType.EXTRACTION),
    ("总结文章内容", TaskType.SUMMARIZATION),
    ("分析原因", TaskType.ANALYSIS),
    ("写一篇文案", TaskType.GENERATION),
    ("写代码实现", TaskType.CODE),
    ("翻译成英文", TaskType.TRANSLATION),
    ("普通闲聊内容", TaskType.GENERAL),
]


@pytest.mark.parametrize(("prompt", "expected"), TASK_DETECT_CASES)
def test_detect_task_type(prompt: str, expected: TaskType) -> None:
    assert detect_task_type(prompt) == expected


TIER_CASES = [
    ("deepseek-r1-cloud", "enterprise"),
    ("gpt-5-pro-x", "enterprise"),
    ("claude-opus-2025", "enterprise"),
    ("gpt-5-turbo", "quality"),
    ("deepseek-v3-cloud", "quality"),
    ("gpt-4o-mini", "balanced"),
    ("haiku-3.5", "balanced"),
    ("some-lite-model", "economy"),
    ("model-turbo-fast", "economy"),
    ("qwen2.5-1.5b-q4", "economy"),
    ("qwen2.5-3b-q4", "balanced"),
    ("qwen2.5-7b-q4", "quality"),
    ("qwen3-32b-q4", "enterprise"),
    ("totally-unknown-model", "balanced"),
]


@pytest.mark.parametrize(("name", "tier"), TIER_CASES)
def test_infer_tier(name: str, tier: str) -> None:
    assert SimulatedInferenceProvider._infer_tier(name) == tier


def test_estimate_prompt_tokens() -> None:
    assert _estimate_prompt_tokens("") == 0
    assert _estimate_prompt_tokens("abcd") >= 1


def test_build_output_pads_to_target() -> None:
    import random

    rng = random.Random(42)
    output = SimulatedInferenceProvider._build_output(
        "[模拟输出] 均衡档模型已处理请求。",
        TaskType.CODE,
        "abc123",
        200,
        rng,
    )
    assert "任务类型: 代码" in output
    assert "hash:abc123" in output
    # Padded to roughly 200 tokens * 1.5 chars (plus label and suffix)
    assert len(output) > 200


async def test_generate_is_deterministic_for_same_prompt() -> None:
    provider = SimulatedInferenceProvider(enable_random_variation=False)
    request = _request("请总结这段业务汇报的要点")
    first = await provider.generate(request)
    second = await provider.generate(request)
    assert first.output == second.output
    assert first.prompt_tokens == second.prompt_tokens
    assert first.output_tokens == second.output_tokens
    assert first.source == "simulated"


async def test_generate_different_prompts_differ() -> None:
    provider = SimulatedInferenceProvider(enable_random_variation=False)
    a = await provider.generate(_request("写一首关于春天的诗"))
    b = await provider.generate(_request("分析供应链风险的成因"))
    assert a.output != b.output


async def test_generate_respects_token_cap() -> None:
    provider = SimulatedInferenceProvider(enable_random_variation=False)
    result = await provider.generate(_request("简短任务", max_tokens=16))
    assert result.output_tokens <= 16
    assert result.output_tokens >= 8


async def test_available_models_empty() -> None:
    provider = SimulatedInferenceProvider()
    assert await provider.available_models() == {}


async def test_latency_factor_and_floor() -> None:
    fast = SimulatedInferenceProvider(latency_factor=0.001, enable_random_variation=False)
    result = await fast.generate(_request("测试一下延迟", model_name="lite-x", max_tokens=16))
    # Even with a tiny factor the simulated latency floor of 10ms applies
    assert result.duration_us >= 10_000
