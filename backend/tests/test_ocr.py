"""Tes OCR lokal: penyusunan baris diuji offline dengan mesin palsu; satu tes memakai model asli bila terpasang."""

import cv2
import numpy as np
import pytest

from cekdulu.analyzers.ocr import extract_text, group_lines


def png(lines):
    image = np.full((80 + 70 * len(lines), 900, 3), 255, np.uint8)
    for index, line in enumerate(lines):
        cv2.putText(image, line, (20, 60 + index * 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (30, 30, 30), 2, cv2.LINE_AA)
    return cv2.imencode(".png", image)[1].tobytes()


def box(left, top, width=100, height=20):
    return [[left, top], [left + width, top], [left + width, top + height], [left, top + height]]


class FakeResult:
    def __init__(self, items):
        self.boxes = np.array([b for b, _, _ in items], dtype=float) if items else None
        self.txts = tuple(t for _, t, _ in items)
        self.scores = tuple(s for _, _, s in items)


def fake_engine(items):
    return lambda image: FakeResult(items)


def test_baris_disusun_atas_ke_bawah_dan_sejajar_digabung():
    items = [
        (box(300, 12), "10.42", 0.9),        # jam di kanan, sejajar dengan nama
        (box(10, 10), "Kurir Paket", 0.95),
        (box(10, 60), "Paket tertahan", 0.97),
        (box(10, 110), "noise", 0.2),        # keyakinan rendah dibuang
    ]
    assert group_lines(items) == ["Kurir Paket 10.42", "Paket tertahan"]


def test_hasil_lengkap_dengan_mesin_palsu():
    result = extract_text(png(["x"]), engine=fake_engine([(box(10, 10), "Halo kak", 0.9), (box(10, 50), "https://kurir.example", 0.8)]))
    assert result["status"] == "completed"
    assert result["text"] == "Halo kak\nhttps://kurir.example"
    assert result["lines"] == 2 and result["confidence"] == 0.85


def test_gambar_tanpa_teks():
    assert extract_text(png([]), engine=fake_engine([]))["status"] == "empty"


def test_bukan_gambar():
    assert extract_text(b"bukan gambar", engine=fake_engine([]))["status"] == "failed"


def test_mesin_galat_tidak_membocorkan_detail():
    def broken(image):
        raise RuntimeError("detail internal")
    result = extract_text(png(["x"]), engine=broken)
    assert result["status"] == "failed" and "internal" not in result["reason"]


def test_model_asli_membaca_pesan_sintetis():
    pytest.importorskip("rapidocr")
    result = extract_text(png(["Transfer biaya admin segera", "https://lowongan.example/daftar"]))
    assert result["status"] == "completed"
    assert "https://lowongan.example/daftar" in result["text"]


# --- Asal bukti: Tangkapan layar -> Teks -> Tautan --------------------------------

from cekdulu.pipeline import check_message
from cekdulu.report_json import safe_filename, to_case_report


def test_laporan_menyebut_tangkapan_layar_sebagai_asal_teks():
    text = "Transfer biaya admin segera ke https://lowongan.example/daftar"
    data = to_case_report(check_message(text), text, "screenshot", "C:\\Users\\kak\\Pictures\\chat lowongan.png")
    kinds = [a["kind"] for a in data["artifacts"]]
    assert kinds[:2] == ["screenshot", "message"]
    shot, message = data["artifacts"][0], data["artifacts"][1]
    assert shot["displayValue"] == "chat lowongan.png"          # tanpa folder pengguna
    assert message["parentId"] == "live-screenshot" and message["extractionStatus"] == "confirmed"
    link = next(a for a in data["artifacts"] if a["kind"] == "url")
    assert link["parentId"] == "live-message"
    assert data["checks"][0]["id"] == "check-screenshot-ocr" and data["checks"][0]["method"] == "extraction"
    assert data["verdict"] == "SUSPICIOUS"


def test_pesan_biasa_tidak_berubah():
    data = to_case_report(check_message("Halo, besok kuliah jam 8"), "Halo, besok kuliah jam 8")
    assert [a["kind"] for a in data["artifacts"]] == ["message"]
    assert all(c["id"] != "check-screenshot-ocr" for c in data["checks"])


def test_nama_file_dibersihkan():
    assert safe_filename("../../rahasia/\x00foto.png") == "foto.png"
    assert safe_filename("") == "Gambar"
    assert len(safe_filename("a" * 300 + ".png")) == 120
