"""Analisis email (.eml) secara lokal.

Email dibaca dengan parser standar Python dan tidak pernah dirender sebagai HTML.
Lampiran tidak dibuka: hanya nama, tipe, ukuran, dan SHA-256-nya yang dicatat.
Isi email diperiksa dengan aturan pesan yang sama, tautannya dengan alur tautan
yang sama (reputasi hanya dengan persetujuan, tautan bertoken tidak dikirim).
"""

import hashlib
import re
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from urllib.parse import urlsplit

from cekdulu.models import COMPLETED, NOT_CHECKED, NO_FLAG, UNKNOWN, WARNING, Check, Evidence
from cekdulu.pipeline import check_message
from cekdulu.policy import decide_verdict, summarize
from cekdulu.progress import progress
from cekdulu.privacy import safe_filename

MAX_EMAIL_BYTES = 10 * 1024 * 1024
MAX_TEXT = 5000          # sama dengan batas cek pesan
MAX_DISPLAY = 2000
MAX_HTML = 500_000
MAX_ATTACHMENTS = 20
SOURCE = "Pembaca email CekDulu (lokal)"
EMAIL_ID = "live-email"

FREE_MAIL = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.id", "ymail.com", "outlook.com", "hotmail.com",
    "live.com", "aol.com", "icloud.com", "proton.me", "protonmail.com", "mail.com", "gmx.com", "yandex.com",
}
# Nama pengirim yang mengaku lembaga. Dipakai hanya bersama domain email gratis.
ORG_WORDS = re.compile(
    r"\b(bank|bca|bri|bni|mandiri|btn|bsi|cimb|ojk|pajak|djp|bpjs|dana|ovo|gopay|shopee|tokopedia|lazada|"
    r"jne|jnt|j&t|sicepat|pos indonesia|kurir|customer service|layanan pelanggan|helpdesk|tim keamanan)\b",
    re.IGNORECASE,
)
RISKY_ATTACHMENTS = {
    ".apk", ".exe", ".scr", ".com", ".pif", ".js", ".jse", ".vbs", ".vbe", ".bat", ".cmd", ".msi", ".lnk",
    ".iso", ".img", ".html", ".htm", ".hta", ".jar", ".ps1", ".wsf", ".xll", ".docm", ".xlsm",
}
AUTH_RESULT = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.IGNORECASE)
URLISH = re.compile(r"^(https?://)?([\w-]+\.)+[a-z]{2,}(/\S*)?$", re.IGNORECASE)
EMAIL_IN_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

HEADER_LIMIT = "Header email bisa dipalsukan; temuan ini petunjuk, bukan bukti pasti."


class EmailError(ValueError):
    """File bukan email yang bisa dibaca."""


class _HTMLText(HTMLParser):
    """Ambil teks yang terlihat dan pasangan (teks, href) dari HTML email tanpa merendernya."""

    BLOCK = {"br", "p", "div", "tr", "li", "table", "h1", "h2", "h3", "h4"}
    HIDDEN = {"script", "style", "head", "title", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links = [], []
        self._hidden = 0
        self._href = None
        self._anchor = []

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self._hidden += 1
        elif tag == "a":
            self._href = (dict(attrs).get("href") or "").strip()
            self._anchor = []
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN:
            self._hidden = max(0, self._hidden - 1)
        elif tag == "a" and self._href is not None:
            self.links.append((" ".join("".join(self._anchor).split()), self._href))
            self._href = None

    def handle_data(self, data):
        if self._hidden:
            return
        self.parts.append(data)
        if self._href is not None:
            self._anchor.append(data)

    def text(self):
        text = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.parts))
        return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _domain(address):
    return address.rsplit("@", 1)[1].strip(" .>").lower() if "@" in address else ""


def _same_org(first, second):
    """Domain sama atau salah satunya subdomain dari yang lain."""
    first, second = first.removeprefix("www."), second.removeprefix("www.")
    return first == second or first.endswith("." + second) or second.endswith("." + first)


def _host(url):
    try:
        return (urlsplit(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return ""


def _decode(part):
    try:
        content = part.get_content()
    except (LookupError, UnicodeError, ValueError, AssertionError):
        content = (part.get_payload(decode=True) or b"").decode("utf-8", errors="replace")
    return content if isinstance(content, str) else ""


def _body(message):
    plain = message.get_body(preferencelist=("plain",))
    html = message.get_body(preferencelist=("html",))
    return _decode(plain) if plain is not None else None, _decode(html) if html is not None else None


def _attachments(message):
    items = []
    for part in message.walk():
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if part.get_content_disposition() != "attachment" and not filename:
            continue
        if len(items) >= MAX_ATTACHMENTS:
            return items, True
        payload = part.get_payload(decode=True) or b""
        items.append({
            "name": safe_filename(filename or "", "lampiran-tanpa-nama"),
            "extension": _extension(filename or ""),
            "type": part.get_content_type(),
            "size": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        })
    return items, False


def _extension(name):
    return "." + name.rsplit(".", 1)[1].lower() if "." in name else ""


def _header_findings(message):
    from_name, from_address = parseaddr(str(message.get("From", "")))
    from_domain = _domain(from_address)
    findings = []

    reply_to = [address for _, address in getaddresses([str(value) for value in message.get_all("Reply-To", [])])]
    for address in reply_to:
        if _domain(address) and from_domain and not _same_org(_domain(address), from_domain):
            findings.append(f"Balasan diarahkan ke {address}, bukan ke domain pengirim ({from_domain}).")
            break

    shown = [address for address in EMAIL_IN_TEXT.findall(from_name) if address.lower() != from_address.lower()]
    if shown:
        findings.append(f"Nama pengirim memuat alamat lain ({shown[0]}) agar terlihat resmi, padahal dikirim dari {from_address}.")

    if from_domain in FREE_MAIL and ORG_WORDS.search(from_name):
        findings.append(f"Mengaku sebagai \"{from_name}\" tetapi memakai email gratis ({from_domain}). "
                        "Lembaga resmi biasanya memakai domain sendiri.")
    return from_name, from_address, reply_to, findings


def _auth_results(message):
    """Hasil SPF/DKIM/DMARC dari header Authentication-Results teratas (ditambahkan server penerima)."""
    headers = message.get_all("Authentication-Results") or []
    results = {}
    if headers:
        for method, value in AUTH_RESULT.findall(str(headers[0])):
            results.setdefault(method.lower(), value.lower())
    return results


def _link_mismatches(anchors):
    """Tautan yang teksnya menampilkan domain A tetapi sebenarnya menuju domain B."""
    found = []
    for text, href in anchors:
        if not URLISH.match(text) or not href.lower().startswith(("http://", "https://")):
            continue
        shown, real = _host(text), _host(href)
        if shown and real and not _same_org(shown, real):
            found.append((shown, real))
    return found


def check_email(data: bytes, consent: bool = False) -> dict:
    if len(data) > MAX_EMAIL_BYTES:
        raise EmailError("Ukuran email maksimal 10 MB.")
    progress("Membaca isi, header, dan lampiran email")
    try:
        message = BytesParser(policy=policy.default).parsebytes(data)
        has_sender = bool(str(message.get("From", "")).strip())
    except Exception as error:   # input tak tepercaya: parser tidak boleh menjatuhkan server
        raise EmailError("File bukan email (.eml) yang dapat dibaca.") from error
    if not has_sender:
        raise EmailError("File bukan email (.eml): header pengirim (From) tidak ditemukan.")

    plain, html = _body(message)
    anchors, html_text = [], ""
    if html:
        parser = _HTMLText()
        parser.feed(html[:MAX_HTML])
        parser.close()
        anchors, html_text = parser.links, parser.text()
    body = (plain or html_text or "").strip()
    subject = " ".join(str(message.get("Subject", "")).split())[:200]

    # Tautan di HTML sering tersembunyi di balik teks; ikutkan agar tetap diperiksa.
    hrefs = [href for _, href in anchors if href.lower().startswith(("http://", "https://"))]
    analysis = "\n".join(part for part in (subject, body[:MAX_TEXT]) if part)
    report = check_message(analysis or "(email tanpa isi teks)", consent, extra_links=hrefs)

    checks, evidence = [], []
    if len(body) > MAX_TEXT or len(html or "") > MAX_HTML:
        limited = Check("check-email-body-limit", "Cakupan teks email", True, NOT_CHECKED,
                        artifact_id=EMAIL_ID, source=SOURCE, method="static",
                        reason="Sebagian isi email melebihi batas pemrosesan.")
        checks.append(limited)
        evidence.append(Evidence("email-body-limit", limited.id, UNKNOWN, limited.reason))

    from_name, from_address, reply_to, findings = _header_findings(message)
    header = Check("check-email-headers", "Header pengirim", True, COMPLETED,
                   artifact_id=EMAIL_ID, source=SOURCE, method="static")
    raw = " · ".join(filter(None, [
        f"Dari: {from_name} <{from_address}>" if from_name else f"Dari: {from_address}",
        f"Balas ke: {', '.join(reply_to)}" if reply_to else "",
        f"Subjek: {subject}" if subject else "",
    ]))
    if findings:
        evidence += [Evidence(f"email-header-{number}", header.id, WARNING, text, limitations=[HEADER_LIMIT],
                              raw=raw if number == 1 else "") for number, text in enumerate(findings, start=1)]
    else:
        evidence.append(Evidence("email-header-1", header.id, NO_FLAG,
                                 "Tidak ada kejanggalan header pengirim yang dikenali CekDulu.",
                                 limitations=[HEADER_LIMIT], raw=raw))
    checks.append(header)

    auth = _auth_results(message)
    verified = Check("check-email-auth", "Catatan SPF, DKIM, dan DMARC", False,
                     COMPLETED if auth else NOT_CHECKED, artifact_id=EMAIL_ID, source="Header email impor", method="static",
                     reason="" if auth else "File ini tidak memuat catatan Authentication-Results.")
    if auth:
        listed = ", ".join(f"{method.upper()} {value}" for method, value in auth.items())
        if auth.get("dmarc") == "fail" or (auth.get("spf") == "fail" and auth.get("dkim") != "pass"):
            signal, finding = WARNING, f"Header impor memuat kegagalan autentikasi ({listed}). Verifikasi pengirim melalui kanal resmi."
        elif auth.get("dmarc") == "pass":
            signal, finding = UNKNOWN, f"Header impor mencatat hasil lolos ({listed}). Keaslian catatan ini belum diverifikasi."
        else:
            signal, finding = UNKNOWN, f"Hasil verifikasi pengirim belum meyakinkan ({listed})."
        evidence.append(Evidence("email-auth", verified.id, signal, finding, limitations=[
            "Catatan Authentication-Results berasal dari berkas dan dapat dipalsukan.",
            "Autentikasi domain tidak menilai isi pesan.",
        ]))
    else:
        evidence.append(Evidence("email-auth", verified.id, UNKNOWN, "Tidak ada catatan verifikasi pengirim di file ini.",
                                 limitations=["Simpan email lewat menu \"Tampilkan asli\" (Show original) agar catatan ini ikut tersimpan."]))
    checks.append(verified)

    if anchors:
        link_text = Check("check-email-link-text", "Teks dan tujuan tautan", True, COMPLETED,
                          artifact_id=EMAIL_ID, source=SOURCE, method="static")
        mismatches = _link_mismatches(anchors)
        if mismatches:
            shown, real = mismatches[0]
            more = f" Ada {len(mismatches) - 1} tautan lain yang serupa." if len(mismatches) > 1 else ""
            evidence.append(Evidence("email-link-text", link_text.id, WARNING,
                                     f"Teks tautan menampilkan {shown}, tetapi sebenarnya menuju {real}.{more}",
                                     limitations=["Dibandingkan dari kode HTML email; tautan tidak dibuka."]))
        else:
            evidence.append(Evidence("email-link-text", link_text.id, NO_FLAG,
                                     f"{len(anchors)} tautan di email: teks yang terlihat tidak menyamarkan tujuannya.",
                                     limitations=["Hanya tautan yang teksnya berupa alamat web yang bisa dibandingkan."]))
        checks.append(link_text)

    attachments, truncated = _attachments(message)
    if attachments:
        attached = Check("check-email-attachments", "Lampiran email", True, COMPLETED,
                         artifact_id=EMAIL_ID, source=SOURCE, method="static")
        if truncated:
            attached.coverage = "no_data"
            attached.reason = f"Hanya {MAX_ATTACHMENTS} lampiran pertama yang diperiksa."
        listing = " · ".join(f"{item['name']} ({item['type']}, {item['size']} byte, SHA-256 {item['sha256']})" for item in attachments)
        risky = [item["name"] for item in attachments if item["extension"] in RISKY_ATTACHMENTS]
        limits = ["Lampiran tidak dibuka; jenis dikenali dari nama file."]
        if risky:
            evidence.append(Evidence("email-attachments", attached.id, WARNING,
                                     f"Lampiran {', '.join(risky[:3])} bisa menjalankan program atau membuka halaman palsu. Jangan dibuka.",
                                     limitations=limits, raw=listing))
        else:
            evidence.append(Evidence("email-attachments", attached.id, UNKNOWN,
                                     f"{len(attachments)} lampiran dicatat tanpa dibuka. Cek hash-nya di menu File & hash sebelum membukanya.",
                                     limitations=limits, raw=listing))
        checks.append(attached)

    report.checks = checks + report.checks
    report.evidence = evidence + report.evidence
    report.verdict = decide_verdict(report.checks, report.evidence)
    report.summary = summarize(report.verdict, report.evidence)
    return {
        "report": report,
        "display_text": body[:MAX_DISPLAY] or subject or "(email tanpa isi teks)",
        "subject": subject,
        "from": from_address,
        "attachments": attachments,
    }
