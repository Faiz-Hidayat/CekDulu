"""Alur utama: pesan masuk -> cek dijalankan -> verdict keluar.

Satu alur kasus: tautan yang ditemukan di pesan diperiksa dengan analyzer URL
yang sama dengan menu "Cek URL", lalu semua bukti diputuskan bersama.
"""

import re
from dataclasses import replace

from cekdulu.analyzers.message import CHECK_ID, analyze_message, find_links
from cekdulu.analyzers.url import analyze_url, validate_url
from cekdulu.models import COMPLETED, NOT_CHECKED, UNKNOWN, Check, Evidence, LinkResult, Report
from cekdulu.policy import decide_verdict, summarize

URL_CHECK_ID = "check-url-reputation"
MAX_LINKS = 5   # batasi panggilan ke penyedia per pesan


def normalize_link(link):
    """Ubah tautan dari pesan jadi URL yang bisa diperiksa. None kalau tidak valid.

    Bentuk "contoh[.]com" dikembalikan jadi "contoh.com". Tautan tanpa skema
    dianggap https:// (tautan TIDAK dibuka; ini hanya untuk lookup reputasi).
    """
    url = link.replace("[.]", ".")
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "https://" + url
    return url if validate_url(url) else None


def check_link(number, link, consent):
    """Periksa satu tautan. Return (LinkResult, checks, evidence) dengan id unik per tautan."""
    artifact_id = f"live-url-{number}"
    url = normalize_link(link)

    if url is None:
        check = Check(
            f"{URL_CHECK_ID}-{number}", f"Cek tautan {number}", True, NOT_CHECKED,
            artifact_id=artifact_id, method="lookup", reason="Bentuk tautan tidak dapat dibaca.",
        )
        note = Evidence(
            f"link{number}-invalid", check.id, UNKNOWN,
            "Bentuk tautan tidak dapat dibaca, jadi tidak diperiksa.", quote=link,
        )
        return LinkResult(artifact_id, link, decide_verdict([check], [])), [check], [note]

    result = analyze_url(url, consent)
    local_id = f"check-url-local-{number}"
    reputation_id = f"{URL_CHECK_ID}-{number}"
    renamed = {
        "check-url-local": local_id,
        URL_CHECK_ID: reputation_id,
        "check-url-opentip": f"check-url-opentip-{number}",
    }

    checks = []
    for check in result["checks"]:
        is_reputation = check.id == URL_CHECK_ID
        if check.id == "check-url-opentip":
            checks.append(replace(check, id=renamed[check.id], artifact_id=artifact_id,
                                  label=f"Reputasi tautan {number} (Kaspersky)"))
            continue
        checks.append(replace(
            check,
            id=renamed[check.id],
            label=f"{'Reputasi' if is_reputation else 'Ciri'} tautan {number}",
            artifact_id=artifact_id,
            source="VirusTotal" if is_reputation else "",
            method="lookup" if is_reputation else "static",
            reason=result["reputation"].get("reason", "") if is_reputation else "",
        ))

    evidence = [
        replace(item, id=f"link{number}-{item.id}", check_id=renamed[item.check_id], quote=item.quote or link)
        for item in result["evidence"]
    ]
    return LinkResult(artifact_id, link, result["verdict"]), checks, evidence


def check_message(text: str, consent: bool = False) -> Report:
    text = text.strip()
    if not text:
        raise ValueError("Pesan kosong. Masukkan teks yang ingin diperiksa.")

    # 1. Cek konteks pesan (lokal, selalu jalan)
    context_check = Check(
        id=CHECK_ID, label="Tinjau konteks pesan", required=True, status=COMPLETED,
        artifact_id="live-message", method="context",
    )
    checks = [context_check]
    evidence = analyze_message(text)

    # 2. Setiap tautan diperiksa: ciri lokal selalu, reputasi hanya dengan izin.
    links = find_links(text)
    link_results = []
    for number, link in enumerate(links[:MAX_LINKS], start=1):
        link_result, link_checks, link_evidence = check_link(number, link, consent)
        link_results.append(link_result)
        checks.extend(link_checks)
        evidence.extend(link_evidence)

    if len(links) > MAX_LINKS:
        skipped = Check(
            "check-url-skipped", "Tautan lain di pesan", True, NOT_CHECKED,
            artifact_id="live-message", method="lookup",
            reason=f"Hanya {MAX_LINKS} tautan pertama yang diperiksa.",
        )
        checks.append(skipped)
        evidence.append(Evidence(
            "evidence-link-skipped", skipped.id, UNKNOWN,
            f"{len(links) - MAX_LINKS} tautan lain tidak diperiksa.",
        ))

    # 3. Putuskan verdict dari SEMUA bukti (pesan + tautan)
    verdict = decide_verdict(checks, evidence)
    return Report(
        verdict=verdict,
        summary=summarize(verdict, evidence),
        checks=checks,
        evidence=evidence,
        links=links,
        link_results=link_results,
    )
