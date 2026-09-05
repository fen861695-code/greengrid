"""Unit tests for C2PA manifest generation and signature verification."""

from greenflex.c2pa import (
    C2PAAssertion,
    C2PAManifest,
    C2PASignature,
    TokenPassportC2PA,
)

SECRET = "test-secret"


def test_signature_roundtrip() -> None:
    sig = C2PASignature()
    payload = b"claim-bytes"
    sig.sign(payload, SECRET)
    assert sig.signature
    assert sig.verify(payload, SECRET) is True
    assert sig.verify(payload, "wrong-key") is False
    assert sig.verify(b"tampered", SECRET) is False


def test_assertion_to_dict_label_optional() -> None:
    no_label = C2PAAssertion(type="t", data={"k": 1}).to_dict()
    assert no_label == {"type": "t", "data": {"k": 1}}
    with_label = C2PAAssertion(type="t", data={}, label="lbl").to_dict()
    assert with_label["label"] == "lbl"


def test_manifest_sign_verify_and_json_roundtrip() -> None:
    manifest = C2PAManifest(title="t")
    manifest.claim.assertions.append(C2PAAssertion(type="x", data={"a": 1}))
    manifest.sign_manifest(SECRET)
    assert manifest.verify_manifest(SECRET) is True
    assert manifest.verify_manifest("other") is False

    restored = C2PAManifest.from_json(manifest.to_json())
    assert restored.title == "t"
    assert len(restored.claim.assertions) == 1
    assert restored.verify_manifest(SECRET) is True


def _sample_passport() -> TokenPassportC2PA:
    return TokenPassportC2PA(
        model_id="qwen2.5-1.5b-q4",
        model_display_name="Qwen2.5 1.5B",
        model_version="q4",
        input_tokens=100,
        output_tokens=200,
        total_tokens=300,
        latency_ms=13,
        energy_micro_wh=1200,
        carbon_micro_g=600,
        input_hash="a" * 64,
        output_hash="b" * 64,
        order_id="order-1",
    )


def test_token_passport_generates_full_manifest() -> None:
    passport = _sample_passport()
    manifest = passport.generate_c2pa_manifest(SECRET)
    assertion_types = [a.type for a in manifest.claim.assertions]
    assert "c2pa.actions" in assertion_types
    assert "c2pa.creative-work" in assertion_types
    assert "greenflex.model_usage" in assertion_types
    assert "greenflex.energy_usage" in assertion_types
    assert "greenflex.provenance" in assertion_types

    assert passport.verify_c2pa_manifest(SECRET) is True
    assert passport.verify_c2pa_manifest("wrong") is False

    data = passport.to_dict()
    assert data["model_id"] == "qwen2.5-1.5b-q4"
    assert data["total_tokens"] == 300
    assert data["c2pa_manifest"] is not None


def test_verify_without_manifest_is_false() -> None:
    assert _sample_passport().verify_c2pa_manifest(SECRET) is False


def test_export_and_from_order_result(tmp_path) -> None:
    order_result = {
        "model_id": "m-1",
        "model_display_name": "Model One",
        "input_tokens": 10,
        "output_tokens": 20,
        "total_tokens": 30,
        "latency_ms": 5,
        "energy_micro_wh": 100,
        "carbon_micro_g": 50,
        "input_hash": "x",
        "output_hash": "y",
    }
    passport = TokenPassportC2PA.from_order_result(order_result, SECRET)
    target = tmp_path / "passport.json"
    passport.export_to_file(target, SECRET)
    assert target.exists()
    assert passport.verify_c2pa_manifest(SECRET) is True

    from greenflex.c2pa import C2PAVerifier

    verifier = C2PAVerifier(SECRET)
    result = verifier.verify_file(target)
    assert result["valid"] is True
    assert C2PAVerifier("wrong").verify_dict({})["valid"] is False
