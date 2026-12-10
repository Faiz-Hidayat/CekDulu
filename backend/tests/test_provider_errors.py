"""Tes offline: kunci API yang ditolak penyedia dilaporkan dengan alasan yang jelas."""

from unittest.mock import Mock

import requests

import cekdulu.reputation as reputation
from cekdulu.analyzers.host import analyze_host
from cekdulu.pipeline import check_message
import sightengine_service


def rejected(status):
    return Mock(status_code=status)


def test_kunci_virustotal_ditolak(monkeypatch):
    monkeypatch.setenv("VIRUSTOTAL_API_KEY", "kunci-palsu")
    monkeypatch.setattr(reputation.requests, "get", lambda *a, **k: rejected(401))
    result = reputation.check_url_reputation("https://kampus.example", consent=True)
    assert result["status"] == "error"
    assert "ditolak" in result["reason"]


def test_kunci_sightengine_ditolak(monkeypatch):
    monkeypatch.setenv("SIGHTENGINE_API_USER", "user-palsu")
    monkeypatch.setenv("SIGHTENGINE_API_SECRET", "secret-palsu")
    monkeypatch.setattr(sightengine_service.requests, "post", lambda *a, **k: rejected(401))
    result = sightengine_service.check_image(b"\x89PNG\r\n\x1a\n", "gambar.png", consent=True)
    assert result["status"] == "failed"
    assert "ditolak" in result["reason"]


def test_jawaban_url_tidak_lengkap_mempertahankan_bukti_pesan(monkeypatch):
    monkeypatch.setenv("VIRUSTOTAL_API_KEY", "kunci-palsu")
    response = Mock(status_code=200)
    response.json.return_value = {"data": {"attributes": {}}}
    monkeypatch.setattr(reputation.requests, "get", lambda *args, **kwargs: response)
    report = check_message("Kirim kode OTP untuk simulasi. Lihat https://kampus.example/info", consent=True)
    assert report.verdict == "UNSAFE"
    assert next(check for check in report.checks if check.id == "check-url-reputation-1").status == "failed"


def test_timeout_domain_menghasilkan_cek_gagal_bukan_exception(monkeypatch):
    monkeypatch.setattr(reputation.requests, "get", Mock(side_effect=requests.Timeout))
    report = analyze_host("kampus.example", consent=True)
    assert report["verdict"] == "INCONCLUSIVE"
    assert all(check.status == "failed" for check in report["checks"])
