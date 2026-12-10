
"""Pemeriksaan URL: ciri lokal (tanpa membuka URL) + reputasi VirusTotal (perlu izin)."""

import ipaddress
import re
from urllib.parse import urlparse

from cekdulu.models import (
    Check, Evidence,
    COMPLETED, NOT_CHECKED, FAILED, RATE_LIMITED,
    WARNING, STRONG_FLAG, NO_FLAG, UNKNOWN
)
from cekdulu.policy import decide_verdict
from cekdulu.reputation import check_url_opentip, check_url_reputation, opentip_finding


def validate_url(url):
    url = url.strip()

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return False

        if not parsed.hostname:
            return False

        return True

    except ValueError:
        return False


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


# Nama parameter yang biasanya membawa rahasia sekali pakai.
SECRET_PARAMS = {
    "token", "access_token", "id_token", "auth", "otp", "code", "kode", "key", "apikey", "api_key",
    "session", "sessionid", "sid", "sig", "signature", "reset", "password", "pass", "secret",
}


def secret_param(url):
    """Nama parameter rahasia pertama di query/fragment URL, atau "" bila tidak ada."""
    parsed = urlparse(url)
    for part in (parsed.query, parsed.fragment):
        for pair in part.split("&"):
            name, has_value, value = pair.partition("=")
            if has_value and value and name.strip().lower() in SECRET_PARAMS:
                return name.strip().lower()
    return ""


def analyze_url(url, consent=False):
    if not validate_url(url):
        return None

    url = url.strip()
    local = local_url_signals(url)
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

    # URL bertoken (reset password, login sekali pakai, OTP) tetap lokal walau
    # pengguna sudah setuju cek eksternal: token di dalamnya bisa dipakai orang lain.
    secret = secret_param(url)
    if secret:
        consent = False
        private_reason = (f"URL memuat parameter rahasia ({secret}), jadi tidak dikirim ke layanan eksternal. "
                          "Buka hanya jika Anda yakin pengirimnya resmi.")

    # Pemeriksaan reputasi VirusTotal
    reputation = check_url_reputation(url, consent)
    if secret:
        reputation = {"status": "not_checked", "reason": private_reason}

    if reputation["status"] == "completed":
        malicious = reputation["malicious"]
        suspicious = reputation["suspicious"]
        harmless = reputation["harmless"]

        if malicious >= 3:
            signal = STRONG_FLAG
            finding = (
                f"{malicious} layanan keamanan "
                "menandai URL sebagai berbahaya."
            )

        elif malicious > 0 or suspicious > 0:
            signal = WARNING
            finding = (
                f"{malicious} deteksi berbahaya dan "
                f"{suspicious} deteksi mencurigakan ditemukan."
            )

        elif harmless > 0:
            signal = NO_FLAG
            finding = (
                "Tidak ditemukan indikasi berbahaya "
                "dalam laporan VirusTotal."
            )

        else:
            signal = UNKNOWN
            finding = "Data reputasi belum cukup."

        if signal != UNKNOWN:
            checks[1].status = COMPLETED

    else:
        signal = UNKNOWN
        finding = reputation["reason"]

        if reputation["status"] == "error":
            checks[1].status = FAILED
        elif reputation["status"] == "rate_limited":
            checks[1].status = RATE_LIMITED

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
    opentip = check_url_opentip(url, urlparse(url).hostname, consent)
    if secret:
        opentip = {"status": "not_checked", "reason": private_reason}
    signal, status, finding, limitations = opentip_finding(opentip, "URL")
    checks.append(Check(
        "check-url-opentip", "Reputasi URL (Kaspersky OpenTIP)", False, status,
        source="Kaspersky OpenTIP", method="lookup",
        reason="" if status == COMPLETED else finding,
    ))
    evidence.append(Evidence("url-opentip", "check-url-opentip", signal, finding, limitations=limitations))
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
