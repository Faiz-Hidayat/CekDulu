"""Pemeriksaan file dan hash SHA-256.

- File dibaca secara statis: dihitung hash-nya dan dikenali tipenya dari beberapa
  byte awal (magic bytes). File TIDAK PERNAH dijalankan atau dibuka aplikasinya.
- Yang dikirim ke VirusTotal hanya hash, dan hanya dengan izin pengguna.
"""

import hashlib
import re
import zipfile

from cekdulu.reputation import check_file_reputation, check_opentip, opentip_check, virustotal_finding
from cekdulu.analyzers.apk import analyze_apk
from cekdulu.progress import progress

from cekdulu.models import (
    Check, Evidence,
    COMPLETED, NOT_CHECKED, WARNING, UNKNOWN,
)
from cekdulu.policy import decide_verdict

SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")

# Tipe yang bisa langsung dijalankan / dipasang di perangkat.
RUNNABLE = {"exe", "elf", "apk", "macho"}

# Ekstensi yang "terlihat aman" bagi pengguna awam: dokumen dan gambar.
HARMLESS_LOOKING = {
    ".pdf", ".txt", ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".doc", ".docx", ".xls", ".xlsx", ".mp4", ".mp3",
}

TYPE_LABELS = {
    "exe": "program Windows (.exe/.dll)",
    "elf": "program Linux",
    "macho": "program macOS",
    "apk": "aplikasi Android (.apk)",
    "zip": "arsip ZIP",
    "pdf": "dokumen PDF",
    "png": "gambar PNG",
    "jpeg": "gambar JPEG",
    "gif": "gambar GIF",
    "webp": "gambar WebP",
    "unknown": "tipe tidak dikenali (mungkin teks biasa)",
}


def is_sha256(text):
    return bool(SHA256_PATTERN.match((text or "").strip()))


def calculate_sha256(file_path):
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        while True:
            chunk = file.read(8192)

            if not chunk:
                break

            sha256.update(chunk)

    return sha256.hexdigest()


def detect_file_type(file_path):
    """Kenali tipe file dari byte awalnya. Return salah satu kunci TYPE_LABELS."""
    with open(file_path, "rb") as file:
        head = file.read(16)

    if head.startswith(b"MZ"):
        return "exe"
    if head.startswith(b"\x7fELF"):
        return "elf"
    if head[:4] in (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe"):
        return "macho"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"PK\x03\x04"):
        # APK adalah ZIP yang berisi AndroidManifest.xml. Hanya daftar isinya
        # yang dibaca; tidak ada file yang diekstrak.
        try:
            with zipfile.ZipFile(file_path) as archive:
                if "AndroidManifest.xml" in archive.namelist():
                    return "apk"
        except zipfile.BadZipFile:
            pass
        return "zip"
    return "unknown"


def type_evidence(file_type, filename):
    """Bukti dari tipe file. Return (signal, finding, limitations)."""
    label = TYPE_LABELS[file_type]
    extension = ""
    if filename and "." in filename:
        extension = "." + filename.rsplit(".", 1)[1].lower()

    if file_type in RUNNABLE and extension in HARMLESS_LOOKING:
        return (
            WARNING,
            f"Nama file berakhiran {extension}, tetapi isinya {label}. "
            "Penyamaran seperti ini sering dipakai untuk menipu.",
            ["Tipe dikenali dari byte awal file; file tidak dijalankan."],
        )
    if file_type in RUNNABLE:
        return (
            UNKNOWN,
            f"File ini adalah {label}. Jangan dipasang atau dijalankan jika didapat dari chat atau sumber tidak resmi.",
            ["Tipe file saja tidak menentukan file berbahaya atau tidak."],
        )
    return (
        UNKNOWN,
        f"Isi file dikenali sebagai {label}.",
        ["Tipe dikenali dari byte awal file; file tidak dibuka."],
    )


def analyze_hash(sha256, consent=False):
    """Cek reputasi satu hash SHA-256. Dipakai untuk hash yang ditempel maupun hasil hitung file."""
    sha256 = sha256.strip().lower()
    progress("SHA-256 siap diperiksa", "check-file-hash", COMPLETED)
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

    signal, finding = virustotal_finding(checks[1], reputation, "file")
    evidence = [Evidence("file-reputation", "check-file-reputation", signal, finding)]

    # Penyedia kedua (opsional): Kaspersky OpenTIP, hanya hash yang dikirim.
    opentip = check_opentip("hash", sha256, consent)
    secondary = Check("check-file-opentip", "Reputasi file (Kaspersky OpenTIP)", False,
                      source="Kaspersky OpenTIP", method="lookup")
    secondary_signal, secondary_finding, limitations = opentip_check(secondary, opentip, "file")
    checks.append(secondary)
    evidence.append(Evidence("file-opentip", "check-file-opentip", secondary_signal, secondary_finding, limitations=limitations))
    progress("Cakupan reputasi file tercatat", checks[1].id, checks[1].status)

    verdict = decide_verdict(checks, evidence)

    return {
        "sha256": sha256,
        "verdict": verdict,
        "findings": [finding, secondary_finding],
        "reputation": reputation,
        "checks": checks,
        "evidence": evidence
    }


def analyze_file(file_path, consent=False, filename=""):
    progress("Membaca tipe file", "check-file-type")
    file_type = detect_file_type(file_path)
    progress("Tipe file diperiksa", "check-file-type", COMPLETED)
    progress("Menghitung SHA-256", "check-file-hash")
    result = analyze_hash(calculate_sha256(file_path), consent)
    signal, finding, limitations = type_evidence(file_type, filename)
    result["checks"].append(Check("check-file-type", "Deteksi tipe file", True, COMPLETED))
    result["evidence"].insert(0, Evidence("file-type", "check-file-type", signal, finding, limitations=limitations))
    result["findings"].insert(0, finding)
    result["file_type"] = file_type

    # APK: baca izin dari AndroidManifest.xml secara statis (tidak dipasang/dijalankan).
    if file_type == "apk" or filename.lower().endswith(".apk"):
        progress("Membaca manifest Android", "check-apk-manifest")
        check, item, meta = analyze_apk(file_path)
        result["checks"].append(check)
        result["evidence"].insert(1, item)
        result["findings"].insert(1, item.finding)
        result["apk"] = meta
        progress("Cakupan manifest Android tercatat", check.id, check.status)

    result["verdict"] = decide_verdict(result["checks"], result["evidence"])
    return result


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
