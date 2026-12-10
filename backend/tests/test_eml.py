"""Email .eml: header, autentikasi, teks tautan, lampiran, dan isi lewat alur pesan.

Semua email di sini sintetis dengan domain contoh; lampiran hanya teks biasa.
"""

from email.message import EmailMessage

import pytest

from cekdulu.analyzers.eml import MAX_EMAIL_BYTES, EmailError, check_email
from cekdulu.models import NO_FLAG, NOT_CHECKED, UNKNOWN, WARNING
from cekdulu.report_json import to_email_case_report


def build(sender, subject="Info", text=None, html=None, reply_to=None, auth=None, attachments=()):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "kamu@contoh.example"
    message["Subject"] = subject
    if reply_to:
        message["Reply-To"] = reply_to
    if auth:
        message["Authentication-Results"] = auth
    message.set_content(text or "Halo.")
    if html:
        message.add_alternative(html, subtype="html")
    for name, content in attachments:
        message.add_attachment(content, maintype="application", subtype="octet-stream", filename=name)
    return message.as_bytes()


def by_id(result, prefix):
    return [item for item in result["report"].evidence if item.id.startswith(prefix)]


PHISH = build(
    "Bank Contoh Customer Service <bankcontoh.cs@gmail.com>",
    subject="Akun Anda diblokir sementara",
    text="Akun Anda diblokir. Segera verifikasi data Anda hari ini.",
    html='<p>Akun Anda diblokir.</p><a href="https://bank-contoh-verifikasi.example/login">https://www.bank-contoh.co.id</a>',
    reply_to="verifikasi@bank-contoh-verifikasi.example",
    auth="mx.contoh.example; spf=fail smtp.mailfrom=gmail.com; dkim=none; dmarc=fail",
    attachments=[("tagihan.pdf.exe", b"bukan program sungguhan")],
)


def test_email_penipuan_ditandai_dari_banyak_sisi():
    result = check_email(PHISH)
    headers = by_id(result, "email-header")
    assert [item.signal for item in headers] == [WARNING, WARNING]
    assert "Balasan diarahkan" in headers[0].finding and "email gratis" in headers[1].finding
    assert by_id(result, "email-auth")[0].signal == WARNING
    link_text = by_id(result, "email-link-text")[0]
    assert link_text.signal == WARNING and "bank-contoh-verifikasi.example" in link_text.finding
    attachment = by_id(result, "email-attachments")[0]
    assert attachment.signal == WARNING and "tagihan.pdf.exe" in attachment.finding
    assert result["report"].verdict == "SUSPICIOUS"


def test_tautan_tersembunyi_di_html_tetap_diperiksa():
    result = check_email(PHISH)
    assert [link.display for link in result["report"].link_results] == ["https://bank-contoh-verifikasi.example/login"]
    reputation = next(c for c in result["report"].checks if c.id == "check-url-reputation-1")
    assert reputation.status == NOT_CHECKED          # tanpa izin tidak dikirim


def test_email_wajar_tidak_ditandai():
    raw = build("Panitia Seminar <panitia@kampus.example>", subject="Jadwal seminar",
                text="Seminar besok pukul 09.00 di aula. Sampai jumpa.",
                auth="mx.kampus.example; spf=pass; dkim=pass; dmarc=pass")
    result = check_email(raw)
    assert by_id(result, "email-header")[0].signal == NO_FLAG
    assert by_id(result, "email-auth")[0].signal == UNKNOWN
    assert result["report"].verdict == "NOT_FLAGGED"


def test_nama_pengirim_memuat_alamat_lain():
    result = check_email(build('"layanan@bank-contoh.co.id" <acak123@pengirim.example>'))
    assert "Nama pengirim memuat alamat lain" in by_id(result, "email-header")[0].finding


def test_tanpa_catatan_autentikasi_tidak_menghalangi_kesimpulan():
    result = check_email(build("Teman <teman@contoh.example>", text="Besok kuliah jam 8 ya."))
    auth = next(c for c in result["report"].checks if c.id == "check-email-auth")
    assert auth.status == NOT_CHECKED and not auth.required
    assert by_id(result, "email-auth")[0].signal == UNKNOWN
    assert result["report"].verdict == "NOT_FLAGGED"


def test_tautan_bertoken_tidak_dikirim_walau_diizinkan():
    raw = build("Bank Contoh <info@bank-contoh.example>",
                html='<a href="https://bank-contoh.example/reset?token=rahasia123">Atur ulang</a>')
    result = check_email(raw, consent=True)
    reputation = next(c for c in result["report"].checks if c.id == "check-url-reputation-1")
    assert reputation.status == NOT_CHECKED and "parameter rahasia" in reputation.reason


def test_bukan_email_ditolak():
    with pytest.raises(EmailError):
        check_email(b"halo ini cuma teks biasa tanpa header")
    with pytest.raises(EmailError):
        check_email(b"x" * (MAX_EMAIL_BYTES + 1))


def test_laporan_email_menyusun_asal_bukti():
    data = to_email_case_report(check_email(PHISH), "phish.eml")
    kinds = [(a["id"], a.get("parentId")) for a in data["artifacts"]]
    assert kinds[0] == ("live-email", None)
    assert ("live-message", "live-email") in kinds
    assert ("live-url-1", "live-message") in kinds
    attachment = next(a for a in data["artifacts"] if a["id"] == "live-attachment-1")
    assert attachment["displayValue"] == "tagihan.pdf.exe" and len(attachment["sha256"]) == 64
    header = next(e for e in data["evidence"] if e["id"] == "email-header-1")
    assert header["rawResult"].startswith("Dari: Bank Contoh Customer Service <•••@gmail.com>")
    assert "bankcontoh.cs" not in header["rawResult"]
    assert data["verdict"] == "SUSPICIOUS"


def test_batas_tautan_html_muncul_di_laporan():
    raw = build("Panitia <panitia@kelas.example>", html="".join(
        f'<a href="https://kelas.example/topik/{number}">Materi</a>' for number in range(6)
    ))
    report = check_email(raw)["report"]
    assert len(report.link_results) == 5
    assert any(check.id == "check-url-skipped" for check in report.checks)
    assert report.verdict == "INCONCLUSIVE"
