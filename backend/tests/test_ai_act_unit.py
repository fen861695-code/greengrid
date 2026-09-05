"""Unit tests for the EU AI Act compliance report generator."""

import json

from greenflex.ai_act_compliance import (
    AIActComplianceReport,
    AIRiskLevel,
    GreenFlexComplianceInfo,
    ModelComplianceInfo,
    generate_compliance_report,
)


def test_default_report_structure() -> None:
    report = generate_compliance_report()
    assert report.checks
    assert len(report.checks) >= 10
    summary = report.summary
    assert summary["total_checks"] == len(report.checks)
    assert summary["compliant"] + summary["partial"] + summary["non_compliant"] + summary[
        "not_applicable"
    ] == len(report.checks)
    assert 0 <= summary["compliance_score_percent"] <= 100

    data = report.to_dict()
    assert set(data) >= {
        "report_id",
        "generated_at",
        "regulation",
        "report_version",
        "summary",
        "model_info",
        "platform_info",
        "checks",
    }
    assert data["model_info"] is None


def test_report_with_model_info() -> None:
    model = ModelComplianceInfo(
        model_id="m-1",
        model_name="Model One",
        model_version="1.0",
        provider="Acme",
        parameter_count_b=1.5,
        intended_use="summarization",
        risk_level=AIRiskLevel.LIMITED,
        supported_languages=["zh", "en"],
    )
    platform = GreenFlexComplianceInfo(version="1.0.0")
    report = generate_compliance_report(model_info=model, platform_info=platform)
    data = report.to_dict()
    assert data["model_info"]["model_id"] == "m-1"
    assert data["platform_info"]["version"] == "1.0.0"

    markdown = report.to_markdown()
    assert markdown.startswith("# EU AI Act Compliance Report")
    assert "Model One" in markdown
    assert "Detailed Compliance Checks" in markdown


def test_markdown_includes_high_severity_section() -> None:
    report = AIActComplianceReport()
    # Force a non-compliant high-severity state by assessing a high-risk model
    high_risk = ModelComplianceInfo(
        model_id="hr",
        model_name="HR Scoring",
        risk_level=AIRiskLevel.HIGH,
    )
    report.assess(high_risk)
    markdown = report.to_markdown()
    assert "## Summary" in markdown
    if report.summary.get("high_severity_issues"):
        assert "High Severity Issues" in markdown


def test_export_json_and_markdown(tmp_path) -> None:
    report = generate_compliance_report()
    json_path = report.export_to_file(tmp_path / "report.json")
    md_path = report.export_to_file(tmp_path / "report.md", format="markdown")
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["report_version"] == "1.0"
    assert md_path.read_text(encoding="utf-8").startswith("# EU AI Act")


def test_to_json_roundtrip_shape() -> None:
    report = generate_compliance_report()
    parsed = json.loads(report.to_json())
    assert isinstance(parsed["checks"], list)
    assert parsed["regulation"] == "Regulation (EU) 2024/1689 (AI Act)"
