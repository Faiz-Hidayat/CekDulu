
import os
import base64
import math
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

from cekdulu.models import COMPLETED, FAILED, NOT_CHECKED, RATE_LIMITED, NO_FLAG, STRONG_FLAG, UNKNOWN, WARNING
from cekdulu.links import is_public_host, lookup_block_reason, validate_url
from cekdulu.progress import progress, timeout_for


def rate_limit(response, provider):
    now = datetime.now(timezone.utc)
    delay = 60
    headers = getattr(response, "headers", None)
    retry = headers.get("Retry-After") if headers is not None else None
    if isinstance(retry, str):
        try:
            delay = float(retry)
        except ValueError:
            try:
                moment = parsedate_to_datetime(retry)
                delay = (moment - now).total_seconds()
            except (TypeError, ValueError, OverflowError):
                pass
    if not math.isfinite(delay):
        delay = 60
    return {
        "status": "rate_limited",
        "reason": f"Kuota {provider} sedang habis. Coba lagi setelah jeda.",
        "retry_at": (now + timedelta(seconds=max(1, min(delay, 86_400)))).isoformat(),
    }


def check_url_reputation(url, consent=False):
    if not consent:
        return {
            "status": "not_checked",
            "reason": "Pengguna belum memberikan izin."
        }
    reason = lookup_block_reason(url) if validate_url(url) else "Alamat URL tidak valid."
    if reason:
        return {"status": "not_checked", "reason": reason}

    api_key = os.getenv("VIRUSTOTAL_API_KEY")

    if not api_key:
        return {
            "status": "not_checked",
            "coverage": "unavailable",
            "reason": "API key belum tersedia."
        }

    url_id = base64.urlsafe_b64encode(
        url.encode()
    ).decode().rstrip("=")

    endpoint = f"https://www.virustotal.com/api/v3/urls/{url_id}"

    return _virustotal_lookup(endpoint, api_key, "URL")


def check_file_reputation(sha256, consent=False):
    if not consent:
        return {
            "status": "not_checked",
            "reason": "Pengguna belum memberikan izin."
        }

    api_key = os.getenv("VIRUSTOTAL_API_KEY")

    if not api_key:
        return {
            "status": "not_checked",
            "coverage": "unavailable",
            "reason": "API key VirusTotal belum tersedia."
        }

    endpoint = f"https://www.virustotal.com/api/v3/files/{sha256}"

    return _virustotal_lookup(endpoint, api_key, "Hash file")


def _virustotal_lookup(endpoint, api_key, subject):
    label = "URL" if subject == "URL" else "hash file"
    progress(f"Memeriksa reputasi {label} di VirusTotal")
    try:
        response = requests.get(
            endpoint,
            headers={"x-apikey": api_key},
            timeout=timeout_for(10),
            allow_redirects=False,
        )

        if response.status_code == 404:
            return {
                "status": "not_checked",
                "coverage": "no_data",
                "reason": f"{subject} belum ditemukan di VirusTotal."
            }

        if response.status_code in (401, 403):
            return {
                "status": "error",
                "reason": "Kunci API VirusTotal ditolak. Periksa VIRUSTOTAL_API_KEY di backend/.env."
            }

        if response.status_code == 429:
            return rate_limit(response, "VirusTotal")

        if response.status_code != 200:
            return {
                "status": "error",
                "reason": f"VirusTotal tidak dapat menyelesaikan cek (HTTP {response.status_code})."
            }

        data = response.json()
        attributes = data["data"]["attributes"]
        stats = attributes["last_analysis_stats"]

        counts = {name: stats[name] for name in ("malicious", "suspicious", "harmless", "undetected")}
        if any(type(value) is not int or value < 0 for value in counts.values()):
            raise ValueError("Jumlah hasil reputasi tidak valid.")
        result = {"status": "completed", **counts}
        recorded_at = attributes.get("last_analysis_date")
        if type(recorded_at) is int:
            try:
                result["analyzed_at"] = datetime.fromtimestamp(recorded_at, timezone.utc).isoformat()
            except (OSError, OverflowError, ValueError):
                pass
        return result

    except (requests.RequestException, AttributeError, KeyError, TypeError, ValueError):
        return {
            "status": "error",
            "reason": f"Data reputasi {subject.lower()} tidak dapat diperoleh dari VirusTotal."
        }


def apply_lookup_status(check, result):
    check.reason = result.get("reason", "")
    check.retry_at = result.get("retry_at", "")
    if result["status"] == "error":
        check.status = FAILED
    elif result["status"] == "rate_limited":
        check.status = RATE_LIMITED
    check.coverage = result.get("coverage", "")


def virustotal_finding(check, result, subject):
    apply_lookup_status(check, result)
    if result["status"] != "completed":
        return UNKNOWN, check.reason

    malicious, suspicious = result["malicious"], result["suspicious"]
    if malicious >= 3:
        signal = STRONG_FLAG
        finding = f"{malicious} layanan keamanan menandai {subject} sebagai berbahaya."
    elif malicious or suspicious:
        signal = WARNING
        finding = f"{malicious} deteksi berbahaya dan {suspicious} deteksi mencurigakan ditemukan."
    elif result["harmless"]:
        signal = NO_FLAG
        finding = "Tidak ditemukan indikasi berbahaya dalam laporan VirusTotal."
    else:
        signal = UNKNOWN
        finding = "VirusTotal belum memberikan bukti reputasi yang cukup."
        check.coverage = "no_data"
        check.reason = finding
    check.status = COMPLETED
    return signal, finding


# --- Kaspersky OpenTIP: penyedia reputasi kedua ---------------------------------
OPENTIP_URL = "https://opentip.kaspersky.com/api/v1/search/"

# Zona OpenTIP -> arti untuk CekDulu. Grey berarti Kaspersky belum punya data.
OPENTIP_ZONES = {
    "Red": "berbahaya",
    "Orange": "tidak tepercaya",
    "Yellow": "berpotensi tidak diinginkan",
    "Green": "tidak ada temuan",
    "Grey": "belum ada data",
}


def check_opentip(kind, value, consent=False):
    """Cari reputasi di Kaspersky OpenTIP. kind: "hash", "url", atau "domain".

    Return {"status", "zone", "target", "reason"}. Hanya nilai yang dicari yang
    dikirim (hash/URL/domain), tidak pernah isi file atau pesan.
    """
    if not consent:
        return {"status": "not_checked", "reason": "Pengguna belum memberikan izin."}
    if kind == "url":
        reason = lookup_block_reason(value) if validate_url(value) else "Alamat URL tidak valid."
        if reason:
            return {"status": "not_checked", "reason": reason}
    if kind == "domain" and not is_public_host(value):
        return {"status": "not_checked", "reason": "Alamat lokal atau privat hanya diperiksa di CekDulu."}

    api_key = os.getenv("OPENTIP_API_KEY")
    if not api_key:
        return {"status": "not_checked", "reason": "API key Kaspersky OpenTIP belum tersedia."}

    progress("Memeriksa reputasi di Kaspersky OpenTIP")
    try:
        response = requests.get(
            OPENTIP_URL + kind,
            headers={"x-api-key": api_key},
            params={"request": value},
            timeout=timeout_for(10),
            allow_redirects=False,
        )
    except requests.RequestException:
        return {"status": "error", "reason": "Gagal terhubung ke Kaspersky OpenTIP."}

    if response.status_code == 404:
        return {"status": "not_checked", "coverage": "no_data", "reason": "Belum ada data di Kaspersky OpenTIP."}
    if response.status_code in (401, 403):
        return {"status": "error",
                "reason": "Kunci API Kaspersky OpenTIP ditolak. Periksa OPENTIP_API_KEY di backend/.env."}
    if response.status_code == 429:
        return rate_limit(response, "Kaspersky OpenTIP")
    if response.status_code != 200:
        return {"status": "error",
                "reason": f"Kaspersky OpenTIP tidak dapat menyelesaikan cek (HTTP {response.status_code})."}

    try:
        zone = response.json().get("Zone")
    except (ValueError, AttributeError):
        zone = None
    if not isinstance(zone, str) or zone not in OPENTIP_ZONES:
        return {"status": "error", "reason": "Jawaban Kaspersky OpenTIP tidak dapat dibaca."}
    return {"status": "completed", "zone": zone, "target": kind}


def opentip_finding(result, subject):
    """Hasil OpenTIP -> (signal, status cek, finding, limitations). subject mis. "URL" atau "file"."""
    if result["status"] != "completed":
        status = {"error": FAILED, "rate_limited": RATE_LIMITED}.get(result["status"], NOT_CHECKED)
        return UNKNOWN, status, result["reason"], []

    zone = result["zone"]
    limitations = ["Zona Kaspersky adalah penilaian satu penyedia, bukan jaminan."]
    domain_only = result.get("target") == "domain"
    if domain_only:
        limitations.append("Kaspersky tidak menerima bentuk URL ini, jadi yang dinilai adalah domainnya.")
        subject = "domain"
    label = OPENTIP_ZONES[zone]
    if zone == "Red":
        signal = WARNING if domain_only else STRONG_FLAG
        return signal, COMPLETED, f"Kaspersky OpenTIP menandai {subject} ini {label} (zona merah).", limitations
    if zone in ("Orange", "Yellow"):
        return WARNING, COMPLETED, f"Kaspersky OpenTIP menilai {subject} ini {label} (zona {zone.lower()}).", limitations
    if zone == "Green":
        return NO_FLAG, COMPLETED, f"Kaspersky OpenTIP tidak menemukan masalah pada {subject} ini (zona hijau).", limitations
    return UNKNOWN, COMPLETED, f"Kaspersky OpenTIP belum punya data tentang {subject} ini.", limitations


def opentip_check(check, result, subject):
    signal, status, finding, limitations = opentip_finding(result, subject)
    apply_lookup_status(check, result)
    check.status = status
    if result.get("zone") == "Grey":
        check.coverage = "no_data"
        check.reason = finding
    return signal, finding, limitations


def check_url_opentip(url, hostname, consent=False):
    """URL dulu; kalau OpenTIP menolak bentuk URL-nya (HTTP 400), pakai nama domainnya."""
    result = check_opentip("url", url, consent)
    if result["status"] == "error" and "HTTP 400" in result["reason"] and hostname:
        result = check_opentip("domain", hostname, consent)
    return result

if __name__ == "__main__":
    url = input("Masukkan URL: ")

    consent = input(
        "Izinkan pemeriksaan melalui VirusTotal? (y/n): "
    )

    result = check_url_reputation(
        url,
        consent.lower() == "y"
    )

    for key, value in result.items():
        print(f"{key}: {value}")
