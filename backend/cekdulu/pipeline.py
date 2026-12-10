"""Alur utama: pesan masuk -> cek dijalankan -> verdict keluar.

Nanti, kalau tim sudah mengizinkan FastAPI, endpoint API cukup memanggil
check_message() dari file ini.
"""

from cekdulu.analyzers.message import CHECK_ID, analyze_message, find_links
from cekdulu.models import COMPLETED, NOT_CHECKED, UNKNOWN, Check, Evidence, Report
from cekdulu.policy import decide_verdict, summarize

URL_CHECK_ID = "check-url-reputation"


def check_message(text: str) -> Report:
    text = text.strip()
    if not text:
        raise ValueError("Pesan kosong. Masukkan teks yang ingin diperiksa.")

    # 1. Cek konteks pesan (lokal, selalu jalan)
    context_check = Check(id=CHECK_ID, label="Tinjau konteks pesan", required=True, status=COMPLETED)
    checks = [context_check]
    evidence = analyze_message(text)

    # 2. Kalau ada link, reputasinya WAJIB dicek. Tapi cek itu butuh API
    #    eksternal + izin pengguna, jadi untuk sekarang statusnya not_checked.
    links = find_links(text)
    if links:
        checks.append(Check(id=URL_CHECK_ID, label="Cek reputasi tautan", required=True, status=NOT_CHECKED))
        evidence.append(
            Evidence(
                id="evidence-link-found",
                check_id=CHECK_ID,
                signal=UNKNOWN,
                finding=f"Ditemukan {len(links)} tautan. Tautan tidak dibuka; reputasinya belum diperiksa.",
                quote=", ".join(links),
            )
        )

    # 3. Putuskan verdict
    verdict = decide_verdict(checks, evidence)
    return Report(
        verdict=verdict,
        summary=summarize(verdict, evidence),
        checks=checks,
        evidence=evidence,
        links=links,
    )
