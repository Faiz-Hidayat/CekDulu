"""Tes offline: aturan pola penipuan Indonesia yang umum (pesan sintetis)."""

import pytest

from cekdulu.analyzers.message import analyze_message
from cekdulu.pipeline import check_message


def rule_ids(text):
    return {item.id for item in analyze_message(text)}


@pytest.mark.parametrize("text", [
    "Halo kak, paket kamu tertahan di gudang, cek resi di tautan berikut",
    "KURIR DEMO: kiriman Anda gagal dikirim karena alamat kurang lengkap",
])
def test_paket_tertahan(text):
    assert "evidence-paket-tertahan" in rule_ids(text)


@pytest.mark.parametrize("text", [
    "Dicari kerja paruh waktu, cukup like dan follow akun, komisi per tugas Rp50.000",
    "Lowongan part time dari HP, tugas rating hotel dibayar harian",
])
def test_kerja_tugas(text):
    assert "evidence-kerja-tugas" in rule_ids(text)


@pytest.mark.parametrize("text", [
    "Untuk verifikasi hadiah, kirimkan foto KTP dan selfie Anda",
    "Mohon lampirkan nomor rekening untuk pencairan dana",
])
def test_minta_data_pribadi(text):
    assert "evidence-minta-data-pribadi" in rule_ids(text)


@pytest.mark.parametrize("text", [
    "Paketnya sudah sampai ya, makasih",
    "Besok kerja kelompok DDP di perpustakaan jam 10",
    "Jangan kirim foto KTP ke siapa pun lewat chat",
])
def test_pesan_biasa_tidak_kena_aturan_baru(text):
    assert not rule_ids(text) & {"evidence-paket-tertahan", "evidence-kerja-tugas", "evidence-minta-data-pribadi"}


def test_modus_kurir_lengkap_unsafe():
    report = check_message("Paket kamu tertahan. Install aplikasi Cek_Resi.apk untuk melacak, segera!")
    assert report.verdict == "UNSAFE"
