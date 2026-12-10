from datetime import datetime, timedelta, timezone

from cekdulu.analyzers.host import analyze_host, parse_target


def iso(days_ago):
    moment = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def fake_get(domain_age=400, abuse_score=0, dns_ok=True, rdap_status=200):
    """Pengganti internet: membalas sesuai alamat yang diminta, dan mencatat panggilannya."""
    calls = []

    def get(url, headers=None, params=None):
        calls.append((url, params))
        if "cloudflare-dns" in url:
            if not dns_ok:
                return 500, None
            return 200, {"Status": 0, "Answer": [{"type": 1, "data": "93.184.216.34"}]}
        if "/domain/" in url:
            if rdap_status != 200:
                return rdap_status, None
            return 200, {"events": [{"eventAction": "registration", "eventDate": iso(domain_age)}]}
        if "/ip/" in url:
            return 200, {"name": "NET-CONTOH", "country": "US", "entities": [{"handle": "PEMILIK-RAHASIA"}]}
        if "abuseipdb" in url:
            return 200, {"data": {"abuseConfidenceScore": abuse_score, "totalReports": 7}}
        raise AssertionError("alamat tidak dikenal: " + url)

    get.calls = calls
    return get


def test_parse_target():
    assert parse_target("Contoh.COM") == ("domain", "contoh.com")
    assert parse_target("https://contoh.com:8080/a/b?x=1") == ("domain", "contoh.com")
    assert parse_target("contoh.com:8080") == ("domain", "contoh.com")
    assert parse_target("8.8.8.8") == ("ip", "8.8.8.8")
    assert parse_target("http://[2001:4860:4860::8888]/") == ("ip", "2001:4860:4860::8888")
    assert parse_target("bukan domain") is None
    assert parse_target("") is None
    assert parse_target("localhost") is None


def test_tanpa_izin_tidak_memanggil_internet():
    get = fake_get()
    result = analyze_host("contoh.com", consent=False, get=get)

    assert get.calls == []
    assert result["verdict"] == "INCONCLUSIVE"


def test_domain_lama_tidak_ada_temuan():
    result = analyze_host("contoh.com", consent=True, get=fake_get(domain_age=2000))

    assert result["verdict"] == "NOT_FLAGGED"
    assert [c.status for c in result["checks"]] == ["completed", "completed"]


def test_domain_baru_mencurigakan_tapi_bukan_unsafe():
    result = analyze_host("contoh.com", consent=True, get=fake_get(domain_age=3))

    assert result["verdict"] == "SUSPICIOUS"
    assert any("3 hari" in f for f in result["findings"])


def test_dns_gagal_hasilnya_belum_dapat_disimpulkan():
    result = analyze_host("contoh.com", consent=True, get=fake_get(dns_ok=False))

    assert result["verdict"] == "INCONCLUSIVE"
    assert result["checks"][0].status == "failed"


def test_rdap_tidak_ditemukan_belum_dapat_disimpulkan():
    result = analyze_host("contoh.com", consent=True, get=fake_get(rdap_status=404))

    assert result["verdict"] == "INCONCLUSIVE"


def test_ip_tanpa_api_key_abuseipdb(monkeypatch):
    monkeypatch.delenv("ABUSEIPDB_API_KEY", raising=False)
    result = analyze_host("8.8.8.8", consent=True, get=fake_get())

    # AbuseIPDB opsional: tanpa key, hasil tetap NOT_FLAGGED kalau RDAP selesai.
    assert result["verdict"] == "NOT_FLAGGED"
    assert "NET-CONTOH" in " ".join(result["findings"])


def test_ip_tidak_menyebut_pemilik(monkeypatch):
    monkeypatch.delenv("ABUSEIPDB_API_KEY", raising=False)
    result = analyze_host("8.8.8.8", consent=True, get=fake_get())

    assert "PEMILIK-RAHASIA" not in str(result["findings"])


def test_ip_skor_abuse_tinggi(monkeypatch):
    monkeypatch.setenv("ABUSEIPDB_API_KEY", "kunci-palsu")
    result = analyze_host("8.8.8.8", consent=True, get=fake_get(abuse_score=90))

    assert result["verdict"] == "SUSPICIOUS"


def test_ip_privat_tidak_dikirim_keluar():
    get = fake_get()
    result = analyze_host("192.168.1.10", consent=True, get=get)

    assert get.calls == []
    assert result["verdict"] == "INCONCLUSIVE"


def test_masukan_tidak_valid():
    assert analyze_host("bukan domain", consent=True) is None
