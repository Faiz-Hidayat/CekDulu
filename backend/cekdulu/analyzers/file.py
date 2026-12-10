
import hashlib
from cekdulu.reputation import check_file_reputation

from cekdulu.models import (
    Check, Evidence,
    COMPLETED, NOT_CHECKED, FAILED, RATE_LIMITED,
    WARNING, STRONG_FLAG, NO_FLAG, UNKNOWN
)
from cekdulu.policy import decide_verdict

def calculate_sha256(file_path):
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        while True:
            chunk = file.read(8192)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()


def analyze_file(file_path, consent=False):
    sha256 = calculate_sha256(file_path)
    reputation = check_file_reputation(sha256, consent)

    checks = [
        Check(
            "check-file-hash",
            "Perhitungan SHA-256",
            True,
            COMPLETED
        ),
        Check(
            "check-file-reputation",
            "Pemeriksaan reputasi file",
            True,
            NOT_CHECKED
        )
    ]

    evidence = []

    if reputation["status"] == "completed":
        malicious = reputation["malicious"]
        suspicious = reputation["suspicious"]
        harmless = reputation["harmless"]
        undetected = reputation["undetected"]

        if malicious >= 3:
            signal = STRONG_FLAG
            finding = (
                f"{malicious} layanan keamanan "
                "menandai file sebagai berbahaya."
            )

        elif malicious > 0 or suspicious > 0:
            signal = WARNING
            finding = (
                f"{malicious} deteksi berbahaya dan "
                f"{suspicious} deteksi mencurigakan ditemukan."
            )

        elif harmless > 0 or undetected > 0:
            signal = NO_FLAG
            finding = (
                "Tidak ditemukan indikasi berbahaya "
                "dalam laporan VirusTotal."
            )

        else:
            signal = UNKNOWN
            finding = "Data reputasi file belum cukup."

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
            "file-reputation",
            "check-file-reputation",
            signal,
            finding
        )
    )

    verdict = decide_verdict(checks, evidence)

    return {
        "sha256": sha256,
        "verdict": verdict,
        "findings": [finding],
        "reputation": reputation,
        "checks": checks,
        "evidence": evidence
    }


if __name__ == "__main__":
    file_path = input("Masukkan lokasi file: ").strip('"')

    consent = input(
        "Izinkan pemeriksaan hash melalui VirusTotal? (y/n): "
    )

    try:
        result = analyze_file(
            file_path,
            consent.lower() == "y"
        )

        print("Verdict:", result["verdict"])

        for finding in result["findings"]:
            print("-", finding)

        for key, value in result["reputation"].items():
            print(f"{key}: {value}")

    except OSError:
        print("File tidak ditemukan atau tidak dapat dibaca.")
