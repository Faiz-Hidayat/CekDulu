"""Aturan keputusan: dari kumpulan bukti menjadi satu verdict.

Aturannya deterministik (input sama -> hasil sama) dan mengikuti AGENTS.md:
- Bukti kuat tetap berlaku walaupun cek lain gagal.
- NOT_FLAGGED hanya boleh kalau SEMUA cek wajib selesai tanpa temuan.
- Kalau bukti belum cukup, hasilnya INCONCLUSIVE (bukan "aman").
"""

from cekdulu.models import (
    COMPLETED,
    INCONCLUSIVE,
    NOT_FLAGGED,
    STRONG_FLAG,
    SUSPICIOUS,
    UNSAFE,
    WARNING,
    Check,
    Evidence,
)


def decide_verdict(checks: list[Check], evidence: list[Evidence]) -> str:
    signals = [item.signal for item in evidence]

    # Urutan if di bawah PENTING: yang paling berbahaya dicek duluan.
    if STRONG_FLAG in signals:
        return UNSAFE
    if WARNING in signals:
        return SUSPICIOUS

    required_done = all(check.status == COMPLETED for check in checks if check.required)
    if required_done:
        return NOT_FLAGGED
    return INCONCLUSIVE


def summarize(verdict: str, evidence: list[Evidence]) -> str:
    """Kalimat ringkas untuk pengguna. Tidak pernah mengklaim "100% aman"."""
    flagged = [item for item in evidence if item.signal in (STRONG_FLAG, WARNING)]

    if verdict == UNSAFE:
        return f"Ditemukan {len(flagged)} tanda bahaya, termasuk tanda kuat. Jangan ikuti instruksi pesan ini."
    if verdict == SUSPICIOUS:
        return f"Ditemukan {len(flagged)} tanda mencurigakan. Verifikasi lewat kontak resmi sebelum bertindak."
    if verdict == NOT_FLAGGED:
        return "Pemeriksaan wajib selesai tanpa temuan. Ini bukan jaminan aman; tetap waspada."
    return "Bukti belum cukup untuk menyimpulkan. Ada pemeriksaan wajib yang belum selesai."
