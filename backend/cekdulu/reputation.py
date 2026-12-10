
import os
import base64
import requests


def check_url_reputation(url, consent=False):
    if not consent:
        return {
            "status": "not_checked",
            "reason": "Pengguna belum memberikan izin."
        }

    api_key = os.getenv("VIRUSTOTAL_API_KEY")

    if not api_key:
        return {
            "status": "not_checked",
            "reason": "API key belum tersedia."
        }

    url_id = base64.urlsafe_b64encode(
        url.encode()
    ).decode().rstrip("=")

    endpoint = f"https://www.virustotal.com/api/v3/urls/{url_id}"

    headers = {
        "x-apikey": api_key
    }

    try:
        response = requests.get(
            endpoint,
            headers=headers,
            timeout=15
        )

        if response.status_code == 404:
            return {
                "status": "not_checked",
                "reason": "URL belum ditemukan dalam database."
            }

        if response.status_code in (401, 403):
            return {
                "status": "error",
                "reason": "Kunci API VirusTotal ditolak. Periksa VIRUSTOTAL_API_KEY di backend/.env."
            }

        if response.status_code == 429:
            return {
                "status": "rate_limited",
                "reason": "Kuota VirusTotal sedang habis. Coba lagi beberapa saat lagi."
            }

        if response.status_code != 200:
            return {
                "status": "error",
                "reason": f"API error: {response.status_code}"
            }

        data = response.json()
        stats = data["data"]["attributes"]["last_analysis_stats"]

        return {
            "status": "completed",
            "malicious": stats.get("malicious", 0),
            "suspicious": stats.get("suspicious", 0),
            "harmless": stats.get("harmless", 0),
            "undetected": stats.get("undetected", 0)
        }

    except requests.RequestException:
        return {
            "status": "error",
            "reason": "Gagal terhubung ke VirusTotal."
        }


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

    headers = {
        "x-apikey": api_key
    }

    try:
        response = requests.get(
            endpoint,
            headers=headers,
            timeout=15,
            allow_redirects=False,
        )

        if response.status_code == 404:
            return {
                "status": "not_checked",
                "coverage": "no_data",
                "reason": "Hash file belum ditemukan di VirusTotal."
            }

        if response.status_code in (401, 403):
            return {
                "status": "error",
                "reason": "Kunci API VirusTotal ditolak. Periksa VIRUSTOTAL_API_KEY di backend/.env."
            }

        if response.status_code == 429:
            return {
                "status": "rate_limited",
                "reason": "Kuota VirusTotal sedang habis. Coba lagi beberapa saat lagi."
            }

        if response.status_code != 200:
            return {
                "status": "error",
                "reason": f"VirusTotal tidak dapat menyelesaikan cek (HTTP {response.status_code})."
            }

        data = response.json()
        stats = data["data"]["attributes"]["last_analysis_stats"]

        counts = {name: stats[name] for name in ("malicious", "suspicious", "harmless", "undetected")}
        if any(type(value) is not int or value < 0 for value in counts.values()):
            raise ValueError("Invalid file reputation counts")
        return {"status": "completed", **counts}

    except (requests.RequestException, KeyError, TypeError, ValueError):
        return {
            "status": "error",
            "reason": "Data reputasi file tidak dapat diperoleh dari VirusTotal."
        }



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

    api_key = os.getenv("OPENTIP_API_KEY")
    if not api_key:
        return {"status": "not_checked", "reason": "API key Kaspersky OpenTIP belum tersedia."}

    try:
        response = requests.get(
            OPENTIP_URL + kind,
            headers={"x-api-key": api_key},
            params={"request": value},
            timeout=15,
        )
    except requests.RequestException:
        return {"status": "error", "reason": "Gagal terhubung ke Kaspersky OpenTIP."}

    if response.status_code == 404:
        return {"status": "not_checked", "reason": "Belum ada data di Kaspersky OpenTIP."}
    if response.status_code in (401, 403):
        return {"status": "error",
                "reason": "Kunci API Kaspersky OpenTIP ditolak. Periksa OPENTIP_API_KEY di backend/.env."}
    if response.status_code == 429:
        return {"status": "rate_limited", "reason": "Kuota Kaspersky OpenTIP sedang habis. Coba lagi nanti."}
    if response.status_code != 200:
        return {"status": "error",
                "reason": f"Kaspersky OpenTIP tidak dapat menyelesaikan cek (HTTP {response.status_code})."}

    try:
        zone = response.json().get("Zone")
    except (ValueError, AttributeError):
        zone = None
    if zone not in OPENTIP_ZONES:
        return {"status": "error", "reason": "Jawaban Kaspersky OpenTIP tidak dapat dibaca."}
    return {"status": "completed", "zone": zone, "target": kind}


def opentip_finding(result, subject):
    """Hasil OpenTIP -> (signal, status cek, finding, limitations). subject mis. "URL" atau "file"."""
    if result["status"] != "completed":
        status = {"error": "failed", "rate_limited": "rate_limited"}.get(result["status"], "not_checked")
        return "unknown", status, result["reason"], []

    zone = result["zone"]
    limitations = ["Zona Kaspersky adalah penilaian satu penyedia, bukan jaminan."]
    if result.get("target") == "domain":
        limitations.append("Kaspersky tidak menerima bentuk URL ini, jadi yang dinilai adalah domainnya.")
    label = OPENTIP_ZONES[zone]
    if zone == "Red":
        return "strong_flag", "completed", f"Kaspersky OpenTIP menandai {subject} ini {label} (zona merah).", limitations
    if zone in ("Orange", "Yellow"):
        return "warning", "completed", f"Kaspersky OpenTIP menilai {subject} ini {label} (zona {zone.lower()}).", limitations
    if zone == "Green":
        return "no_flag", "completed", f"Kaspersky OpenTIP tidak menemukan masalah pada {subject} ini (zona hijau).", limitations
    return "unknown", "not_checked", f"Kaspersky OpenTIP belum punya data tentang {subject} ini.", limitations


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
