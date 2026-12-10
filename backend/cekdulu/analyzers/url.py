
import ipaddress
from urllib.parse import urlparse

from cekdulu.models import (
    Check, Evidence,
    COMPLETED, NOT_CHECKED, FAILED,
    WARNING, STRONG_FLAG, NO_FLAG, UNKNOWN
)
from cekdulu.policy import decide_verdict
from cekdulu.reputation import check_url_reputation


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


def analyze_url(url, consent=False):
    if not validate_url(url):
        return None

    url = url.strip()
    parsed = urlparse(url)
    hostname = parsed.hostname
    findings = []

    # Pemeriksaan karakteristik URL
    if parsed.scheme == "http":
        findings.append("URL menggunakan koneksi HTTP.")

    try:
        ipaddress.ip_address(hostname)
        findings.append("URL menggunakan alamat IP.")
    except ValueError:
        pass

    if "@" in parsed.netloc:
        findings.append("URL berpotensi menyamarkan tujuan asli.")

    suspicious_words = [
        "verify", "password", "login",
        "urgent", "free", "claim"
    ]

    for word in suspicious_words:
        if word in url.lower():
            findings.append(f"URL mengandung kata '{word}'.")

    if len(url) > 100:
        findings.append("URL memiliki panjang yang tidak biasa.")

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

    for i, finding in enumerate(findings):
        evidence.append(
            Evidence(
                f"url-{i}",
                "check-url-local",
                WARNING,
                finding
            )
        )

    # Pemeriksaan reputasi VirusTotal
    reputation = check_url_reputation(url, consent)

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

    evidence.append(
        Evidence(
            "url-reputation",
            "check-url-reputation",
            signal,
            finding
        )
    )

    findings.append(finding)

    # Menggunakan verdict engine teman
    verdict = decide_verdict(checks, evidence)

    return {
        "verdict": verdict,
        "findings": findings,
        "reputation": reputation,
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
