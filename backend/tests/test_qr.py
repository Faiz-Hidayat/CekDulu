import cv2
import numpy as np
import pytest

from cekdulu.analyzers.qr import decode_qr, analyze_qr
from cekdulu.report_json import to_qr_case_report

def create_qr(tmp_path, content):
    qr = cv2.QRCodeEncoder_create().encode(content)

    qr = cv2.resize(
        qr, None, fx=10, fy=10,
        interpolation=cv2.INTER_NEAREST
    )

    path = str(tmp_path / "qr.png")
    cv2.imwrite(path, qr)

    return path


def test_decode_qr(tmp_path):
    path = create_qr(tmp_path, "Halo CekDulu")

    assert decode_qr(path) == "Halo CekDulu"


def test_qr_text(tmp_path):
    path = create_qr(tmp_path, "Halo CekDulu")
    result = analyze_qr(path)

    assert result["content_type"] == "text"
    assert result["verdict"] == "INCONCLUSIVE"


def test_qr_url_without_consent(tmp_path):
    path = create_qr(tmp_path, "https://www.google.com")
    result = analyze_qr(path, False)

    assert result["content_type"] == "url"
    assert result["verdict"] == "INCONCLUSIVE"
    assert result["reputation"]["status"] == "not_checked"


def test_image_without_qr(tmp_path):
    path = str(tmp_path / "empty.png")
    image = np.full((300, 300, 3), 255, dtype=np.uint8)
    cv2.imwrite(path, image)

    with pytest.raises(ValueError):
        decode_qr(path)


def test_invalid_image(tmp_path):
    path = str(tmp_path / "invalid.png")

    with pytest.raises(ValueError):
        decode_qr(path)

def test_qr_url_with_consent(tmp_path, monkeypatch):
    path = create_qr(tmp_path, "https://www.google.com")

    def fake_reputation(url, consent):
        assert consent is True

        return {
            "status": "completed",
            "malicious": 0,
            "suspicious": 0,
            "harmless": 60,
            "undetected": 30
        }

    monkeypatch.setattr(
        "cekdulu.analyzers.url.check_url_reputation",
        fake_reputation
    )

    result = analyze_qr(path, True)

    assert result["content_type"] == "url"
    assert result["verdict"] == "NOT_FLAGGED"
    assert result["reputation"]["status"] == "completed"

def test_qr_malicious_url(tmp_path, monkeypatch):
    path = create_qr(tmp_path, "https://example.com")

    def fake_reputation(url, consent):
        return {
            "status": "completed",
            "malicious": 10,
            "suspicious": 5,
            "harmless": 0,
            "undetected": 20
        }

    monkeypatch.setattr(
        "cekdulu.analyzers.url.check_url_reputation",
        fake_reputation
    )

    result = analyze_qr(path, True)

    assert result["verdict"] == "UNSAFE"


def test_qr_url_case_report(tmp_path):
    path = create_qr(tmp_path, "https://www.google.com")
    result = analyze_qr(path, False)

    report = to_qr_case_report(result, "qr.png")

    assert report["mode"] == "live"
    assert report["status"] == "partial"
    assert report["verdict"] == "INCONCLUSIVE"
    assert len(report["artifacts"]) == 2
    # baca QR, ciri URL, reputasi VirusTotal, reputasi Kaspersky OpenTIP
    assert [c["id"] for c in report["checks"]] == [
        "check-qr-decode", "check-url-local", "check-url-reputation", "check-url-opentip",
    ]

    assert report["artifacts"][0]["kind"] == "qr"
    assert report["artifacts"][1]["kind"] == "url"


def test_qr_text_case_report(tmp_path):
    path = create_qr(tmp_path, "Halo CekDulu")
    result = analyze_qr(path)

    report = to_qr_case_report(result, "qr.png")

    assert report["mode"] == "live"
    assert report["status"] == "completed"
    assert report["verdict"] == "INCONCLUSIVE"
    assert len(report["artifacts"]) == 1
    assert len(report["checks"]) == 1

    assert report["evidence"][0]["rawResult"] == "Halo CekDulu"
