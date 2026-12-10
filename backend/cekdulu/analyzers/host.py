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
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from cekdulu.links import is_public_host, parse_host
from cekdulu.models import (
    Check, Evidence,
    COMPLETED, FAILED, INCONCLUSIVE, NOT_CHECKED, NOT_FLAGGED, RATE_LIMITED,
    WARNING, NO_FLAG, UNKNOWN,
)
from cekdulu.policy import decide_verdict, summarize
from cekdulu.progress import progress, timeout_for

DOH_URL = "https://cloudflare-dns.com/dns-query"
RDAP_URL = "https://rdap.org"
ABUSEIPDB_URL = "https://api.abuseipdb.com/api/v2/check"

NEW_DOMAIN_DAYS = 30        # domain lebih muda dari ini dianggap "baru"
ABUSE_SCORE_WARNING = 50    # skor AbuseIPDB (0-100) mulai dianggap mencurigakan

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
    return parse_host(host.strip("[]"))


# --- Langkah 2: pengambil data (bisa diganti saat tes) ----------------------
def http_get(url, headers=None, params=None):
    """Satu-satunya tempat yang benar-benar memanggil internet. Return (status, json)."""
    try:
        response = requests.get(
            url, headers=headers, params=params, timeout=timeout_for(8),
            allow_redirects=url.startswith(RDAP_URL + "/"),
        )
        return response.status_code, response.json()
    except (requests.RequestException, ValueError):
        return 0, None


def lookup_dns(domain, get=http_get):
    addresses = set()
    failed = False

    for record_type in ("A", "AAAA"):
        progress(f"Meminta catatan DNS {record_type}", "check-host-dns")
        status, data = get(
            DOH_URL,
            headers={"accept": "application/dns-json"},
            params={"name": domain, "type": record_type},
        )
        if status != 200 or not isinstance(data, dict) or data.get("Status") not in (0, 3):
            failed = True
            continue
        answers = data.get("Answer", [])
        if not isinstance(answers, list):
            failed = True
            continue
        for answer in answers:
            if isinstance(answer, dict) and answer.get("type") in (1, 28):
                try:
                    addresses.add(str(ipaddress.ip_address(answer.get("data"))))
                except (TypeError, ValueError):
                    failed = True
    return {"status": "error" if failed else "completed", "addresses": sorted(addresses)}


def _event_date(events, action):
    if not isinstance(events, list):
        return None
    for event in events:
        if isinstance(event, dict) and event.get("eventAction") == action:
            try:
                return datetime.fromisoformat(event["eventDate"].replace("Z", "+00:00"))
            except (AttributeError, KeyError, TypeError, ValueError):
                return None
    return None


def lookup_rdap_domain(domain, get=http_get):
    progress("Mencari tanggal pendaftaran domain di RDAP", "check-host-rdap")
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
    progress("Mencari data blok IP di RDAP", "check-host-rdap")
    status, data = get(f"{RDAP_URL}/ip/{ip}")
    if status == 404:
        return {"status": "not_found", "reason": "Data blok IP tidak ditemukan."}
    if status != 200 or not isinstance(data, dict):
        return {"status": "error", "reason": "Layanan RDAP tidak merespons."}

    # Sengaja hanya nama jaringan dan negara. Nama organisasi/pemilik tidak diambil.
    return {
        "status": "completed",
        "network": data["name"][:120] if isinstance(data.get("name"), str) else "",
        "country": data["country"][:3] if isinstance(data.get("country"), str) else "",
    }


def lookup_abuseipdb(ip, get=http_get):
    api_key = os.getenv("ABUSEIPDB_API_KEY")
    if not api_key:
        return {"status": "not_checked", "reason": "API key AbuseIPDB belum tersedia."}

    progress("Memeriksa reputasi IP di AbuseIPDB", "check-host-abuseipdb")
    status, data = get(
        ABUSEIPDB_URL,
        headers={"Key": api_key, "Accept": "application/json"},
        params={"ipAddress": ip, "maxAgeInDays": 90},
    )
    if status == 429:
        return {"status": "rate_limited", "reason": "Kuota AbuseIPDB tercapai. Coba lagi setelah jeda."}
    record = data.get("data") if isinstance(data, dict) else None
    if status != 200 or not isinstance(record, dict):
        return {"status": "error", "reason": f"AbuseIPDB error: {status}"}

    score, reports = record.get("abuseConfidenceScore"), record.get("totalReports")
    if type(score) is not int or not 0 <= score <= 100 or type(reports) is not int or reports < 0:
        return {"status": "error", "reason": "Data reputasi AbuseIPDB tidak lengkap."}
    return {
        "status": "completed",
        "score": score,
        "reports": reports,
    }


# --- Langkah 3: gabungkan jadi verdict --------------------------------------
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
        abuse_check = Check("check-host-abuseipdb", "Reputasi IP (AbuseIPDB)", True)
        checks = [rdap_check, abuse_check]

    # Tanpa izin atau IP lokal: tidak ada yang dikirim ke luar.
    skip_reason = ""
    if not is_public_host(target):
        skip_reason = "Alamat ini privat atau lokal, jadi tidak diperiksa ke layanan luar."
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
                add(dns_check, UNKNOWN, f"Domain terhubung ke {len(dns['addresses'])} alamat IP.")
            else:
                dns_check.coverage = "no_data"
                dns_check.reason = "DNS tidak mengembalikan alamat IP."
                add(dns_check, UNKNOWN, "Domain tidak punya alamat IP yang dapat ditemukan di DNS.")
        else:
            dns_check.status = FAILED
            dns_check.reason = "Sebagian permintaan DNS tidak dapat diselesaikan."
            add(dns_check, UNKNOWN, dns_check.reason)
            if dns["addresses"]:
                add(dns_check, UNKNOWN, f"{len(dns['addresses'])} alamat IP sempat ditemukan.")

        progress("Cakupan DNS tercatat", dns_check.id, dns_check.status)
        rdap = lookup_rdap_domain(target, get)
        if rdap["status"] == "completed":
            rdap_check.status = COMPLETED
            age = rdap["age_days"]
            if age is None:
                rdap_check.coverage = "no_data"
                rdap_check.reason = "Tanggal pendaftaran domain tidak tersedia."
                add(rdap_check, UNKNOWN, "Tanggal pendaftaran domain tidak tersedia.")
            elif 0 <= age < NEW_DOMAIN_DAYS:
                add(rdap_check, WARNING, f"Domain baru terdaftar {age} hari lalu.",
                    ["Domain baru tidak otomatis berbahaya; ini hanya tanda untuk berhati-hati."])
            else:
                add(rdap_check, UNKNOWN, f"Usia pendaftaran domain sekitar {age} hari.")
        else:
            rdap_check.status = FAILED if rdap["status"] == "error" else NOT_CHECKED
            rdap_check.reason = rdap["reason"]
            if rdap["status"] == "not_found":
                rdap_check.coverage = "no_data"
            add(rdap_check, UNKNOWN, rdap["reason"])
    else:
        rdap = lookup_rdap_ip(target, get)
        if rdap["status"] == "completed":
            rdap_check.status = COMPLETED
            parts = [p for p in (rdap.get("network"), rdap.get("country")) if p]
            if not parts:
                rdap_check.coverage = "no_data"
                rdap_check.reason = "Informasi blok IP tidak tersedia."
            add(rdap_check, UNKNOWN, "Blok IP: " + (", ".join(parts) if parts else "data terbatas") + ".",
                ["Metadata kontekstual; bukan identitas pemilik IP."])
        else:
            rdap_check.status = FAILED if rdap["status"] == "error" else NOT_CHECKED
            rdap_check.reason = rdap["reason"]
            if rdap["status"] == "not_found":
                rdap_check.coverage = "no_data"
            add(rdap_check, UNKNOWN, rdap["reason"])

        progress("Cakupan pendaftaran IP tercatat", rdap_check.id, rdap_check.status)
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
            abuse_check.status = {"error": FAILED, "rate_limited": RATE_LIMITED}.get(abuse["status"], NOT_CHECKED)
            abuse_check.reason = abuse["reason"]
            add(abuse_check, UNKNOWN, abuse["reason"])

    verdict = decide_verdict(checks, evidence)
    summary = summarize(verdict, evidence)
    if kind == "domain" and verdict == NOT_FLAGGED:
        verdict = INCONCLUSIVE
        summary = "Konteks domain ditemukan. Gunakan cek URL lengkap untuk menilai reputasi tautan."

    return {
        "verdict": verdict,
        "summary": summary,
        "target": {"kind": kind, "value": target},
        "findings": findings,
        "checks": checks,
        "evidence": evidence,
    }
