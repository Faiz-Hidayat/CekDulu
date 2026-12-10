"""Tes offline: tipe file dikenali dari byte awal, tanpa menjalankan file."""

import zipfile

from cekdulu.analyzers.file import analyze_file, detect_file_type

CLEAN = {"status": "completed", "malicious": 0, "suspicious": 0, "harmless": 10, "undetected": 50}


def write(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_deteksi_tipe_dari_byte_awal(tmp_path):
    assert detect_file_type(write(tmp_path, "a", b"%PDF-1.7\n")) == "pdf"
    assert detect_file_type(write(tmp_path, "b", b"\x89PNG\r\n\x1a\n0000")) == "png"
    assert detect_file_type(write(tmp_path, "c", b"MZ\x90\x00")) == "exe"
    assert detect_file_type(write(tmp_path, "d", b"halo, ini teks biasa")) == "unknown"


def test_apk_dikenali_dari_isi_zip(tmp_path):
    apk = tmp_path / "undangan.zip"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("AndroidManifest.xml", "<manifest/>")
    plain = tmp_path / "foto.zip"
    with zipfile.ZipFile(plain, "w") as archive:
        archive.writestr("foto.txt", "bukan aplikasi")

    assert detect_file_type(apk) == "apk"
    assert detect_file_type(plain) == "zip"


def test_program_menyamar_jadi_pdf_mencurigakan(tmp_path):
    path = write(tmp_path, "upload.tmp", b"MZ\x90\x00 sintetis, bukan program asli")
    result = analyze_file(path, consent=False, filename="Surat_Tilang.pdf")
    assert result["file_type"] == "exe"
    assert result["verdict"] == "SUSPICIOUS"


def test_pdf_biasa_tidak_menaikkan_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr("cekdulu.analyzers.file.check_file_reputation", lambda sha, consent: CLEAN)
    path = write(tmp_path, "upload.tmp", b"%PDF-1.7 sintetis")
    result = analyze_file(path, consent=True, filename="jadwal.pdf")
    assert result["verdict"] == "NOT_FLAGGED"
    assert [c.id for c in result["checks"]] == [
        "check-file-hash", "check-file-reputation", "check-file-opentip", "check-file-type",
    ]
