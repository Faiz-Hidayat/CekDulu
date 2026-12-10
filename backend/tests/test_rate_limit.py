"""Tes offline: kuota VirusTotal habis tercatat rate_limited, bukan failed."""

from cekdulu.analyzers.file import analyze_file
from cekdulu.analyzers.url import analyze_url
from cekdulu.report_json import to_file_case_report, to_url_case_report

QUOTA = {"status": "rate_limited", "reason": "Kuota VirusTotal sedang habis."}
ERROR = {"status": "error", "reason": "API error: 500"}


def test_kuota_habis_pada_url(monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.url.check_url_reputation", lambda url, consent: QUOTA)
    result = analyze_url("https://kampus.example/info", consent=True)
    data = to_url_case_report(result, "https://kampus.example/info")

    reputation = next(c for c in data["checks"] if c["id"] == "check-url-reputation")
    assert reputation["status"] == "rate_limited"
    assert reputation["coverage"] == "unavailable"
    assert data["verdict"] == "INCONCLUSIVE"


def test_kuota_habis_pada_file(tmp_path, monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.file.check_file_reputation", lambda sha, consent: QUOTA)
    path = tmp_path / "contoh.txt"
    path.write_bytes(b"isi sintetis")

    data = to_file_case_report(analyze_file(path, consent=True), "contoh.txt", 12)
    reputation = next(c for c in data["checks"] if c["id"] == "check-file-reputation")
    assert reputation["status"] == "rate_limited"


def test_error_biasa_tetap_failed(monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.url.check_url_reputation", lambda url, consent: ERROR)
    data = to_url_case_report(analyze_url("https://kampus.example", consent=True), "https://kampus.example")
    reputation = next(c for c in data["checks"] if c["id"] == "check-url-reputation")
    assert reputation["status"] == "failed"
