
"""Pemeriksaan URL: ciri lokal (tanpa membuka URL) + reputasi VirusTotal (perlu izin)."""

import ipaddress
import re
from urllib.parse import urlparse

from cekdulu.links import lookup_block_reason, secret_param, validate_url
from cekdulu.models import (
    Check, Evidence,
    COMPLETED, NOT_CHECKED, WARNING, UNKNOWN,
)
from cekdulu.policy import decide_verdict
from cekdulu.progress import progress
from cekdulu.reputation import check_url_opentip, check_url_reputation, opentip_check, virustotal_finding


# Penyingkat tautan menyembunyikan tujuan asli (sama dengan aturan di message.py).
SHORTENERS = {"bit.ly", "s.id", "tinyurl.com", "cutt.ly", "t.ly", "shorturl.at"}

# Kata yang sering dipakai halaman phishing. Kata ini juga WAJAR di situs resmi
# (mis. halaman login bank asli), jadi hanya dicatat, tidak menaikkan verdict.
NOTE_WORDS = {
    "verify", "verifikasi", "password", "login", "signin",
    "urgent", "free", "claim", "hadiah", "undian", "bonus",
}
NOTE_LIMITATION = (
    "Catatan ini juga muncul pada situs resmi, jadi tidak menaikkan verdict sendirian."
)
LONG_URL = 100


def local_url_signals(url):
    """Ciri URL yang bisa dibaca tanpa membukanya. Return [(signal, finding)].

    WARNING hanya untuk ciri yang jarang dipakai situs resmi.
    Ciri yang umum di situs resmi dicatat sebagai UNKNOWN (catatan).
    """
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    signals = []

    try:
        ipaddress.ip_address(hostname)
        signals.append((WARNING, "URL memakai alamat IP, bukan nama domain."))
    except ValueError:
        pass

    if "@" in parsed.netloc:
        signals.append((WARNING, "URL memakai tanda @ yang bisa menyamarkan tujuan asli."))

    if any(label.startswith("xn--") for label in hostname.split(".")):
        signals.append((WARNING, "Nama domain memakai huruf non-latin (punycode) yang bisa meniru domain lain."))

    if hostname in SHORTENERS:
        signals.append((WARNING, "URL memakai penyingkat tautan yang menyembunyikan alamat asli."))

    if parsed.scheme == "http":
        signals.append((UNKNOWN, "URL memakai koneksi HTTP tanpa enkripsi."))

    # Cocokkan KATA UTUH di path dan query saja, bukan di nama domain,
    # supaya "freedomhouse.org" tidak dianggap mengandung "free".
    words = set(re.split(r"[^a-z0-9]+", f"{parsed.path} {parsed.query}".lower()))
    for word in sorted(NOTE_WORDS & words):
        signals.append((UNKNOWN, f"URL mengandung kata '{word}'."))

    if len(url) > LONG_URL:
        signals.append((UNKNOWN, "URL lebih panjang dari biasanya."))

    return signals


def analyze_url(url, consent=False):
    if not validate_url(url):
        return None

    url = url.strip()
    local = local_url_signals(url)
    progress("Ciri URL diperiksa", "check-url-local", COMPLETED)
    findings = [finding for _, finding in local]

    checks = [
        Check(
            "check-url-local",
            "Pemeriksaan karakteristik URL",
            True,
            COMPLETED
        ),
        Check(
            "check-url-reputation",
            "Pemeriksaan reputasi URL",
            True,
            NOT_CHECKED
        )
    ]

    evidence = []

    for i, (signal, finding) in enumerate(local):
        evidence.append(
            Evidence(
                f"url-{i}",
                "check-url-local",
                signal,
                finding,
                limitations=[] if signal == WARNING else [NOTE_LIMITATION],
            )
        )

    blocked = lookup_block_reason(url)
    local_only = {"status": "not_checked", "reason": blocked}
    reputation = local_only if blocked else check_url_reputation(url, consent)
    signal, finding = virustotal_finding(checks[1], reputation, "URL")

    evidence.append(
        Evidence(
            "url-reputation",
            "check-url-reputation",
            signal,
            finding
        )
    )

    findings.append(finding)

    # Penyedia kedua: Kaspersky OpenTIP. Opsional, jadi tidak menghalangi NOT_FLAGGED,
    # tetapi temuan merah/oranye tetap menaikkan verdict.
    opentip = local_only if blocked else check_url_opentip(url, urlparse(url).hostname, consent)
    secondary = Check("check-url-opentip", "Reputasi URL (Kaspersky OpenTIP)", False,
                      source="Kaspersky OpenTIP", method="lookup")
    signal, finding, limitations = opentip_check(secondary, opentip, "URL")
    checks.append(secondary)
    evidence.append(Evidence("url-opentip", "check-url-opentip", signal, finding, limitations=limitations))
    progress("Cakupan reputasi URL tercatat", checks[1].id, checks[1].status)
    findings.append(finding)

    # Menggunakan verdict engine teman
    verdict = decide_verdict(checks, evidence)

    return {
        "verdict": verdict,
        "findings": findings,
        "reputation": reputation,
        "opentip": opentip,
        "checks": checks,
        "evidence": evidence
    }

if __name__ == "__main__":
    url = input("Masukkan URL: ")

    consent = input(
        "Izinkan pemeriksaan melalui VirusTotal? (y/n): "
    )

    result = analyze_url(url, consent.lower() == "y")

    labels = {
        "UNSAFE": "Tidak Aman",
        "SUSPICIOUS": "Mencurigakan",
        "NOT_FLAGGED": "Tidak Terindikasi Berbahaya",
        "INCONCLUSIVE": "Belum Dapat Disimpulkan"
    }

    if result is None:
        print("Format URL tidak valid.")

    else:
        print("\nStatus:", labels[result["verdict"]])
        print("Hasil pemeriksaan:")

        for finding in result["findings"]:
            print("-", finding)
