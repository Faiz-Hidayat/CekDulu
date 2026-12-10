"""Tes offline: ciri URL lokal, tautan di dalam pesan, dan laporan domain/IP.

Semua panggilan ke VirusTotal/DNS/RDAP diganti data palsu, jadi tidak ada
permintaan internet.
"""

import pytest

from cekdulu.analyzers.host import analyze_host
from cekdulu.analyzers.url import analyze_url, local_url_signals
from cekdulu.models import UNKNOWN, WARNING
from cekdulu.pipeline import check_message, normalize_link
from cekdulu.report_json import to_case_report, to_host_case_report

CLEAN = {"status": "completed", "malicious": 0, "suspicious": 0, "harmless": 70, "undetected": 10}
MALICIOUS = {"status": "completed", "malicious": 9, "suspicious": 1, "harmless": 0, "undetected": 5}
VT_DOWN = {"status": "error", "reason": "Gagal terhubung ke VirusTotal."}


def fake_reputation(monkeypatch, answer):
    """Ganti lookup VirusTotal. Mencatat URL yang diminta supaya bisa diperiksa."""
    asked = []

    def fake(url, consent):
        asked.append((url, consent))
        if not consent:
            return {"status": "not_checked", "reason": "Pengguna belum memberikan izin."}
        return answer(url) if callable(answer) else answer

    monkeypatch.setattr("cekdulu.analyzers.url.check_url_reputation", fake)
    return asked


# --- ciri URL lokal -------------------------------------------------------------

def signals(url):
    return {signal for signal, _ in local_url_signals(url)}


@pytest.mark.parametrize("url", [
    "http://example.com",                    # HTTP saja
    "https://freedomhouse.org",              # "free" di dalam nama domain
    "https://accounts.google.com/login",     # halaman login resmi
])
def test_ciri_umum_situs_resmi_hanya_catatan(url):
    assert WARNING not in signals(url)


@pytest.mark.parametrize("url", [
    "http://192.0.2.1/verify",
    "https://bank.example@198.51.100.7/masuk",
    "https://xn--bc-7la.example/",
    "https://bit.ly/abc123",
])
def test_ciri_yang_jarang_di_situs_resmi_jadi_warning(url):
    assert WARNING in signals(url)


def test_kata_dicocokkan_utuh_di_path():
    assert UNKNOWN in signals("https://contoh.example/claim-hadiah")
    assert signals("https://contoh.example/freedom") == set()


@pytest.mark.parametrize("url", ["http://example.com", "https://accounts.google.com/login"])
def test_url_resmi_dengan_reputasi_bersih_not_flagged(monkeypatch, url):
    fake_reputation(monkeypatch, CLEAN)
    assert analyze_url(url, consent=True)["verdict"] == "NOT_FLAGGED"


# --- tautan di dalam pesan ------------------------------------------------------

def test_normalize_link():
    assert normalize_link("lowongan[.]example/daftar") == "https://lowongan.example/daftar"
    assert normalize_link("http://kampus.example") == "http://kampus.example"


def test_pratinjau_dan_pemeriksaan_menggunakan_tautan_yang_sama(monkeypatch):
    from cekdulu.preflight import prepare_text

    asked = fake_reputation(monkeypatch, CLEAN)
    message = "Materi ada di kelas.kampus.ac.id dan portal.kegiatan.example."
    assert [item["display"] for item in prepare_text(message, "paste")["links"]] == [
        "kelas.kampus.ac.id", "portal.kegiatan.example",
    ]
    check_message(message, consent=True)
    assert asked == [("https://kelas.kampus.ac.id", True), ("https://portal.kegiatan.example", True)]


def test_tanpa_izin_tautan_tidak_dikirim_dan_hasil_inconclusive(monkeypatch):
    asked = fake_reputation(monkeypatch, CLEAN)
    report = check_message("Rapat jam 3 di https://meet.example/abc")
    assert report.verdict == "INCONCLUSIVE"
    assert asked == [("https://meet.example/abc", False)]


def test_dengan_izin_tautan_bersih_dan_pesan_biasa_not_flagged(monkeypatch):
    fake_reputation(monkeypatch, CLEAN)
    report = check_message("Rapat jam 3 di https://meet.example/abc", consent=True)
    assert report.verdict == "NOT_FLAGGED"
    assert [link.verdict for link in report.link_results] == ["NOT_FLAGGED"]


def test_tautan_berbahaya_membuat_pesan_unsafe(monkeypatch):
    fake_reputation(monkeypatch, MALICIOUS)
    report = check_message("Paket tertahan, cek di https://kirim.example/resi", consent=True)
    assert report.verdict == "UNSAFE"


def test_bukti_kuat_pesan_tetap_unsafe_walau_virustotal_gagal(monkeypatch):
    fake_reputation(monkeypatch, VT_DOWN)
    report = check_message("Kirimkan kode OTP kamu ke https://bank.example/v", consent=True)
    assert report.verdict == "UNSAFE"


def test_virustotal_gagal_tanpa_tanda_lain_inconclusive(monkeypatch):
    fake_reputation(monkeypatch, VT_DOWN)
    report = check_message("Info lengkap di https://kampus.example/info", consent=True)
    assert report.verdict == "INCONCLUSIVE"


def test_tiap_tautan_punya_verdict_sendiri(monkeypatch):
    fake_reputation(monkeypatch, lambda url: MALICIOUS if "jahat" in url else CLEAN)
    report = check_message("Lihat https://baik.example dan https://jahat.example", consent=True)
    assert [link.verdict for link in report.link_results] == ["NOT_FLAGGED", "UNSAFE"]
    assert report.verdict == "UNSAFE"


def test_jumlah_tautan_dibatasi(monkeypatch):
    asked = fake_reputation(monkeypatch, CLEAN)
    text = " ".join(f"https://situs{n}.example" for n in range(8))
    report = check_message(text, consent=True)
    assert len(asked) == 5
    assert report.verdict == "INCONCLUSIVE"   # 3 tautan sisanya belum diperiksa


def test_case_report_pesan_konsisten(monkeypatch):
    fake_reputation(monkeypatch, CLEAN)
    text = "Rapat di https://meet.example/abc"
    data = to_case_report(check_message(text, consent=True), text)

    artifact_ids = {a["id"] for a in data["artifacts"]}
    check_ids = {c["id"] for c in data["checks"]}
    assert data["status"] == "completed"
    assert all(c["artifactId"] in artifact_ids for c in data["checks"])
    assert all(e["checkId"] in check_ids for e in data["evidence"])
    assert len(check_ids) == len(data["checks"])   # id cek tidak dobel
    reputation = next(c for c in data["checks"] if c["id"] == "check-url-reputation-1")
    assert reputation["source"] == "VirusTotal"


# --- laporan domain/IP ------------------------------------------------------------

def test_host_case_report_bentuk_sama_dengan_case_report():
    result = analyze_host("192.168.1.1")          # IP privat: tidak ada panggilan ke luar
    data = to_host_case_report(result)
    assert data["verdict"] == "INCONCLUSIVE"
    assert data["artifacts"][0]["displayValue"] == "192.168.1.1"
    check_ids = {c["id"] for c in data["checks"]}
    assert all(e["checkId"] in check_ids for e in data["evidence"])
    assert {"id", "createdAt", "mode", "status", "summary", "actions"} <= data.keys()


def test_cek_host_yang_dilewati_menyebut_alasan():
    data = to_host_case_report(analyze_host("promo.example", consent=False))
    assert all(c["reason"] == "Pengguna belum memberikan izin untuk memeriksa ke layanan luar."
               for c in data["checks"])


# --- Kaspersky OpenTIP sebagai penyedia kedua -----------------------------------

def fake_opentip(monkeypatch, zone):
    monkeypatch.setattr("cekdulu.analyzers.url.check_url_opentip",
                        lambda url, host, consent: {"status": "completed", "zone": zone, "target": "url"})


def test_opentip_merah_membuat_url_unsafe_walau_virustotal_bersih(monkeypatch):
    fake_reputation(monkeypatch, CLEAN)
    fake_opentip(monkeypatch, "Red")
    assert analyze_url("https://kampus.example/info", consent=True)["verdict"] == "UNSAFE"


def test_opentip_tanpa_kunci_tidak_menghalangi_not_flagged(monkeypatch):
    fake_reputation(monkeypatch, CLEAN)   # OpenTIP: tidak ada kunci di tes -> not_checked
    result = analyze_url("https://kampus.example/info", consent=True)
    assert result["verdict"] == "NOT_FLAGGED"
    opentip = next(c for c in result["checks"] if c.id == "check-url-opentip")
    assert opentip.required is False and opentip.status == "not_checked"


def test_opentip_ikut_di_tautan_pesan_dengan_id_unik(monkeypatch):
    fake_reputation(monkeypatch, CLEAN)
    fake_opentip(monkeypatch, "Orange")
    text = "Cek https://satu.example/a dan https://dua.example/b"
    data = to_case_report(check_message(text, consent=True), text)
    ids = [c["id"] for c in data["checks"]]
    assert "check-url-opentip-1" in ids and "check-url-opentip-2" in ids
    assert len(ids) == len(set(ids))
    assert data["verdict"] == "SUSPICIOUS"
    assert next(c for c in data["checks"] if c["id"] == "check-url-opentip-1")["source"] == "Kaspersky OpenTIP"


# --- URL bertoken tetap lokal ---------------------------------------------------

def test_url_bertoken_tidak_dikirim_ke_penyedia(monkeypatch):
    def jangan_dipanggil(*args, **kwargs):
        raise AssertionError("URL bertoken tidak boleh dikirim keluar")
    monkeypatch.setattr("cekdulu.analyzers.url.check_url_reputation", lambda url, consent: jangan_dipanggil() if consent else {"status": "not_checked", "reason": "x"})
    monkeypatch.setattr("cekdulu.analyzers.url.check_url_opentip", lambda url, host, consent: jangan_dipanggil() if consent else {"status": "not_checked", "reason": "x"})
    result = analyze_url("https://akun.example/reset?token=abc123", consent=True)
    reputasi = next(c for c in result["checks"] if c.id == "check-url-reputation")
    assert reputasi.status == "not_checked"
    assert "parameter rahasia (token)" in result["reputation"]["reason"]
    assert result["verdict"] == "INCONCLUSIVE"


def test_parameter_biasa_tetap_dicek():
    from cekdulu.analyzers.url import secret_param
    assert secret_param("https://toko.example/produk?id=12&page=2") == ""
    assert secret_param("https://masuk.example/cb#access_token=xyz") == "access_token"
    assert secret_param("https://toko.example/?code=") == ""
