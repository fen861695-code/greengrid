"""Unit tests for the rule-based TaskClassifier.

Covers intent detection, natural-language hints (output length / batch /
quality / JSON), complexity assessment, tier recommendation, confidence
bounds, reasoning text and the reserved Qwen2.5 entry point.
"""

from __future__ import annotations

import pytest

from greenflex.domain import QualityRequirement, TaskType
from greenflex.task_classifier import (
    CLASSIFIER_VERSION,
    ClassifierComplexity,
    TaskClassifier,
    _estimate_tokens,
)


@pytest.fixture
def clf() -> TaskClassifier:
    return TaskClassifier()


INTENT_CASES = [
    ("帮我把这批用户评论按好评和差评分类", TaskType.CLASSIFICATION),
    ("请从这份合同里提取甲方名称和金额字段", TaskType.EXTRACTION),
    ("总结一下这篇长文章的核心要点", TaskType.SUMMARIZATION),
    ("分析这个系统性能瓶颈的根本原因", TaskType.ANALYSIS),
    ("写一篇关于绿色算力的宣传文案", TaskType.GENERATION),
    ("用 python 写一个快速排序函数", TaskType.CODE),
    ("把下面这段中文翻译成英文", TaskType.TRANSLATION),
    ("你好呀", TaskType.GENERAL),
]


@pytest.mark.parametrize(("prompt", "expected"), INTENT_CASES)
def test_intent_detection(clf: TaskClassifier, prompt: str, expected: TaskType) -> None:
    result = clf.classify(prompt)
    assert result.task_type == expected
    assert result.provenance == "rule-based"
    assert result.classifier_version == CLASSIFIER_VERSION


def test_code_wins_over_generation(clf: TaskClassifier) -> None:
    # "写脚本" is a code intent even though "写...文案"-style generation words exist
    understood = clf.understand("帮我写一个 python 爬虫脚本抓取页面")
    assert understood.task_type == TaskType.CODE


def test_multi_intent_primary_and_reasoning(clf: TaskClassifier) -> None:
    understood = clf.understand("总结这份材料并把结论翻译成英文")
    # Summarization outranks translation in priority
    assert understood.task_type == TaskType.SUMMARIZATION
    assert len(understood.detected_intents) >= 2
    assert "复合任务" in understood.reasoning


def test_output_length_hints(clf: TaskClassifier) -> None:
    assert clf.understand("用一句话回答我").output_length_hint == "short"
    long_case = clf.understand("请给出详细、完整的论证过程")
    assert long_case.output_length_hint == "long"
    assert clf.understand("帮我看看这段内容").output_length_hint == "medium"


def test_batch_count_from_number(clf: TaskClassifier) -> None:
    understood = clf.understand("我有2000条评论需要处理")
    assert understood.estimated_item_count == 2000
    assert understood.complexity == ClassifierComplexity.COMPLEX


def test_batch_count_from_qualitative_words(clf: TaskClassifier) -> None:
    large = clf.understand("我有一批工单等待处理")
    assert large.estimated_item_count == 50
    assert large.complexity == ClassifierComplexity.MEDIUM
    medium = clf.understand("这里有多条记录需要整理")
    assert medium.estimated_item_count == 10


def test_long_text_raises_complexity(clf: TaskClassifier) -> None:
    prompt = "分析内容 " + ("数据" * 1100)  # > 2000 chars
    understood = clf.understand(prompt)
    assert understood.complexity == ClassifierComplexity.COMPLEX


def test_complex_task_pattern(clf: TaskClassifier) -> None:
    understood = clf.understand("评估一下分布式高并发架构方案")
    assert understood.complexity == ClassifierComplexity.MEDIUM


def test_quality_hint_bumps_tier(clf: TaskClassifier) -> None:
    # Analysis + simple prompt would be balanced; "董事会/专业" raises quality,
    # and high quality bumps the recommended tier up one notch.
    plain = clf.understand("分析一下这段话", quality_requirement=QualityRequirement.STANDARD)
    bumped = clf.understand("这是给董事会的正式汇报，务必专业准确")
    assert bumped.inferred_quality == "high"
    tier_order = ["economy", "balanced", "quality", "enterprise"]
    assert tier_order.index(bumped.recommended_tier) >= tier_order.index(plain.recommended_tier)


def test_explicit_critical_quality_bumps_tier(clf: TaskClassifier) -> None:
    result = clf.understand(
        "简单分类一下",
        quality_requirement=QualityRequirement.CRITICAL,
    )
    assert result.recommended_tier in {"balanced", "quality", "enterprise"}


def test_json_requirement_detection(clf: TaskClassifier) -> None:
    assert clf.understand("结果以 JSON 格式返回").requires_json is True
    assert clf.understand("随便说说你的看法").requires_json is False


def test_confidence_bounds_and_labels(clf: TaskClassifier) -> None:
    low = clf.understand("你好")
    assert 1000 <= low.confidence_bps <= 9500
    assert low.confidence_label == "低"
    long_prompt = "请认真分析这段业务描述的来龙去脉，并给出结构化建议" * 2
    high = clf.understand(long_prompt)
    assert high.confidence_bps >= 7000
    assert high.confidence_label == "高"


def test_classification_simple_prefers_economy(clf: TaskClassifier) -> None:
    result = clf.understand("判断这句话是好评还是差评")
    assert result.task_type == TaskType.CLASSIFICATION
    assert result.complexity == ClassifierComplexity.SIMPLE
    assert result.recommended_tier == "economy"


def test_code_output_tokens_floor(clf: TaskClassifier) -> None:
    result = clf.understand("用 python 写函数")
    # Code outputs never use the short-output floor of 32
    assert result.estimated_output_tokens >= 128


def test_estimate_tokens() -> None:
    assert _estimate_tokens("") == 0
    assert _estimate_tokens("abcdefgh") == 2  # 8 other chars // 4
    chinese = _estimate_tokens("中文内容测试")  # 6 CJK chars / 1.5 -> 4
    assert chinese == 4


def test_item_count_parameter_merged(clf: TaskClassifier) -> None:
    understood = clf.understand("整理这些记录", item_count=30)
    assert understood.estimated_item_count == 30
    assert understood.complexity == ClassifierComplexity.MEDIUM


def test_qwen25_reserved_not_implemented(clf: TaskClassifier) -> None:
    with pytest.raises(NotImplementedError):
        clf.classify_with_qwen25("任意 prompt")


def test_constructor_flag_does_not_break_rules() -> None:
    classifier = TaskClassifier(use_qwen25_model=True, qwen25_model_id="other-model")
    result = classifier.classify("总结这段文字")
    assert result.task_type == TaskType.SUMMARIZATION
