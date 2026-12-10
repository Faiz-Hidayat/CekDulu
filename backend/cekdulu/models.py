"""Bentuk data inti CekDulu.

Nama dan nilai di sini sengaja disamakan dengan src/analysis/model.ts
supaya frontend dan backend "berbicara bahasa yang sama".
"""

from dataclasses import dataclass, field

# --- Verdict: kesimpulan akhir untuk pengguna -------------------------------
UNSAFE = "UNSAFE"              # ada bukti kuat berbahaya
SUSPICIOUS = "SUSPICIOUS"      # ada tanda bahaya, perlu hati-hati
NOT_FLAGGED = "NOT_FLAGGED"    # semua cek wajib selesai, tidak ada temuan
INCONCLUSIVE = "INCONCLUSIVE"  # bukti belum cukup untuk menyimpulkan

# --- Signal: seberapa kuat satu bukti -------------------------------------
STRONG_FLAG = "strong_flag"
WARNING = "warning"
NO_FLAG = "no_flag"
UNKNOWN = "unknown"

# --- Status sebuah cek ----------------------------------------------------
COMPLETED = "completed"
FAILED = "failed"
RATE_LIMITED = "rate_limited"   # kuota penyedia habis
NOT_CHECKED = "not_checked"


@dataclass
class Evidence:
    """Satu bukti yang ditemukan oleh sebuah cek."""

    id: str
    check_id: str
    signal: str            # salah satu konstanta Signal di atas
    finding: str           # penjelasan untuk pengguna (bahasa Indonesia)
    quote: str = ""        # potongan teks asli yang jadi dasar bukti
    limitations: list[str] = field(default_factory=list)
    raw: str = ""          # ringkasan data mentah untuk "Lihat bukti" (mis. izin APK)


@dataclass
class Check:
    """Satu pemeriksaan yang direncanakan/dijalankan."""

    id: str
    label: str
    required: bool
    status: str = NOT_CHECKED
    # Info tambahan untuk laporan di frontend (boleh kosong untuk cek sederhana).
    artifact_id: str = ""   # bahan yang diperiksa cek ini
    source: str = ""        # mis. "VirusTotal"; kosong = backend lokal
    method: str = ""        # context / static / lookup
    reason: str = ""        # alasan kalau cek tidak selesai
    coverage: str = ""
    retry_at: str = ""

    def evidence_coverage(self) -> str:
        if self.coverage:
            return self.coverage
        if self.status == COMPLETED:
            return "covered"
        if self.status in (FAILED, RATE_LIMITED):
            return "unavailable"
        return "not_checked"


@dataclass
class LinkResult:
    """Hasil pemeriksaan satu tautan yang ditemukan di dalam pesan."""

    artifact_id: str
    display: str           # tautan seperti tertulis di pesan
    verdict: str


@dataclass
class Report:
    """Hasil akhir yang dikirim ke frontend."""

    verdict: str
    summary: str
    checks: list[Check]
    evidence: list[Evidence]
    links: list[str]
    link_results: list[LinkResult] = field(default_factory=list)
