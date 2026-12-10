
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
