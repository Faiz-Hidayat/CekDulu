"""Tes offline: SHA-256 yang ditempel dicek sebagai hash, bukan sebagai pesan."""

import pytest
from fastapi import HTTPException

from cekdulu.analyzers.file import analyze_hash, is_sha256
from cekdulu.report_json import to_hash_case_report

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
CLEAN = {"status": "completed", "malicious": 0, "suspicious": 0, "harmless": 10, "undetected": 50}


def test_is_sha256():
    assert is_sha256(EMPTY_SHA256)
    assert is_sha256(EMPTY_SHA256.upper())
    assert not is_sha256(EMPTY_SHA256[:-1])
    assert not is_sha256("z" * 64)


def test_hash_tanpa_izin_inconclusive_bukan_not_flagged():
    # Bug lama: hash dikirim ke cek pesan dan hasilnya NOT_FLAGGED.
    data = to_hash_case_report(analyze_hash(EMPTY_SHA256, consent=False))
    assert data["verdict"] == "INCONCLUSIVE"
    assert data["artifacts"][0]["kind"] == "hash"
    assert data["artifacts"][0]["displayValue"] == EMPTY_SHA256


def test_hash_dengan_reputasi_bersih_not_flagged(monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.file.check_file_reputation", lambda sha, consent: CLEAN)
    data = to_hash_case_report(analyze_hash(EMPTY_SHA256.upper(), consent=True))
    assert data["verdict"] == "NOT_FLAGGED"
    assert data["status"] == "completed"
    assert data["artifacts"][0]["displayValue"] == EMPTY_SHA256   # dinormalkan huruf kecil


def test_hash_undetected_saja_tidak_menyimpulkan_reputasi(monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.file.check_file_reputation",
                        lambda *_: {**CLEAN, "harmless": 0})
    report = to_hash_case_report(analyze_hash(EMPTY_SHA256, consent=True))
    reputation = next(check for check in report["checks"] if check["id"] == "check-file-reputation")
    assert reputation["status"] == "completed"
    assert reputation["coverage"] == "no_data"
    assert report["verdict"] == "INCONCLUSIVE"


def test_endpoint_hash_menolak_format_salah():
    from api import HashRequest, api_check_hash

    with pytest.raises(HTTPException) as error:
        api_check_hash(HashRequest(sha256="g" * 64))
    assert error.value.status_code == 422


def test_opentip_merah_membuat_hash_unsafe(monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.file.check_file_reputation",
                        lambda sha, consent: {"status": "completed", "malicious": 0, "suspicious": 0,
                                              "harmless": 0, "undetected": 50})
    monkeypatch.setattr("cekdulu.analyzers.file.check_opentip",
                        lambda kind, value, consent: {"status": "completed", "zone": "Red", "target": "hash"})
    from cekdulu.analyzers.file import analyze_hash
    result = analyze_hash("a" * 64, consent=True)
    assert result["verdict"] == "UNSAFE"
    opentip = next(c for c in result["checks"] if c.id == "check-file-opentip")
    assert opentip.source == "Kaspersky OpenTIP" and opentip.required is False
