# CekDulu

**Sebelum klik, cek dulu.** CekDulu membantu pengguna Indonesia menilai pesan, tautan, QR, file, dan gambar yang mencurigakan *sebelum* membuka tautan, membagikan kode OTP, memasang aplikasi, atau mentransfer uang. Aplikasi mengumpulkan bukti, menjelaskan apa yang diketahui dan apa yang belum, lalu menyarankan tindakan.

CekDulu bukan antivirus dan tidak pernah menyatakan sesuatu "100% aman".

Proyek kelompok DDP1 (Dasar-Dasar Pemrograman 1). Logika inti (validasi, ekstraksi, orkestrasi penyedia, model bukti, dan keputusan verdict) ditulis dalam **Python**. Antarmuka React hanya menampilkan hasil.

## Fitur

| Fitur | Cara kerja | Status |
|---|---|---|
| Cek pesan | Aturan regex transparan + kutipan bagian pesan yang jadi bukti; tautan di pesan ikut diperiksa | Live (lokal) |
| Baca teks tangkapan layar | OCR lokal (RapidOCR) di server CekDulu. Teks hasil baca bisa dikoreksi, lalu diperiksa seperti pesan. Asal bukti tercatat: Tangkapan layar → Teks → Tautan | Live (lokal) |
| Cek URL | Ciri URL lokal (IP, `@`, punycode, penyingkat) + reputasi VirusTotal dan Kaspersky OpenTIP | Live, reputasi perlu persetujuan + kunci |
| Cek QR | Dekode lokal dengan OpenCV, konfirmasi tujuan di Tinjau, lalu gunakan alur reputasi yang sama untuk URL | Live (lokal) |
| Cek file & hash | SHA-256 dihitung lokal; hanya hash yang dikirim ke VirusTotal dan Kaspersky OpenTIP | Live, reputasi perlu persetujuan + kunci |
| Metadata APK | `AndroidManifest.xml` dibaca statis tanpa memasang aplikasi: paket, versi, dan izin. Izin SMS, aksesibilitas, notifikasi, overlay, atau admin perangkat ditandai peringatan, tanpa klaim malware | Live (lokal) |
| Email `.eml` | Header pengirim (Reply-To beda domain, nama yang memuat alamat lain, email gratis yang mengaku lembaga), SPF/DKIM/DMARC dari `Authentication-Results`, teks tautan vs tujuannya, lampiran (SHA-256 lokal, jenis berisiko), dan isi lewat cek pesan | Live (lokal); reputasi tautan perlu persetujuan + kunci |
| Pemeriksaan gambar | Pilih cek keaslian (AI dan deepfake), keamanan file (format, SHA-256, dan reputasi), atau keduanya | Live, perlu persetujuan + kunci |
| Cek password bocor | Hash SHA-1 di browser; hanya 5 karakter awal hash dikirim ke HIBP (k-anonymity) | Live (browser) |
| Konteks domain/IP | Tempel domain atau IP saja: DNS (DoH), umur domain (RDAP), reputasi IP (AbuseIPDB). Hanya konteks, verdict maksimal `SUSPICIOUS` | Live, perlu persetujuan; AbuseIPDB perlu kunci |
| Darurat (bantuan insiden) | Pilih apa yang sudah terjadi (transfer, OTP, APK, akun diambil alih, …). Pohon keputusan lokal menyusun langkah aman dari yang paling mendesak beserta kanal resmi: IASC OJK, Kontak OJK 157, CekRekening, AduanNomor, Patroli Siber, iDebKu. Tidak melapor otomatis | Live (lokal) |
| Contoh simulasi | Fixture sintetis bertanda **DEMO/SIMULASI** untuk semua status hasil | Demo tanpa kunci |

## Arsitektur

```text
Browser (React + Vite + TypeScript)          Backend (Python + FastAPI)
┌─────────────────────────────┐   JSON     ┌──────────────────────────────────────────┐
│ Home → Tinjau → Periksa →   │ ─────────▶ │ api.py           validasi tipe & ukuran  │
│ Hasil (CaseReport)          │            │ analyzers/       message, url, qr, file, │
│ Darurat, Privasi, Password  │ ◀───────── │                  apk, eml, ocr, host     │
│ mock/  fixture DEMO         │ CaseReport │ incident.py      pohon keputusan Darurat │
│ live/  pemanggil backend    │            │ policy.py        bukti → verdict         │
│                             │            │ report_json.py   → CaseReport            │
└─────────────────────────────┘            └──────────────────────────────────────────┘
```

Semua jenis bahan memakai satu kontrak laporan, `CaseReport` ([model.ts](src/analysis/model.ts) ↔ [report_json.py](backend/cekdulu/report_json.py)). Isinya:

- **artifacts**: bahan yang diperiksa, misalnya pesan dan tautan di dalamnya
- **checks**: pemeriksaan beserta status dan cakupannya
- **evidence**: bukti beserta sumber, waktu, dan keterbatasan
- **actions**: tindakan yang disarankan

### Aturan verdict

Aturan di [policy.py](backend/cekdulu/policy.py) deterministik: input yang sama selalu menghasilkan verdict yang sama.

| Verdict | Kapan |
|---|---|
| `UNSAFE` | Ada bukti kuat, misalnya pesan meminta OTP atau ≥3 mesin VirusTotal menandai berbahaya. **Tetap berlaku walau cek lain gagal.** |
| `SUSPICIOUS` | Ada tanda bahaya, tetapi belum cukup untuk menyimpulkan bahaya pasti |
| `NOT_FLAGGED` | **Semua** cek wajib selesai tanpa temuan. Ditampilkan sebagai "Tidak ada indikasi terdeteksi", bukan "aman" |
| `INCONCLUSIVE` | Bukti belum cukup: ada cek wajib yang dilewati, gagal, atau tidak punya data |

Status proses (`completed`, `partial`, `failed`, …) disimpan terpisah dari verdict. Keaslian gambar juga punya penilaian sendiri, karena gambar buatan AI tidak otomatis berbahaya.

## Keamanan dan privasi

- Tautan **tidak pernah dibuka**, baik oleh server maupun browser. Tautan berisiko ditampilkan sebagai teks.
- File tidak dijalankan. File dibaca sekali untuk menghitung SHA-256, lalu file sementara dihapus.
- APK tidak dipasang atau dijalankan; hanya `AndroidManifest.xml` yang dibaca, dengan batas ukuran. Email tidak dirender sebagai HTML dan lampirannya tidak dibuka; yang dicatat hanya nama, jenis, ukuran, dan SHA-256.
- OCR tangkapan layar berjalan di server CekDulu sendiri (model RapidOCR ikut terpasang), jadi gambar chat pribadi tidak dikirim ke layanan lain.
- Halaman **Darurat** tidak menyimpan pilihan dan tidak melapor atas nama pengguna. Nomor bank sengaja tidak dicantumkan agar pengguna memakai nomor di kartu atau aplikasi resmi.
- Pengiriman ke pihak ketiga (VirusTotal, Kaspersky OpenTIP, Sightengine, DNS/RDAP, AbuseIPDB, HIBP) memerlukan **persetujuan eksplisit sekali** lewat checkbox di halaman input, yang menautkan ke halaman lengkap **Ketentuan & Privasi** (juga di menu *Privasi*). Halaman itu menjelaskan data apa yang dikirim, ke siapa, dan siapa yang bisa melihatnya. Setelah setuju, tidak ada lagi checkbox izin di setiap cek; tahap Tinjau tetap menyebut layanan yang dipakai.
- Pilihan bisa diubah kapan pun. Tanpa persetujuan, hanya cek lokal yang berjalan dan hasilnya jujur (`INCONCLUSIVE` bila bukti belum cukup). Pilihan disimpan di `localStorage` browser dan diminta ulang bila daftar penerima berubah.
- URL privat dan alamat yang memuat bagian sensitif atau parameter yang belum dikenali tetap diperiksa secara lokal. Tahap Tinjau menampilkan alamat yang disamarkan dan alasan pembatasannya.
- Password tidak pernah dikirim ke server CekDulu.
- Kunci API hanya disimpan di `backend/.env`, yang diabaikan git.

## Menjalankan

Butuh **Node.js 22+** dan **Python 3.10+**. Jalankan dua proses di dua terminal.

**1. Backend (Python):**

```bash
cd backend
python3 -m pip install -r requirements.txt
python3 -m uvicorn api:app --reload --port 8000
```

Di Windows, ganti `python3` dengan `python`. Dokumentasi API interaktif tersedia di <http://127.0.0.1:8000/docs>.

**2. Frontend:**

```bash
npm ci
npm run dev
```

Buka <http://127.0.0.1:5173>.

Setelah hasil live terbuka, gunakan **Tambah bahan** untuk menyimpan hasil lanjutan di kasus yang sama. Untuk lookup yang gagal atau tertunda kuota, **Periksa ulang reputasi** muncul saat bahan yang diperlukan masih tersedia. Riwayat live menyimpan rincian yang sudah disamarkan.

### Kunci API (opsional)

Salin `backend/.env.example` menjadi `backend/.env`, lalu isi kunci yang dimiliki. Backend membacanya saat dijalankan.

Tanpa kunci, aplikasi tetap berjalan. Cek reputasi berstatus "belum dicek", dan verdict menjadi `INCONCLUSIVE` bila belum ada bukti lain, jujur dan tidak diisi data simulasi.

### Mode demo (tanpa kunci, tanpa internet)

Pilih **Pilih contoh simulasi** di beranda. Contoh memakai fixture sintetis di [src/mock](src/mock) dan ditandai **DEMO/SIMULASI**. Mode ini mencakup semua status: berbahaya, mencurigakan, tanpa indikasi, belum dapat disimpulkan, sebagian, kuota habis, dan timeout.

Untuk demo tugas, mulai dengan contoh tangkapan layar lowongan. Konfirmasi teks simulasi di tahap **Tinjau**, buka hasil, lalu tunjukkan **Cakupan pemeriksaan** dan **Bukti**. Lanjutkan dengan contoh QR atau lampiran, lalu bandingkan hasil tautan saat cek eksternal dinonaktifkan dan diaktifkan. Dalam mode simulasi, keduanya menggunakan fixture lokal. Gunakan **Riwayat** untuk membuka kembali hasil.

Untuk menunjukkan arsitektur, telusuri hasil dari [route FastAPI](backend/api.py) ke [aturan verdict Python](backend/cekdulu/policy.py), lalu ke [kontrak laporan frontend](src/analysis/model.ts). OpenCV mendekode QR secara lokal. Di halaman **Cek password**, Web Crypto menghitung hash di browser sebelum pencarian prefiks ke HIBP. Pemeriksaan password memerlukan internet dan persetujuan cek eksternal.

### Coba backend dari terminal

```bash
cd backend
python3 demo.py "Selamat anda menang undian! Kirimkan kode OTP sekarang juga"
```

## Pengujian

```bash
cd backend
python3 -m pytest
```

Semua tes berjalan **offline**. Panggilan ke VirusTotal, Kaspersky OpenTIP, DNS, RDAP, AbuseIPDB, dan Sightengine diganti data palsu, dan kunci dari `backend/.env` dikosongkan otomatis saat tes, jadi tes tidak butuh kunci atau internet. Tes mencakup hasil kosong, bukti parsial, kegagalan penyedia, dan batas jumlah tautan. APK dan email untuk tes dibuat sintetis saat tes berjalan ([apk_fixture.py](backend/tests/apk_fixture.py), [test_eml.py](backend/tests/test_eml.py)), jadi repo tidak memuat sampel berbahaya.

```bash
npm run build
```

Perintah ini menjalankan typecheck TypeScript lalu build produksi. GitHub Actions menjalankan pytest, build, dan Playwright. Dari root repo, jalankan perintah ini untuk menguji browser dengan FastAPI asli dan respons penyedia sintetis. Skrip menyalakan server loopback sementara dan menggunakan konfigurasi tesnya sendiri. [Alur pengujian](.github/workflows/ci.yml) · [Skrip end-to-end](scripts/verify-live.py)

```bash
python3 -m pip install -r backend/requirements.txt playwright
python3 -m playwright install chromium
python3 scripts/verify-live.py --demo
```

Untuk menguji mode demo saja pada frontend yang sudah berjalan, gunakan `python3 scripts/verify-prototype.py`. Jika memakai port alternatif, atur `CEKDULU_PREVIEW_URL` ke alamat lokal frontend.

## Keterbatasan

- Deteksi pesan berbasis aturan kata kunci, bisa keliru pada konteks yang tidak biasa. Misalnya "transfer ke rekening resmi" tetap ditandai.
- Reputasi memakai VirusTotal sebagai cek wajib dan Kaspersky OpenTIP sebagai pelengkap. Respons tanpa temuan yang dapat dinilai, termasuk kumpulan hasil VirusTotal yang hanya berisi `undetected`, menghasilkan `INCONCLUSIVE` bila tidak ada bukti lain.
- Jika OpenTIP hanya mengembalikan reputasi domain, bukti menyebut domain dan temuan itu dipakai sebagai peringatan kontekstual.
- OCR bisa salah membaca huruf, angka, atau tautan, terutama pada gambar buram. Karena itu teks ditampilkan dulu untuk dikoreksi.
- Metadata APK hanya berasal dari manifest. Izin menunjukkan kemampuan, bukan bukti niat jahat, dan manifest yang sengaja dirusak bisa gagal dibaca (hasil `INCONCLUSIVE`).
- Header email bisa dipalsukan. SPF/DKIM/DMARC hanya dibaca dari header `Authentication-Results` teratas, yang ikut tersimpan bila email diunduh lewat menu *Tampilkan asli*.
- Panduan Darurat bersifat umum dan bukan nasihat hukum.
- Cek domain/IP hanya memberi konteks (umur domain, DNS, laporan IP), tidak pernah menyimpulkan `UNSAFE`.
- Riwayat hanya disimpan sementara di browser dan hilang saat halaman dimuat ulang. Riwayat live berisi ringkasan, status cek, dan indikator tanpa isi pesan, gambar, atau kutipan mentah.

## Dokumen

- [PROJECT_BRIEF.md](PROJECT_BRIEF.md): lingkup produk, prioritas P0/P1/P2, ketentuan akademik
- [DESIGN.md](DESIGN.md) · [docs/DESIGN_BRIEF.md](docs/DESIGN_BRIEF.md): arah desain "Cek Terpandu"
- [docs/BUILD_LOG.md](docs/BUILD_LOG.md): log pembuatan prototipe dan pengujian UI
- [docs/API_RESEARCH.md](docs/API_RESEARCH.md): katalog kandidat penyedia API
- [backend/README.md](backend/README.md): detail backend

## Tim

Pembagian kerja berikut sesuai riwayat commit:

| Anggota | Kontribusi utama |
|---|---|
| Muhammad Faiz Hidayat | Desain dan frontend (React), prototipe demo, alur pemeriksaan tautan di pesan, tipe file, halaman Darurat, OCR di beranda, pembaca manifest APK |
| Muhamad Anggito Abimanyu | Backend analisis pesan dan aturan verdict, integrasi frontend–backend, cek password (HIBP), cek domain/IP, Ketentuan & Privasi, bantuan insiden, analisis email, CI |
| Muhammad Rafasya Ararya | Cek URL, file, dan QR (VirusTotal, OpenCV), keaslian gambar (Sightengine), Kaspersky OpenTIP, perbaikan UI hasil dan Cek password, OCR lokal (RapidOCR), unggah APK |
