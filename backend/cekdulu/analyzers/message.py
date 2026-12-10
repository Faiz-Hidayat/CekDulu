"""Analisis pesan teks: mencari tanda-tanda penipuan.

Cara kerjanya sederhana dan transparan:
1. Ada daftar ATURAN. Tiap aturan punya pola regex dan tingkat bahaya.
2. Teks pesan dicocokkan dengan setiap aturan.
3. Kalau cocok, kita buat Evidence yang MENGUTIP bagian pesan tersebut,
   jadi pengguna bisa lihat sendiri alasannya.

Modul ini TIDAK membuka link apa pun. Link hanya dicatat sebagai teks.
"""

import re

from cekdulu.models import STRONG_FLAG, WARNING, Evidence

CHECK_ID = "check-message-context"

# Setiap aturan: (id, signal, penjelasan, pola regex)
# re.IGNORECASE dipasang nanti, jadi huruf besar/kecil tidak masalah.
RULES = [
    (
        "minta-otp",
        STRONG_FLAG,
        "Pesan meminta kode OTP/PIN/kata sandi. Pihak resmi tidak pernah meminta kode ini.",
        # Harus ada kata kerja "meminta" di dekatnya, bukan sekadar kata "OTP".
        r"\b(kirim(kan)?|berikan|bagikan|sebutkan|balas|infokan|beritahu(kan)?)\s+(\w+\s+){0,3}?"
        r"(kode\s*)?(otp|pin|password|kata\s*sandi|kode\s*verifikasi)\b",
    ),
    (
        "file-apk",
        STRONG_FLAG,
        "Pesan mengajak membuka file .apk. Modus ini sering dipakai untuk mencuri data HP.",
        r"\S+\.apk\b",
    ),
    (
        "minta-transfer",
        WARNING,
        "Pesan meminta transfer/biaya di muka (deposit, biaya admin, dll.).",
        r"\b(transfer|deposit|biaya\s+(admin|pendaftaran|administrasi)|uang\s+jaminan)\b",
    ),
    (
        "hadiah",
        WARNING,
        "Pesan menjanjikan hadiah atau kemenangan yang tidak Anda ikuti.",
        r"\b(selamat[,!]?\s+anda|hadiah|menang(kan)?|undian|giveaway)\b",
    ),
    (
        "desakan",
        WARNING,
        "Pesan mendesak Anda bertindak cepat. Desakan waktu adalah taktik umum penipu.",
        r"\b(segera|sekarang\s+juga|dalam\s+\d+\s*(jam|menit)|terakhir\s+hari\s+ini|akan\s+diblokir)\b",
    ),
    (
        "link-pendek",
        WARNING,
        "Pesan memakai tautan pendek yang menyembunyikan alamat aslinya.",
        r"\b(bit\.ly|s\.id|tinyurl\.com|cutt\.ly)/\S+",
    ),
    (
        "paket-tertahan",
        WARNING,
        "Pesan mengaku paket/kiriman tertahan. Modus kurir palsu ini sering disertai tautan atau file .apk.",
        r"\b(paket|kiriman|resi)\b[^.!?\n]{0,40}\b(tertahan|ditahan|gagal\s+dikirim|bermasalah|tidak\s+dapat\s+dikirim)\b",
    ),
    (
        "kerja-tugas",
        WARNING,
        "Pesan menawarkan kerja sampingan dengan komisi per tugas (like, follow, rating). Ini modus penipuan tugas.",
        r"\b(kerja\s+(paruh\s+waktu|sampingan|dari\s+rumah)|part\s*time|komisi\s+per\s+tugas|"
        r"like\s+(dan|&)\s+(follow|subscribe)|tugas\s+(like|follow|rating))\b",
    ),
    (
        "minta-data-pribadi",
        WARNING,
        "Pesan meminta data pribadi (KTP, foto selfie, nomor rekening/kartu). Jangan kirim ke kontak yang belum diverifikasi.",
        r"\b(kirim(kan)?|foto(kan)?|upload|lampirkan)\s+(\w+\s+){0,2}?"
        r"(ktp|kk|kartu\s+keluarga|selfie|nomor\s+rekening|no\.?\s*rek|nomor\s+kartu|cvv)\b",
    ),
]

# Pola sederhana untuk menemukan link. Juga menangkap bentuk "aman" seperti
# contoh[.]com yang dipakai di fixture demo.
LINK_PATTERN = re.compile(
    r"(https?://\S+|\b[\w-]+(\.|\[\.\])(com|id|co\.id|net|org|example|xyz|info|ly)(/\S*)?)",
    re.IGNORECASE,
)


def find_links(text: str) -> list[str]:
    """Kembalikan daftar link yang muncul di teks (tanpa duplikat, urutan tetap)."""
    links = []
    for match in LINK_PATTERN.finditer(text):
        link = match.group(0).rstrip(".,!?)")
        if link not in links:
            links.append(link)
    return links


def snippet(text: str, start: int, end: int, padding: int = 25) -> str:
    """Ambil potongan teks di sekitar kata yang cocok, supaya kutipannya bermakna."""
    left = max(0, start - padding)
    right = min(len(text), end + padding)
    piece = " ".join(text[left:right].split())  # rapikan spasi & baris baru
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{piece}{suffix}"


def is_negated(text: str, start: int) -> bool:
    """True kalau tepat sebelum kecocokan ada kata larangan, mis. "JANGAN berikan OTP".

    Pesan resmi bank justru sering berisi larangan seperti itu, jadi tidak boleh
    dianggap permintaan.
    """
    before = text[max(0, start - 20):start].lower()
    return re.search(r"\b(jangan|tidak\s+pernah|dilarang)\b", before) is not None


def first_real_match(pattern: str, text: str):
    """Cari kecocokan pertama yang BUKAN kalimat larangan."""
    for match in re.finditer(pattern, text, re.IGNORECASE):
        if not is_negated(text, match.start()):
            return match
    return None


def analyze_message(text: str) -> list[Evidence]:
    """Cocokkan pesan dengan semua aturan dan kembalikan daftar bukti."""
    evidence = []
    for rule_id, signal, finding, pattern in RULES:
        match = first_real_match(pattern, text)
        if match:
            evidence.append(
                Evidence(
                    id=f"evidence-{rule_id}",
                    check_id=CHECK_ID,
                    signal=signal,
                    finding=finding,
                    quote=snippet(text, match.start(), match.end()),
                    limitations=["Aturan berbasis kata kunci; bisa keliru pada konteks yang tidak biasa."],
                )
            )
    return evidence
