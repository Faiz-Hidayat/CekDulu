"""Pemeriksaan IP / domain: konteks pendukung, bukan vonis.

Sumber data:
- DNS lewat DoH (Cloudflare)      : tanpa API key
- RDAP (rdap.org)                 : tanpa API key, data pendaftaran domain / blok IP
- AbuseIPDB (khusus IP, opsional) : butuh ABUSEIPDB_API_KEY di environment

Aturan dari docs/API_RESEARCH.md:
- Ini metadata kontekstual. JANGAN menyimpulkan siapa pemilik sebuah IP.
  Karena itu kita hanya menampilkan nama jaringan dan negara, tidak nama organisasi.
- Domain/IP dikirim ke layanan pihak ketiga, jadi butuh izin (consent) pengguna.
- Karena hanya konteks, hasil terkuatnya WARNING (SUSPICIOUS), tidak pernah UNSAFE.
"""

import ipaddress
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from cekdulu.models import (
    Check, Evidence,
    COMPLETED, FAILED, NOT_CHECKED,
    WARNING, NO_FLAG, UNKNOWN,
)
from cekdulu.policy import decide_verdict, summarize

DOH_URL = "https://cloudflare-dns.com/dns-query"
RDAP_URL = "https://rdap.org"
ABUSEIPDB_URL = "https://api.abuseipdb.com/api/v2/check"

NEW_DOMAIN_DAYS = 30        # domain lebih muda dari ini dianggap "baru"
ABUSE_SCORE_WARNING = 50    # skor AbuseIPDB (0-100) mulai dianggap mencurigakan

DOMAIN_PATTERN = re.compile(
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)


# --- Langkah 1: mengenali masukan -------------------------------------------
def parse_target(raw):
    """Kembalikan ("ip", "1.2.3.4") atau ("domain", "contoh.com"); None kalau tidak valid.

    Boleh menempel URL lengkap: yang diambil hanya nama host-nya.
    """
    text = (raw or "").strip()
    if not text:
        return None

    if "://" in text:
        try:
            host = urlparse(text).hostname
        except ValueError:
            return None
    else:
        host = text.split("/")[0].split("?")[0]
        if host.count(":") == 1:          # buang port: contoh.com:8080
            host = host.split(":")[0]

    if not host:
        return None
    host = host.strip("[]").rstrip(".").lower()

    try:
        return "ip", str(ipaddress.ip_address(host))
    except ValueError:
        pass

    try:
        host = host.encode("idna").decode("ascii")   # domain berhuruf non-latin
    except UnicodeError:
        return None

    if DOMAIN_PATTERN.match(host):
        return "domain", host
    return None


# --- Langkah 2: pengambil data (bisa diganti saat tes) ----------------------
def http_get(url, headers=None, params=None):
    """Satu-satunya tempat yang benar-benar memanggil internet. Return (status, json)."""
    response = requests.get(url, headers=headers, params=params, timeout=10)
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, None


def lookup_dns(domain, get=http_get):
    addresses = []
    nxdomain = False

    for record_type in ("A", "AAAA"):
        status, data = get(
            DOH_URL,
            headers={"accept": "application/dns-json"},
            params={"name": domain, "type": record_type},
        )
        if status != 200 or not isinstance(data, dict):
            return {"status": "error", "reason": "Layanan DNS tidak merespons."}

        if data.get("Status") == 3:
            nxdomain = True
        for answer in data.get("Answer", []):
            if answer.get("type") in (1, 28):     # 1 = A, 28 = AAAA
                addresses.append(answer["data"])

    return {"status": "completed", "addresses": addresses, "nxdomain": nxdomain}


def _event_date(events, action):
    for event in events:
        if event.get("eventAction") == action:
            try:
                return datetime.fromisoformat(event["eventDate"].replace("Z", "+00:00"))
            except (KeyError, ValueError):
                return None
    return None


def lookup_rdap_domain(domain, get=http_get):
    status, data = get(f"{RDAP_URL}/domain/{domain}")
    if status == 404:
        return {"status": "not_found", "reason": "Data pendaftaran domain tidak ditemukan."}
    if status != 200 or not isinstance(data, dict):
        return {"status": "error", "reason": "Layanan RDAP tidak merespons."}

    registered = _event_date(data.get("events", []), "registration")
    age_days = None
    if registered is not None:
        if registered.tzinfo is None:
            registered = registered.replace(tzinfo=timezone.utc)
        age_days = (datetime.now(timezone.utc) - registered).days

    return {"status": "completed", "age_days": age_days}


def lookup_rdap_ip(ip, get=http_get):
    status, data = get(f"{RDAP_URL}/ip/{ip}")
    if status == 404:
        return {"status": "not_found", "reason": "Data blok IP tidak ditemukan."}
    if status != 200 or not isinstance(data, dict):
        return {"status": "error", "reason": "Layanan RDAP tidak merespons."}

    # Sengaja hanya nama jaringan dan negara. Nama organisasi/pemilik tidak diambil.
    return {
        "status": "completed",
        "network": data.get("name"),
        "country": data.get("country"),
    }


def lookup_abuseipdb(ip, get=http_get):
    api_key = os.getenv("ABUSEIPDB_API_KEY")
    if not api_key:
        return {"status": "not_checked", "reason": "API key AbuseIPDB belum tersedia."}

    status, data = get(
        ABUSEIPDB_URL,
        headers={"Key": api_key, "Accept": "application/json"},
        params={"ipAddress": ip, "maxAgeInDays": 90},
    )
    if status != 200 or not isinstance(data, dict) or "data" not in data:
        return {"status": "error", "reason": f"AbuseIPDB error: {status}"}

    return {
        "status": "completed",
        "score": data["data"].get("abuseConfidenceScore", 0),
        "reports": data["data"].get("totalReports", 0),
    }


# --- Langkah 3: gabungkan jadi verdict --------------------------------------
def _is_public_ip(ip):
    return ipaddress.ip_address(ip).is_global


def analyze_host(raw, consent=False, get=http_get):
    parsed = parse_target(raw)
    if parsed is None:
        return None

    kind, target = parsed
    findings, evidence, checks = [], [], []

    def add(check, signal, finding, limitations=None):
        evidence.append(Evidence(
            f"host-{len(evidence)}", check.id, signal, finding,
            limitations=limitations or [],
        ))
        findings.append(finding)

    if kind == "domain":
        dns_check = Check("check-host-dns", "Pemeriksaan DNS", True)
        rdap_check = Check("check-host-rdap", "Data pendaftaran (RDAP)", True)
        checks = [dns_check, rdap_check]
    else:
        rdap_check = Check("check-host-rdap", "Data blok IP (RDAP)", True)
        abuse_check = Check("check-host-abuseipdb", "Reputasi IP (AbuseIPDB)", False)
        checks = [rdap_check, abuse_check]

    # Tanpa izin atau IP lokal: tidak ada yang dikirim ke luar.
    skip_reason = ""
    if kind == "ip" and not _is_public_ip(target):
        skip_reason = "Alamat IP ini privat atau lokal, jadi tidak diperiksa ke layanan luar."
    elif not consent:
        skip_reason = "Pengguna belum memberikan izin untuk memeriksa ke layanan luar."

    if skip_reason:
        add(rdap_check, UNKNOWN, skip_reason)
        for check in checks:
            check.reason = skip_reason      # ditampilkan di setiap cek yang dilewati
    elif kind == "domain":
        dns = lookup_dns(target, get)
        if dns["status"] == "completed":
            dns_check.status = COMPLETED
            if dns["addresses"]:
                add(dns_check, NO_FLAG, f"Domain terhubung ke {len(dns['addresses'])} alamat IP.")
            else:
                add(dns_check, UNKNOWN, "Domain tidak punya alamat IP yang dapat ditemukan di DNS.")
        else:
            dns_check.status = FAILED
            add(dns_check, UNKNOWN, dns["reason"])

        rdap = lookup_rdap_domain(target, get)
        if rdap["status"] == "completed":
            rdap_check.status = COMPLETED
            age = rdap["age_days"]
            if age is None:
                add(rdap_check, UNKNOWN, "Tanggal pendaftaran domain tidak tersedia.")
            elif age < NEW_DOMAIN_DAYS:
                add(rdap_check, WARNING, f"Domain baru terdaftar {age} hari lalu.",
                    ["Domain baru tidak otomatis berbahaya; ini hanya tanda untuk berhati-hati."])
            else:
                add(rdap_check, NO_FLAG, f"Domain sudah terdaftar sekitar {age} hari.")
        else:
            rdap_check.status = FAILED if rdap["status"] == "error" else NOT_CHECKED
            add(rdap_check, UNKNOWN, rdap["reason"])
    else:
        rdap = lookup_rdap_ip(target, get)
        if rdap["status"] == "completed":
            rdap_check.status = COMPLETED
            parts = [p for p in (rdap.get("network"), rdap.get("country")) if p]
            add(rdap_check, NO_FLAG, "Blok IP: " + (", ".join(parts) if parts else "data terbatas") + ".",
                ["Metadata kontekstual; bukan identitas pemilik IP."])
        else:
            rdap_check.status = FAILED if rdap["status"] == "error" else NOT_CHECKED
            add(rdap_check, UNKNOWN, rdap["reason"])

        abuse = lookup_abuseipdb(target, get)
        if abuse["status"] == "completed":
            abuse_check.status = COMPLETED
            if abuse["score"] >= ABUSE_SCORE_WARNING:
                add(abuse_check, WARNING,
                    f"AbuseIPDB mencatat skor penyalahgunaan {abuse['score']}/100 ({abuse['reports']} laporan).",
                    ["Laporan pengguna, bukan bukti pasti."])
            else:
                add(abuse_check, NO_FLAG,
                    f"AbuseIPDB mencatat skor penyalahgunaan {abuse['score']}/100.")
        else:
            abuse_check.status = FAILED if abuse["status"] == "error" else NOT_CHECKED
            add(abuse_check, UNKNOWN, abuse["reason"])

    verdict = decide_verdict(checks, evidence)

    return {
        "verdict": verdict,
        "summary": summarize(verdict, evidence),
        "target": {"kind": kind, "value": target},
        "findings": findings,
        "checks": checks,
        "evidence": evidence,
    }
