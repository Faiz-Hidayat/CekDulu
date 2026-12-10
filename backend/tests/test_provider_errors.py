"""Tes offline: kunci API yang ditolak penyedia dilaporkan dengan alasan yang jelas."""

from unittest.mock import Mock

import cekdulu.reputation as reputation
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
