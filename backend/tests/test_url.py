
from cekdulu.analyzers.url import validate_url, analyze_url


def test_valid_url():
    assert validate_url("https://www.google.com/") is True


def test_invalid_url():
    assert validate_url("halo123") is False


def test_invalid_url_analysis():
    assert analyze_url("halo123") is None


def test_without_consent():
    result = analyze_url(
        "https://www.google.com/",
        consent=False
    )

    assert result["verdict"] == "INCONCLUSIVE"


def test_suspicious_url():
    result = analyze_url(
        "http://192.0.2.1/verify-password",
        consent=False
    )

    assert result["verdict"] == "SUSPICIOUS"

def test_unsafe_url(monkeypatch):
    def fake_reputation(url, consent):
        return {
            "status": "completed",
            "malicious": 10,
            "suspicious": 2,
            "harmless": 0,
            "undetected": 20
        }

    monkeypatch.setattr(
        "cekdulu.analyzers.url.check_url_reputation",
        fake_reputation
    )

    result = analyze_url(
        "https://example.com/",
        consent=True
    )

    assert result["verdict"] == "UNSAFE"


def test_not_flagged_url(monkeypatch):
    def fake_reputation(url, consent):
        return {
            "status": "completed",
            "malicious": 0,
            "suspicious": 0,
            "harmless": 62,
            "undetected": 31
        }

    monkeypatch.setattr(
        "cekdulu.analyzers.url.check_url_reputation",
        fake_reputation
    )

    result = analyze_url(
        "https://example.com/",
        consent=True
    )

    assert result["verdict"] == "NOT_FLAGGED"
