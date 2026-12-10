"""Tes offline adapter Kaspersky OpenTIP (jawaban penyedia dipalsukan)."""

from unittest.mock import Mock

import pytest

import cekdulu.reputation as reputation


def answer(status, body=None):
    return Mock(status_code=status, json=Mock(return_value=body or {}))


@pytest.fixture
def kunci(monkeypatch):
    monkeypatch.setenv("OPENTIP_API_KEY", "kunci-palsu")


def fake_get(monkeypatch, *answers):
    calls = []

    def get(url, **kwargs):
        calls.append((url.rsplit("/", 1)[1], kwargs["params"]["request"]))
        return answers[len(calls) - 1]

    monkeypatch.setattr(reputation.requests, "get", get)
    return calls


def test_tanpa_izin_tidak_memanggil_penyedia(monkeypatch, kunci):
    calls = fake_get(monkeypatch)
    assert reputation.check_opentip("hash", "a" * 64, consent=False)["status"] == "not_checked"
    assert calls == []


def test_tanpa_kunci_not_checked():
    assert reputation.check_opentip("hash", "a" * 64, consent=True)["status"] == "not_checked"


@pytest.mark.parametrize("zone", ["Red", "Orange", "Yellow", "Green", "Grey"])
def test_zona_dibaca(monkeypatch, kunci, zone):
    fake_get(monkeypatch, answer(200, {"Zone": zone}))
    result = reputation.check_opentip("hash", "a" * 64, consent=True)
    assert result == {"status": "completed", "zone": zone, "target": "hash"}


@pytest.mark.parametrize("status, expected", [(404, "not_checked"), (401, "error"), (429, "rate_limited"), (500, "error")])
def test_status_http(monkeypatch, kunci, status, expected):
    fake_get(monkeypatch, answer(status))
    assert reputation.check_opentip("hash", "a" * 64, consent=True)["status"] == expected


def test_url_ditolak_beralih_ke_domain(monkeypatch, kunci):
    calls = fake_get(monkeypatch, answer(400), answer(200, {"Zone": "Green"}))
    result = reputation.check_url_opentip("https://www.kampus.example/", "www.kampus.example", consent=True)
    assert calls == [("url", "https://www.kampus.example/"), ("domain", "www.kampus.example")]
    assert result["zone"] == "Green" and result["target"] == "domain"


def test_zona_tak_dikenal_dianggap_error(monkeypatch, kunci):
    fake_get(monkeypatch, answer(200, {"Zone": "Purple"}))
    assert reputation.check_opentip("hash", "a" * 64, consent=True)["status"] == "error"
