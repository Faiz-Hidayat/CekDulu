"""Metadata APK statis: izin dibaca dari AndroidManifest.xml tanpa menjalankan apa pun."""

import zipfile

import pytest

from apk_fixture import build_apk, build_manifest
from cekdulu.analyzers.apk import MAX_MANIFEST_BYTES, ManifestError, read_manifest
from cekdulu.analyzers.file import analyze_file
from cekdulu.models import FAILED, NO_FLAG, UNKNOWN, WARNING
from cekdulu.report_json import to_file_case_report

SMS = "android.permission.RECEIVE_SMS"
READ_SMS = "android.permission.READ_SMS"
INTERNET = "android.permission.INTERNET"
ACCESSIBILITY = "android.permission.BIND_ACCESSIBILITY_SERVICE"
CONTACTS = "android.permission.READ_CONTACTS"


def manifest_parts(result):
    check = next(c for c in result["checks"] if c.id == "check-apk-manifest")
    item = next(e for e in result["evidence"] if e.id == "apk-manifest")
    return check, item


def test_membaca_paket_versi_dan_izin(tmp_path):
    path = build_apk(tmp_path / "kasir.apk", package="id.contoh.kasir", permissions=[INTERNET, CONTACTS])
    meta = read_manifest(path)
    assert meta["package"] == "id.contoh.kasir"
    assert meta["version_name"] == "1.2" and meta["version_code"] == "3"
    assert meta["min_sdk"] == "24" and meta["target_sdk"] == "34"
    assert meta["permissions"] == [INTERNET, CONTACTS]


def test_izin_sms_dan_aksesibilitas_jadi_peringatan(tmp_path):
    path = build_apk(tmp_path / "undangan.apk", permissions=[INTERNET, SMS, READ_SMS], services=[ACCESSIBILITY])
    result = analyze_file(path, consent=False, filename="undangan.apk")
    check, item = manifest_parts(result)
    assert check.status == "completed" and check.required
    assert item.signal == WARNING
    assert "OTP" in item.finding and "aksesibilitas" in item.finding
    assert "RECEIVE_SMS" in item.raw and "BIND_ACCESSIBILITY_SERVICE" in item.raw
    assert result["verdict"] == "SUSPICIOUS"     # peringatan tetap berlaku walau reputasi belum dicek
    assert result["apk"]["bound_permissions"] == [ACCESSIBILITY]


def test_izin_biasa_tidak_ditandai(tmp_path):
    result = analyze_file(build_apk(tmp_path / "kalkulator.apk", permissions=[INTERNET]), filename="kalkulator.apk")
    _, item = manifest_parts(result)
    assert item.signal == NO_FLAG
    assert result["verdict"] == "INCONCLUSIVE"   # reputasi wajib belum dicek -> belum bisa disimpulkan


def test_izin_sensitif_lain_hanya_dicatat(tmp_path):
    _, item = manifest_parts(analyze_file(build_apk(tmp_path / "a.apk", permissions=[CONTACTS]), filename="a.apk"))
    assert item.signal == UNKNOWN and "kontak" in item.finding


def test_string_pool_utf8_dan_nama_atribut_disamarkan(tmp_path):
    utf8 = read_manifest(build_apk(tmp_path / "u.apk", package="id.utf8", permissions=[SMS], utf8=True))
    assert utf8["package"] == "id.utf8" and utf8["permissions"] == [SMS]
    hidden = read_manifest(build_apk(tmp_path / "h.apk", package="id.samar", permissions=[SMS], hide_names=True))
    assert hidden["permissions"] == [SMS] and hidden["version_name"] == "1.2"


def test_manifest_rusak_tidak_membuat_crash(tmp_path):
    path = build_apk(tmp_path / "rusak.apk", manifest=b"\x03\x00\x08\x00\xff\xff\x00\x00" + b"\x01" * 40)
    result = analyze_file(path, filename="rusak.apk")
    check, item = manifest_parts(result)
    assert check.status == FAILED and "tidak dapat dibaca" in check.reason
    assert item.signal == UNKNOWN
    assert result["verdict"] == "INCONCLUSIVE"


def test_manifest_terlalu_besar_ditolak(tmp_path):
    path = build_apk(tmp_path / "besar.apk", manifest=b"\x00" * (MAX_MANIFEST_BYTES + 1))
    with pytest.raises(ManifestError, match="terlalu besar"):
        read_manifest(path)


def test_apk_menyamar_sebagai_pdf_tetap_diperiksa(tmp_path):
    path = build_apk(tmp_path / "tagihan.pdf", permissions=[READ_SMS])
    result = analyze_file(path, filename="tagihan.pdf")
    assert result["file_type"] == "apk"
    assert result["evidence"][0].signal == WARNING          # ekstensi menyamar
    _, item = manifest_parts(result)
    assert item.signal == WARNING


def test_zip_biasa_tidak_dianggap_apk(tmp_path):
    path = tmp_path / "foto.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("foto.txt", "bukan apk")
    result = analyze_file(path, filename="foto.zip")
    assert all(c.id != "check-apk-manifest" for c in result["checks"])


def test_laporan_menampilkan_ringkasan_izin(tmp_path):
    path = build_apk(tmp_path / "undangan.apk", package="id.contoh.undangan", permissions=[SMS])
    data = to_file_case_report(analyze_file(path, filename="undangan.apk"), "undangan.apk", 1234)
    entry = next(e for e in data["evidence"] if e["id"] == "apk-manifest")
    assert "Paket: id.contoh.undangan" in entry["rawResult"]
    check = next(c for c in data["checks"] if c["id"] == "check-apk-manifest")
    assert check["source"] == "Pembaca manifest CekDulu (lokal)" and check["method"] == "static"
