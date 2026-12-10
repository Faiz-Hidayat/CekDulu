"""Tes offline dengan pesan sintetis (bukan pesan asli siapa pun).

Jalankan dari folder backend:  python3 -m pytest
"""

from cekdulu.analyzers.message import analyze_message, find_links
from cekdulu.models import COMPLETED, FAILED, NOT_CHECKED, STRONG_FLAG, WARNING, Check, Evidence
from cekdulu.pipeline import check_message
from cekdulu.policy import decide_verdict


def rule_ids(text):
    return {item.id for item in analyze_message(text)}


# --- analyzer -----------------------------------------------------------------

def test_minta_otp_terdeteksi():
    assert "evidence-minta-otp" in rule_ids("Halo kak, tolong kirimkan kode OTP yang barusan masuk ya")


def test_larangan_otp_dari_bank_tidak_dianggap_permintaan():
    text = "BANK DEMO: JANGAN berikan kode OTP kepada siapa pun, termasuk petugas."
    assert "evidence-minta-otp" not in rule_ids(text)


def test_file_apk_terdeteksi():
    assert "evidence-file-apk" in rule_ids("Buka aplikasi Undangan_Digital.apk untuk melihat undangan.")
    assert "evidence-file-apk" not in rule_ids("Dokumentasi kelas menyebut Kalkulator.apk.")


def test_lowongan_minta_deposit():
    text = "Untuk lanjut seleksi,\ntransfer deposit Rp175.000.\nInfo seleksi: lowongan[.]example"
    ids = rule_ids(text)
    assert "evidence-minta-transfer" in ids


def test_kutipan_berisi_teks_asli():
    [item] = [e for e in analyze_message("Mohon segera transfer biaya admin") if e.id == "evidence-minta-transfer"]
    assert "transfer" in item.quote


def test_pesan_biasa_tidak_ada_temuan():
    assert analyze_message("Besok kelas DDP pindah ke ruang 2.2304 ya") == []


def test_find_links_menangkap_berbagai_bentuk():
    links = find_links("cek https://kampus.example/info dan lowongan[.]example serta bit.ly/abc")
    assert "https://kampus.example/info" in links
    assert "lowongan[.]example" in links
    assert any("bit.ly" in link for link in links)


# --- policy -------------------------------------------------------------------

def make(signal):
    return Evidence(id="x", check_id="c", signal=signal, finding="f")


def test_bukti_kuat_tetap_unsafe_walau_cek_lain_gagal():
    checks = [Check("a", "a", True, COMPLETED), Check("b", "b", True, FAILED)]
    assert decide_verdict(checks, [make(STRONG_FLAG)]) == "UNSAFE"


def test_warning_jadi_suspicious():
    assert decide_verdict([Check("a", "a", True, COMPLETED)], [make(WARNING)]) == "SUSPICIOUS"


def test_cek_wajib_belum_selesai_jadi_inconclusive():
    checks = [Check("a", "a", True, COMPLETED), Check("b", "b", True, NOT_CHECKED)]
    assert decide_verdict(checks, []) == "INCONCLUSIVE"


def test_semua_cek_wajib_selesai_tanpa_temuan_jadi_not_flagged():
    assert decide_verdict([Check("a", "a", True, COMPLETED)], []) == "NOT_FLAGGED"


# --- pipeline -----------------------------------------------------------------

def test_pipeline_pesan_ada_link_tanpa_tanda_bahaya_inconclusive():
    report = check_message("Pengumuman lengkap ada di kampus.example/pengumuman")
    assert report.verdict == "INCONCLUSIVE"
    assert report.links == ["kampus.example/pengumuman"]


def test_pipeline_pesan_kosong_ditolak():
    try:
        check_message("   ")
    except ValueError:
        return
    raise AssertionError("pesan kosong seharusnya ditolak")


# --- format JSON untuk frontend -------------------------------------------------

def test_report_json_sesuai_bentuk_case_report():
    from cekdulu.report_json import to_case_report

    text = "Untuk lanjut seleksi, transfer deposit Rp175.000. Info: lowongan[.]example"
    data = to_case_report(check_message(text), text)

    assert data["mode"] == "live"
    assert data["verdict"] == "SUSPICIOUS"
    assert data["status"] == "partial"  # reputasi tautan belum dicek
    assert {a["kind"] for a in data["artifacts"]} == {"message", "url"}
    check_ids = {c["id"] for c in data["checks"]}
    assert all(e["checkId"] in check_ids for e in data["evidence"])
    assert data["actions"][0]["evidenceIds"] == ["evidence-minta-transfer"]
