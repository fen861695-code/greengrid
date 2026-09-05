"""API tests for v2 features: RL router, C2PA passport, EU AI Act compliance."""

from httpx import AsyncClient


async def test_rl_status_is_enabled_with_catalog(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/rl/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["enabled"] is True
    assert payload["mode"] == "shadow"
    # 30 enabled catalog models (10 local + 20 cloud reference)
    assert len(payload["candidate_models"]) == 30


async def test_rl_decisions_initially_empty(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/rl/decisions")
    assert response.status_code == 200
    assert response.json() == []


async def test_rl_mode_switch_and_validation(api_client: AsyncClient) -> None:
    switched = await api_client.post("/api/v1/rl/mode?mode=advisory")
    assert switched.status_code == 200
    assert switched.json()["mode"] == "advisory"

    invalid = await api_client.post("/api/v1/rl/mode?mode=bogus")
    assert invalid.status_code == 400

    # Autonomous mode requires a deployed, evaluated policy
    autonomous = await api_client.post("/api/v1/rl/mode?mode=autonomous")
    assert autonomous.status_code == 400


async def test_rl_train_reports_insufficient_data(api_client: AsyncClient) -> None:
    response = await api_client.post("/api/v1/rl/train")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "insufficient_data"
    assert payload["collected"] == 0
    assert payload["required"] == 10


async def test_recommendation_records_rl_decision(api_client: AsyncClient) -> None:
    rec = await api_client.post(
        "/api/v1/recommendations",
        json={
            "mode": "smart",
            "task_type": "auto",
            "estimated_input_tokens": 128,
            "estimated_output_tokens": 256,
            "item_count": 1,
            "quality_requirement": "standard",
        },
    )
    assert rec.status_code == 200

    decisions = await api_client.get("/api/v1/rl/decisions")
    assert decisions.status_code == 200
    entries = decisions.json()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["baseline_model"] == rec.json()["recommended_model_id"]
    assert entry["recommended_model"]
    assert entry["mode"] == "shadow"
    assert len(entry["request_hash"]) == 64


async def test_ai_act_compliance_report(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/compliance/ai-act")
    assert response.status_code == 200
    payload = response.json()
    assert payload["report_version"] == "1.0"
    assert payload["platform_info"]["version"] == "1.0.0"
    assert len(payload["checks"]) >= 10
    summary = payload["summary"]
    assert 0 <= summary["compliance_score_percent"] <= 100
    assert summary["total_checks"] == len(payload["checks"])

    markdown = await api_client.get("/api/v1/compliance/ai-act/markdown")
    assert markdown.status_code == 200
    assert "text/markdown" in markdown.headers["content-type"]
    assert markdown.text.startswith("# EU AI Act Compliance Report")


async def test_c2pa_unknown_passport_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/passports/missing-passport/c2pa")
    assert response.status_code == 404
    assert response.json()["code"] == "passport_not_found"
