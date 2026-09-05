"""Unit tests for the RL router (policy, PPO update, mode safety)."""

import pytest

from greenflex.rl_router import (
    RLAction,
    RLMode,
    RLPolicy,
    RLPolicyConfig,
    RLRouter,
    RLSessionState,
    RLState,
    RLTransition,
    _quality_encoding,
    _softmax,
    _task_type_encoding,
)


def test_state_vector_shape_and_encoding() -> None:
    state = RLState(
        input_tokens=100,
        output_tokens_est=200,
        task_type="code",
        quality_requirement="high",
        candidate_count=3,
    )
    vec = state.to_vector()
    assert len(vec) == 10
    assert all(0.0 <= v <= 1.0 for v in vec)
    assert _task_type_encoding("code") == 0.2
    assert _task_type_encoding("unknown") == 0.1
    assert _quality_encoding("economy") == 0.0
    assert _quality_encoding("high") == 1.0


def test_softmax() -> None:
    assert _softmax([]) == []
    probs = _softmax([1.0, 2.0, 3.0])
    assert sum(probs) == pytest.approx(1.0)
    assert probs[2] > probs[1] > probs[0]


def test_config_validate() -> None:
    assert RLPolicyConfig().validate() == []
    bad = RLPolicyConfig(gamma=1.5)
    assert any("gamma" in issue for issue in bad.validate())
    bad_weights = RLPolicyConfig(reward_quality=0.1)
    assert any("reward weights" in issue for issue in bad_weights.validate())


def _trained_policy(candidates: int = 3) -> RLPolicy:
    policy = RLPolicy(RLPolicyConfig(min_trajectories_per_update=4, batch_size=2))
    policy.initialize(state_dim=10, action_dim=candidates)
    assert policy.is_initialized()
    return policy


def test_policy_forward_shapes() -> None:
    policy = _trained_policy()
    state = RLState().to_vector()
    assert len(policy.forward_actor(state)) == 3
    assert isinstance(policy.forward_critic(state), float)


def test_select_action_with_and_without_policy() -> None:
    candidates = ["a", "b", "c"]
    state = RLState(candidate_count=3)
    policy = _trained_policy()
    action = policy.select_action(state, candidates)
    assert action.model_id in candidates
    assert 0.0 <= action.confidence <= 1.0

    bare = RLPolicy()
    fallback = bare.select_action(state, candidates)
    assert fallback.model_id in candidates
    assert bare.select_action(state, []) == RLAction(
        model_id="", model_index=0, confidence=1.0, log_prob=0.0
    )


def test_compute_reward_penalties() -> None:
    policy = RLPolicy()
    good = policy.compute_reward({"quality_score": 1.0, "renewable_share": 1.0})
    bad = policy.compute_reward({"deadline_met": False, "quality_met": False})
    assert good > bad
    assert bad >= -1.0


def test_policy_update_and_save_load(tmp_path) -> None:
    policy = _trained_policy()
    state = RLState(candidate_count=3)
    transitions = [
        RLTransition(state=state, action=RLAction("a", 0, 0.4, -1.0), reward=0.8) for _ in range(4)
    ]
    losses = policy.update(transitions)
    assert set(losses) >= {"policy_loss", "value_loss", "entropy", "kl"}
    assert policy.total_updates == 1

    target = tmp_path / "rl" / "policy.json"
    policy.save(target)
    restored = RLPolicy.load(target)
    assert restored.total_updates == 1
    assert restored.is_initialized()


def test_update_empty_is_noop() -> None:
    policy = _trained_policy()
    assert policy.update([])["policy_loss"] == 0.0


def test_router_mode_safety() -> None:
    router = RLRouter()
    router.set_mode(RLMode.ADVISORY)
    assert router.mode == RLMode.ADVISORY
    with pytest.raises(ValueError):
        router.set_mode(RLMode.AUTONOMOUS)
    router.session_state = RLSessionState.DEPLOYED
    router.set_mode(RLMode.AUTONOMOUS)
    assert router.mode == RLMode.AUTONOMOUS


def test_router_recommend_without_candidates_falls_back() -> None:
    router = RLRouter()
    result = router.recommend(RLState(), "model-a")
    assert result["rl_model_id"] == "model-a"
    assert result["agreement"] is True
    assert router.decision_log == []


def test_router_shadow_logs_and_keeps_rule_based() -> None:
    router = RLRouter(policy=_trained_policy(3))
    router.candidate_model_ids = ["a", "b", "c"]
    result = router.recommend(RLState(candidate_count=3), "a")
    assert result["effective_model_id"] == "a"  # shadow never overrides
    assert result["mode"] == "shadow"
    assert len(router.decision_log) == 1
    stats = router.get_stats()
    assert stats["decision_log_size"] == 1
    assert 0.0 <= stats["recent_agreement_rate"] <= 1.0


def test_router_train_step_lifecycle() -> None:
    policy = _trained_policy(3)
    router = RLRouter(policy=policy)
    router.candidate_model_ids = ["a", "b", "c"]
    first = router.train_step()
    assert first["status"] == "insufficient_data"

    state = RLState(candidate_count=3)
    for _ in range(4):
        action = policy.select_action(state, router.candidate_model_ids)
        router.record_outcome(state, action, reward=0.7)
    assert router.get_stats()["buffer_size"] == 4
    updated = router.train_step()
    assert updated["status"] == "updated"
    assert "policy_loss" in updated
    assert router.get_stats()["buffer_size"] == 0
