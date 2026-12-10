"""Bantuan insiden: langkah aman untuk orang yang sudah terlanjur bertindak.

Pohon keputusan lokal dan deterministik (tanpa AI, tanpa internet). Pengguna
memilih apa saja yang sudah terjadi, lalu langkah dari setiap kejadian
digabung, dibuang duplikatnya, dan diurutkan menurut seberapa mendesak.
CekDulu tidak mengirim laporan atas nama pengguna; ia hanya menunjukkan
kanal resmi.
"""

from dataclasses import dataclass, field

NOW, TODAY, NEXT = "sekarang", "hari_ini", "berikutnya"
WHEN_ORDER = {NOW: 0, TODAY: 1, NEXT: 2}
WHEN_LABEL = {NOW: "Lakukan sekarang", TODAY: "Hari ini", NEXT: "Setelah itu"}

# Kanal resmi. Nomor bank tidak dicantumkan: pengguna harus memakai nomor di
# kartu atau aplikasi resmi banknya sendiri, bukan nomor dari pesan.
REFS = {
    "iasc": ("Indonesia Anti-Scam Centre (OJK)", "https://iasc.ojk.go.id"),
    "ojk157": ("Kontak OJK 157", "https://kontak157.ojk.go.id"),
    "cekrekening": ("CekRekening.id (Komdigi)", "https://cekrekening.id"),
    "aduannomor": ("AduanNomor.id (Komdigi)", "https://aduannomor.id"),
    "patrolisiber": ("Patroli Siber (Bareskrim Polri)", "https://patrolisiber.id"),
    "idebku": ("iDebKu: cek pinjaman atas nama Anda (OJK)", "https://idebku.ojk.go.id"),
}


@dataclass(frozen=True)
class Step:
    id: str
    when: str
    text: str
    why: str = ""
    refs: tuple = field(default_factory=tuple)


S = {
    "bank": Step("bank", NOW, "Hubungi bank atau e-wallet Anda dari perangkat tepercaya. Gunakan nomor di kartu atau aplikasi resmi, lalu minta blokir akun dan penahanan dana.",
                 "Makin cepat dilaporkan, makin besar peluang dana tertahan sebelum dipindahkan."),
    "evidence": Step("evidence", NOW, "Simpan bukti: tangkapan layar chat, nomor pengirim, tautan, bukti transfer, dan nomor rekening tujuan. Jangan hapus percakapan.",
                     "Bukti ini dibutuhkan bank, OJK, dan polisi."),
    "iasc": Step("iasc", TODAY, "Laporkan ke Indonesia Anti-Scam Centre (IASC) agar rekening penipu bisa ditelusuri dan diblokir.",
                 "IASC menghubungkan laporan korban dengan bank dan penyedia pembayaran.", ("iasc", "ojk157")),
    "cekrekening": Step("cekrekening", TODAY, "Laporkan rekening tujuan di CekRekening.id supaya orang lain bisa waspada.", refs=("cekrekening",)),
    "police": Step("police", NEXT, "Bila ada kerugian, buat laporan polisi. Laporan ini juga sering diminta bank.", refs=("patrolisiber",)),
    "recovery_scam": Step("recovery_scam", NEXT, "Waspadai pihak yang menawarkan jasa mengembalikan dana dengan biaya. Itu modus penipuan lanjutan.",
                          "Penipu sering menghubungi korban lagi dengan menyamar sebagai petugas atau pengacara."),
    "password": Step("password", NOW, "Ganti password akun yang terkait dari perangkat lain yang aman, lalu keluarkan semua sesi/perangkat yang login.",
                     "Password yang sudah diketik di halaman palsu harus dianggap bocor."),
    "reuse": Step("reuse", TODAY, "Ganti juga password yang sama di akun lain (email, media sosial, marketplace).",
                  "Penipu biasa mencoba password yang sama di banyak layanan."),
    "twofa": Step("twofa", TODAY, "Aktifkan verifikasi dua langkah di akun penting, terutama email dan WhatsApp."),
    "otp_bank": Step("otp_bank", NOW, "Cek asal kode itu dari perangkat tepercaya. Untuk bank atau e-wallet, hubungi layanan resmi. Untuk WhatsApp atau media sosial, pulihkan akses lewat aplikasi resminya.",
                     "OTP memberi orang lain izin bertransaksi atau masuk ke akun Anda."),
    "offline": Step("offline", NOW, "Nyalakan mode pesawat atau matikan data dan Wi-Fi di HP tersebut.",
                    "Memutus internet mencegah aplikasi jahat mengirim SMS/OTP dan data ke penipu."),
    "no_banking": Step("no_banking", NOW, "Jangan membuka mobile banking atau e-wallet di HP itu sampai HP dibersihkan."),
    "uninstall": Step("uninstall", TODAY, "Hapus aplikasi yang dipasang. Cabut dulu izin Aksesibilitas dan admin perangkat untuk aplikasi itu di Pengaturan.",
                      "Aplikasi .apk palsu sering meminta izin Aksesibilitas untuk membaca layar dan SMS."),
    "reset": Step("reset", NEXT, "Bila ragu HP sudah bersih, cadangkan foto dan kontak, lalu reset pabrik."),
    "remote": Step("remote", NOW, "Putuskan sambungan aplikasi remote (mis. AnyDesk/TeamViewer) dan hapus aplikasinya.",
                   "Dengan aplikasi remote, penipu bisa melihat dan mengendalikan layar Anda."),
    "identity": Step("identity", TODAY, "Pantau pinjaman atas nama Anda lewat iDebKu OJK (mencakup lembaga keuangan resmi), dan tolak tagihan pinjaman yang tidak pernah Anda ajukan.",
                     "Foto KTP dan selfie sering dipakai untuk mendaftar pinjaman online ilegal.", ("idebku",)),
    "watermark": Step("watermark", NEXT, "Ke depan, beri tulisan tujuan pada foto KTP yang dikirim (mis. \"Hanya untuk verifikasi X\")."),
    "warn_contacts": Step("warn_contacts", NOW, "Beri tahu kontak lewat kanal lain bahwa akun Anda diambil alih dan minta mereka tidak mentransfer uang.",
                          "Akun yang diambil alih biasanya dipakai untuk meminjam uang ke teman dan keluarga."),
    "recover_account": Step("recover_account", NOW, "Pulihkan akun lewat menu pemulihan resmi aplikasinya (mis. login ulang dengan nomor Anda di WhatsApp), lalu aktifkan verifikasi dua langkah."),
    "close_page": Step("close_page", NOW, "Tutup halaman tersebut. Jangan isi data atau mengunduh apa pun dari sana.",
                       "Membuka tautan saja biasanya belum mencuri data; risiko naik saat Anda mengisi data atau memasang file."),
    "downloaded": Step("downloaded", TODAY, "Bila ada file yang terunduh, jangan dibuka. Hapus file itu, atau cek hash-nya dulu di CekDulu."),
    "report_number": Step("report_number", TODAY, "Laporkan nomor pengirim penipuan ke AduanNomor.id.", refs=("aduannomor",)),
}

# Kejadian yang bisa dipilih pengguna -> langkah. Urutan menentukan tampilan.
SCENARIOS = {
    "transfer": ("Saya sudah mentransfer uang atau membayar",
                 ["bank", "evidence", "iasc", "cekrekening", "police", "recovery_scam"]),
    "otp": ("Saya memberikan kode OTP/PIN", ["otp_bank", "password", "evidence", "twofa", "iasc"]),
    "login": ("Saya mengisi username/password di halaman dari pesan", ["password", "reuse", "twofa", "evidence"]),
    "apk": ("Saya memasang aplikasi (.apk) dari pesan",
            ["offline", "no_banking", "bank", "uninstall", "password", "reset", "evidence"]),
    "remote": ("Saya memasang aplikasi remote atas permintaan orang lain",
               ["remote", "offline", "bank", "password", "evidence"]),
    "identity": ("Saya mengirim foto KTP, selfie, atau data rekening", ["evidence", "identity", "report_number", "watermark"]),
    "account": ("Akun WhatsApp/media sosial saya diambil alih",
                ["recover_account", "warn_contacts", "password", "twofa", "evidence", "report_number"]),
    "clicked": ("Saya hanya membuka tautannya", ["close_page", "downloaded", "report_number"]),
}

# Kejadian yang berarti uang atau akses akun mungkin sudah di tangan penipu.
HIGH_RISK = {"transfer", "otp", "apk", "remote", "account"}
CONTAINMENT_ORDER = {"offline": 0, "remote": 1, "no_banking": 2, "bank": 3}


def scenario_list():
    return [{"id": key, "label": label} for key, (label, _) in SCENARIOS.items()]


def incident_plan(selected):
    """Gabungkan langkah dari kejadian yang dipilih. Kejadian tak dikenal diabaikan.

    Return {"selected", "urgency", "summary", "groups": [{"when", "label", "steps": [...]}]}.
    """
    selected = set(selected)
    chosen = [key for key in SCENARIOS if key in selected]
    if not chosen:
        return {"selected": [], "urgency": None, "summary": "Pilih apa yang sudah terjadi untuk melihat langkahnya.", "groups": []}

    order, seen = [], set()
    for key in chosen:
        for step_id in SCENARIOS[key][1]:
            if step_id not in seen:
                seen.add(step_id)
                order.append(S[step_id])
    # Saat perangkat bermasalah, putuskan akses sebelum memakai perangkat untuk langkah berikutnya.
    contain_first = bool(selected & {"apk", "remote"})
    order.sort(key=lambda step: (
        WHEN_ORDER[step.when],
        CONTAINMENT_ORDER.get(step.id, 4) if contain_first else 0,
    ))

    urgency = "tinggi" if HIGH_RISK & set(chosen) else ("sedang" if "login" in chosen or "identity" in chosen else "rendah")
    summary = {
        "tinggi": "Uang atau akses akun Anda mungkin sudah di tangan penipu. Kerjakan langkah pertama sekarang juga.",
        "sedang": "Data Anda mungkin sudah diketahui penipu. Amankan akun hari ini.",
        "rendah": "Risikonya masih rendah selama Anda tidak mengisi data atau memasang apa pun.",
    }[urgency]

    groups = []
    for when in (NOW, TODAY, NEXT):
        steps = [{
            "id": step.id,
            "text": step.text,
            "why": step.why,
            "refs": [{"label": REFS[ref][0], "url": REFS[ref][1]} for ref in step.refs],
        } for step in order if step.when == when]
        if steps:
            groups.append({"when": when, "label": WHEN_LABEL[when], "steps": steps})

    return {"selected": chosen, "urgency": urgency, "summary": summary, "groups": groups}
