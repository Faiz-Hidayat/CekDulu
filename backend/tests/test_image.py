from hashlib import sha256
from io import BytesIO
from unittest.mock import Mock

import pytest
import requests
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers

from api import api_check_image


def make_image(format):
    content = BytesIO()
    Image.new("RGB", (24, 24), "white").save(content, format=format)
    return content.getvalue()


PNG = make_image("PNG")


def upload(data=PNG, content_type="image/png"):
    return UploadFile(
        BytesIO(data),
        filename="gambar-pribadi.png",
        headers=Headers({"content-type": content_type}),
    )


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_API_USER", "demo-user")
    monkeypatch.setenv("SIGHTENGINE_API_SECRET", "demo-secret")
    post = Mock()
    post.return_value.status_code = 200
    post.return_value.json.return_value = {
        "status": "success",
        "type": {"ai_generated": 0.95, "deepfake": 0.001},
    }
    monkeypatch.setattr("sightengine_service.requests.post", post)
    return post


@pytest.fixture
def reputation_provider(monkeypatch):
    monkeypatch.setenv("VIRUSTOTAL_API_KEY", "demo-key")
    get = Mock()
    get.return_value.status_code = 200
    get.return_value.json.return_value = {
        "data": {"attributes": {"last_analysis_stats": {
            "malicious": 0, "suspicious": 0, "harmless": 5, "undetected": 4,
        }}},
    }
    monkeypatch.setattr("cekdulu.reputation.requests.get", get)
    return get


def check_result(report, check_id):
    return next(check for check in report["checks"] if check["id"] == check_id)


@pytest.mark.parametrize(("data", "mime", "consent", "status"), [
    (PNG, "image/png", False, 403),
    (PNG, "text/plain", True, 422),
    (b"not an image", "image/png", True, 422),
    (b"\x89PNG\r\n\x1a\n", "image/png", True, 422),
    (PNG, "image/jpeg", True, 422),
    (b"", "image/png", True, 422),
    (PNG + b"x" * (5 * 1024 * 1024), "image/png", True, 413),
])
def test_rejection_never_calls_provider(provider, data, mime, consent, status):
    image = upload(data, mime)
    with pytest.raises(HTTPException) as error:
        api_check_image(image, consent, case_report=consent)
    assert error.value.status_code == status
    assert image.file.closed
    provider.assert_not_called()


@pytest.mark.parametrize(("data", "mime", "provider_filename"), [
    (PNG, "image/png", "gambar.png"),
    (make_image("JPEG"), "image/jpeg", "gambar.jpg"),
    (make_image("WEBP"), "image/webp", "gambar.webp"),
])
def test_swagger_score_response_still_available(provider, data, mime, provider_filename):
    assert api_check_image(upload(data, mime), consent=True) == {
        "status": "completed", "ai_generated": 0.95, "deepfake": 0.001,
    }
    assert provider.call_args.kwargs["files"] == {"media": (provider_filename, data)}
    assert provider.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize(("scores", "status", "assessment"), [
    ({"ai_generated": 0.95, "deepfake": 0.001}, "completed", "possible_ai_generated"),
    ({"ai_generated": 0.94, "deepfake": 0.97}, "completed", "possible_manipulated"),
    ({"ai_generated": 0, "deepfake": 0.01}, "completed", "no_indication"),
    ({"ai_generated": 0.2, "deepfake": 0.02}, "completed", "inconclusive"),
    ({"ai_generated": 0.92}, "partial", "possible_ai_generated"),
    ({"ai_generated": True, "deepfake": 0.02}, "partial", "inconclusive"),
    ({"ai_generated": float("nan"), "deepfake": "0.9"}, "failed", "inconclusive"),
    (None, "failed", "inconclusive"),
])
def test_provider_score_maps_to_authenticity(provider, scores, status, assessment):
    provider.return_value.json.return_value["type"] = scores
    report = api_check_image(upload(), consent=True, case_report=True)
    check = check_result(report, "check-image-authenticity")
    artifact = report["artifacts"][0]
    assert report["status"] == "partial"
    assert check["status"] == status
    assert report["verdict"] == artifact["verdict"] == "INCONCLUSIVE"
    assert artifact["authenticity"]["assessment"] == assessment
    assert check["source"] == "Sightengine"
    assert check["consent"]["decision"] == "granted"
    authenticity_evidence = [entry for entry in report["evidence"] if entry["checkId"] == check["id"]]
    if status == "failed":
        assert authenticity_evidence == []
        assert check["coverage"] == "unavailable"
    else:
        [evidence] = authenticity_evidence
        assert evidence["attemptId"] == check["attemptId"]
        assert artifact["authenticity"]["evidenceIds"] == [evidence["id"]]


def test_provider_timeout_records_failed_check(provider):
    provider.side_effect = requests.Timeout
    report = api_check_image(upload(), consent=True, case_report=True)
    assert report["status"] == "partial"
    assert check_result(report, "check-image-authenticity")["status"] == "failed"
    assert check_result(report, "check-file-hash")["status"] == "completed"


def test_missing_provider_configuration_does_not_send_image(provider, monkeypatch):
    monkeypatch.delenv("SIGHTENGINE_API_SECRET")
    report = api_check_image(upload(), consent=True, case_report=True)
    assert report["status"] == "partial"
    assert check_result(report, "check-image-authenticity")["reason"] == "API Sightengine belum tersedia."
    provider.assert_not_called()


@pytest.mark.parametrize(("image_allowed", "hash_allowed"), [(False, False), (False, True), (True, False), (True, True)])
def test_image_and_hash_consent_are_independent(provider, reputation_provider, image_allowed, hash_allowed):
    report = api_check_image(upload(), image_allowed, case_report=True, hash_consent=hash_allowed)
    artifact = report["artifacts"][0]
    assert artifact["sha256"] == sha256(PNG).hexdigest()
    assert artifact["imageInfo"] == {"format": "PNG", "size": len(PNG)}
    assert provider.call_count == int(image_allowed)
    assert reputation_provider.call_count == int(hash_allowed)
    assert report["verdict"] == ("NOT_FLAGGED" if hash_allowed else "INCONCLUSIVE")
    if not hash_allowed:
        assert "Reputasi VirusTotal dilewati karena izin belum diberikan." in report["summary"]
    if not image_allowed:
        assert artifact["authenticity"]["assessment"] == "not_checked"
    if hash_allowed:
        assert reputation_provider.call_args.args == (
            f"https://www.virustotal.com/api/v3/files/{artifact['sha256']}",
        )
        assert set(reputation_provider.call_args.kwargs) == {"headers", "timeout", "allow_redirects"}


def test_strong_file_detection_survives_failed_authenticity(provider, reputation_provider):
    stats = reputation_provider.return_value.json.return_value["data"]["attributes"]["last_analysis_stats"]
    stats["malicious"] = 3
    provider.side_effect = requests.Timeout
    report = api_check_image(upload(), True, case_report=True, hash_consent=True)
    assert report["verdict"] == "UNSAFE"
    assert report["status"] == "partial"
    assert check_result(report, "check-image-authenticity")["status"] == "failed"


@pytest.mark.parametrize(("response_code", "stats", "coverage"), [
    (404, None, "no_data"),
    (200, {}, "unavailable"),
    (200, {"malicious": 0, "suspicious": 0, "harmless": 0, "undetected": 0}, "no_data"),
])
def test_missing_file_reputation_preserves_authenticity(provider, reputation_provider, response_code, stats, coverage):
    reputation_provider.return_value.status_code = response_code
    reputation_provider.return_value.json.return_value["data"]["attributes"]["last_analysis_stats"] = stats
    report = api_check_image(upload(), True, case_report=True, hash_consent=True)
    assert report["verdict"] == "INCONCLUSIVE"
    assert check_result(report, "check-file-reputation")["coverage"] == coverage
    assert report["artifacts"][0]["authenticity"]["assessment"] == "possible_ai_generated"


def test_generator_breakdown_uses_valid_provider_scores(provider):
    provider.return_value.json.return_value["type"]["ai_generators"] = {
        "gpt": 0.42, "qwen": 0.53, "gan": 0, "flux": "0.2", "<img>": 1, "wan": 2,
    }
    report = api_check_image(upload(), True, case_report=True)
    assert report["artifacts"][0]["authenticity"]["generators"] == {"qwen": 0.53, "gpt": 0.42, "gan": 0}


def test_missing_virustotal_key_keeps_local_findings(reputation_provider, monkeypatch):
    monkeypatch.delenv("VIRUSTOTAL_API_KEY")
    report = api_check_image(upload(), case_report=True, hash_consent=True)
    assert report["verdict"] == "INCONCLUSIVE"
    assert check_result(report, "check-file-reputation")["coverage"] == "unavailable"
    assert "API key VirusTotal belum tersedia." in report["summary"]
    assert check_result(report, "check-image-format")["status"] == "completed"
    assert check_result(report, "check-file-hash")["status"] == "completed"
    reputation_provider.assert_not_called()


def test_authenticity_only_uses_sightengine(provider, reputation_provider, monkeypatch):
    security = Mock(side_effect=AssertionError("Unexpected file security analysis"))
    monkeypatch.setattr("api.analyze_hash", security)
    report = api_check_image(upload(), consent=True, case_report=True, hash_consent=True, scope="authenticity")
    assert report["imageScope"] == "authenticity"
    assert report["status"] == "completed"
    assert report["verdict"] is None
    assert [check["id"] for check in report["checks"]] == ["check-image-authenticity"]
    assert report["artifacts"][0]["authenticity"]["scores"] == {"aiGenerated": 0.95, "deepfake": 0.001}
    assert "sha256" not in report["artifacts"][0]
    security.assert_not_called()
    reputation_provider.assert_not_called()
    provider.assert_called_once()


def test_authenticity_only_requires_its_own_consent(provider, reputation_provider):
    with pytest.raises(HTTPException) as error:
        api_check_image(upload(), case_report=True, hash_consent=True, scope="authenticity")
    assert error.value.status_code == 403
    provider.assert_not_called()
    reputation_provider.assert_not_called()


def test_authenticity_only_preserves_provider_failure(provider):
    provider.side_effect = requests.Timeout
    report = api_check_image(upload(), consent=True, scope="authenticity")
    assert report["status"] == "failed"
    assert report["verdict"] is None
    assert check_result(report, "check-image-authenticity")["coverage"] == "unavailable"


def test_security_only_ignores_sightengine_consent(provider, reputation_provider):
    report = api_check_image(upload(), consent=True, hash_consent=True, scope="security")
    assert report["imageScope"] == "security"
    assert report["verdict"] == "NOT_FLAGGED"
    assert [check["id"] for check in report["checks"]] == [
        "check-image-format", "check-file-hash", "check-file-reputation", "check-file-opentip",
    ]
    assert "authenticity" not in report["artifacts"][0]
    provider.assert_not_called()
    reputation_provider.assert_called_once()
