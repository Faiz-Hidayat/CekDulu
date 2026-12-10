from io import BytesIO
from unittest.mock import Mock

import pytest
import requests
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from api import api_check_image


PNG = b"\x89PNG\r\n\x1a\n" + b"fixture"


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


@pytest.mark.parametrize(("data", "mime", "consent", "status"), [
    (PNG, "image/png", False, 403),
    (PNG, "text/plain", True, 422),
    (b"not an image", "image/png", True, 422),
    (PNG, "image/jpeg", True, 422),
    (b"", "image/png", True, 422),
    (PNG + b"x" * (5 * 1024 * 1024), "image/png", True, 413),
])
def test_rejection_never_calls_provider(provider, data, mime, consent, status):
    image = upload(data, mime)
    with pytest.raises(HTTPException) as error:
        api_check_image(image, consent, case_report=True)
    assert error.value.status_code == status
    assert image.file.closed
    provider.assert_not_called()


@pytest.mark.parametrize(("data", "mime", "provider_filename"), [
    (PNG, "image/png", "gambar.png"),
    (b"\xff\xd8\xff\xe0fixture", "image/jpeg", "gambar.jpg"),
    (b"RIFF\x0b\x00\x00\x00WEBPfixture", "image/webp", "gambar.webp"),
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
    check = report["checks"][0]
    artifact = report["artifacts"][0]
    assert report["status"] == check["status"] == status
    assert report["verdict"] is None
    assert "verdict" not in artifact
    assert artifact["authenticity"]["assessment"] == assessment
    assert check["source"] == "Sightengine"
    assert check["consent"]["decision"] == "granted"
    if status == "failed":
        assert report["evidence"] == []
        assert check["coverage"] == "unavailable"
    else:
        [evidence] = report["evidence"]
        assert evidence["attemptId"] == check["attemptId"]
        assert artifact["authenticity"]["evidenceIds"] == [evidence["id"]]


def test_provider_timeout_records_failed_check(provider):
    provider.side_effect = requests.Timeout
    report = api_check_image(upload(), consent=True, case_report=True)
    assert report["status"] == "failed"
    assert report["evidence"] == []


def test_missing_provider_configuration_does_not_send_image(provider, monkeypatch):
    monkeypatch.delenv("SIGHTENGINE_API_SECRET")
    report = api_check_image(upload(), consent=True, case_report=True)
    assert report["status"] == "failed"
    assert report["checks"][0]["reason"] == "API Sightengine belum tersedia."
    provider.assert_not_called()
